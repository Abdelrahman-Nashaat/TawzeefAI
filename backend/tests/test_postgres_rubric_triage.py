"""HR-only PostgreSQL triage based on current, integrity-checked rubric reviews."""

from fastapi.testclient import TestClient
from test_postgres_experimental_api import db_for, login, mode, resume_bytes  # noqa: F401

from app.main import create_app


def review_mask(hr, application_id):
    path = f'/api/applications/{application_id}/resume/mask'
    source = hr.get(path).json()
    result = hr.put(path, json={
        'source_sha256': source['source_sha256'],
        'expected_source_revision': source['source_revision'],
        'expected_revision': source['revision'],
        'spans': [],
    })
    assert result.status_code == 200, result.text


def test_postgres_rubric_triage_requires_current_review_and_hr(mode):  # noqa: F811
    with (TestClient(create_app(seed_demo=True)) as candidate,
          TestClient(create_app(seed_demo=True)) as other,
          TestClient(create_app(seed_demo=True)) as hr):
        job = 'job-backend-python'
        triage = f'/api/jobs/{job}/rubric/triage'
        threshold = triage + '-threshold'
        assert candidate.get(triage).status_code == 401
        login(candidate, 'candidate')
        login(other, 'candidate2')
        login(hr, 'hr')
        assert candidate.get(triage).status_code == 403

        application = candidate.post('/api/applications', params={
            'job_id': job, 'filename': 'synthetic.docx'}, content=resume_bytes())
        assert application.status_code == 201, application.text
        application_id = application.json()['id']
        assert other.get(triage).status_code == 403
        assert hr.get(threshold).json() == {'threshold': None, 'version': 0}
        assert hr.get(triage).json()['items'][0]['recommendation'] == 'unknown'

        saved = hr.put(threshold, json={'threshold': 100, 'expected_version': 0})
        assert saved.status_code == 200 and saved.json() == {'threshold': 100, 'version': 1}
        assert hr.put(threshold, json={'threshold': 40, 'expected_version': 0}).status_code == 409
        assert hr.put(threshold, json={'threshold': True, 'expected_version': 1}).status_code == 422
        assert hr.put(threshold, json={'threshold': 101, 'expected_version': 1}).status_code == 422

        review_mask(hr, application_id)
        source = hr.get(f'/api/applications/{application_id}/rubric-source').json()
        start = source['resume_text'].index('Python')
        evidence = hr.post(f'/api/applications/{application_id}/rubric/evidence', json={
            'source_digest': source['source_digest'], 'start': start, 'end': start + len('Python')})
        assert evidence.status_code == 201, evidence.text
        criteria = source['criteria']
        first_mandatory = next(item for item in criteria if item['category'] == 'mandatory')
        judgments = []
        for item in criteria:
            claim = {'criterion_ref': item['criterion_ref'], 'status': 'unknown'}
            if item['criterion_ref'] == first_mandatory['criterion_ref']:
                claim = {'criterion_ref': item['criterion_ref'], 'status': 'met',
                         'reviewed_by_hr': True, 'evidence_refs': [evidence.json()['evidence_ref']]}
            judgments.append(claim)
        review = hr.post(f'/api/applications/{application_id}/rubric-assessment', json={
            'source_digest': source['source_digest'], 'judgments': judgments})
        assert review.status_code == 200, review.text

        item = hr.get(triage).json()['items'][0]
        assert item['assessment_status'] == 'current'
        assert item['bounds']['minimum'] <= item['bounds']['maximum']
        assert item['recommendation'] == 'inconclusive'
        assert 'Python' not in str(item)

        next_threshold = hr.put(threshold, json={'threshold': 0, 'expected_version': 1})
        assert next_threshold.status_code == 200
        assert hr.get(triage).json()['items'][0]['recommendation'] == 'priority_review'
        rubric_events = hr.get('/api/audit/rubric', params={'job_id': job}).json()['events']
        assert [event['action'] for event in rubric_events].count('triage_threshold_updated') == 2

        review_mask(hr, application_id)
        stale = hr.get(triage).json()['items'][0]
        assert stale['assessment_status'] == 'outdated'
        assert stale['recommendation'] == 'unknown'

        with db_for(mode) as db:
            audit = db.execute('SELECT threshold,version FROM rubric_triage_audit ORDER BY version').fetchall()
            assert [(row['threshold'], row['version']) for row in audit] == [(100, 1), (0, 2)]
            db.execute("UPDATE applications SET resume_text=resume_text || ' Updated.' WHERE id=%s", (application_id,))
        stale = hr.get(triage).json()['items'][0]
        assert stale['assessment_status'] == 'outdated'
        assert stale['recommendation'] == 'unknown'
        with db_for(mode) as db:
            db.execute("UPDATE applications SET status='hired' WHERE id=%s", (application_id,))
        assert hr.get(triage).json()['items'][0]['recommendation'] == 'finalized'


def test_postgres_rubric_triage_unknown_job_and_session_revocation(mode):  # noqa: F811
    app = create_app(seed_demo=True)
    with TestClient(app) as hr:
        login(hr, 'hr')
        assert hr.get('/api/jobs/missing/rubric/triage').status_code == 404
        assert hr.get('/api/jobs/missing/rubric/triage-threshold').status_code == 404
        assert hr.put('/api/jobs/missing/rubric/triage-threshold', json={
            'threshold': 50, 'expected_version': 0}).status_code == 404
        from app.auth import COOKIE_NAME, token_digest
        with db_for(mode) as db:
            db.execute('DELETE FROM sessions WHERE token_hash=%s',
                       (token_digest(hr.cookies.get(COOKIE_NAME)),))
        assert hr.get('/api/jobs/job-backend-python/rubric/triage').status_code == 401

