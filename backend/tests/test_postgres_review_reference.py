"""Actor, session, and snapshot binding for PostgreSQL HR decisions."""

from fastapi.testclient import TestClient
from test_postgres_experimental_api import db_for, login, mode, resume_bytes  # noqa: F401

from app.main import create_app


def submit(candidate, hr):
    login(candidate, 'candidate')
    login(hr, 'hr')
    job = candidate.get('/api/jobs').json()[0]['id']
    result = candidate.post('/api/applications', params={'job_id': job, 'filename': 'resume.docx'},
                            content=resume_bytes())
    assert result.status_code == 201, result.text
    return result.json()['id']


def test_review_reference_is_session_bound_one_time_and_reusable_for_decisions(mode):  # noqa: F811
    app = create_app(seed_demo=True)
    with (TestClient(app) as hr, TestClient(app) as other_session,
          TestClient(app) as candidate):
        application_id = submit(candidate, hr)
        preview = hr.post(f'/api/applications/{application_id}/hr-review-preview')
        assert preview.status_code == 200, preview.text
        body = preview.json()
        assert body['source_status'] == 'unreviewed'
        assert body['expires_in_seconds'] == 600
        assert len(body['reference']) == 32

        login(other_session, 'hr')
        url = f'/api/applications/{application_id}/decision'
        payload = {'decision': 'reject', 'note': 'Synthetic review',
                   'review_reference': body['reference']}
        assert other_session.post(url, json=payload).status_code == 409
        accepted = hr.post(url, json=payload)
        assert accepted.status_code == 200, accepted.text
        assert accepted.json()['status'] == 'rejected'
        assert hr.post(url, json=payload).status_code == 409
        with db_for(mode) as db:
            assert db.execute('SELECT count(*) AS n FROM hr_review_references WHERE reference=%s',
                              (body['reference'],)).fetchone()['n'] == 0
            assert db.execute('SELECT revision FROM hr_review_status_revisions WHERE application_id=%s',
                              (application_id,)).fetchone()['revision'] == 1


def test_review_reference_expires_and_rejects_changed_source_or_status(mode):  # noqa: F811
    app = create_app(seed_demo=True)
    with TestClient(app) as hr, TestClient(app) as candidate:
        first = submit(candidate, hr)
        url = f'/api/applications/{first}/decision'
        expired = hr.post(f'/api/applications/{first}/hr-review-preview').json()['reference']
        with db_for(mode) as db:
            db.execute('UPDATE hr_review_references SET expires_at=0 WHERE reference=%s', (expired,))
        assert hr.post(url, json={'decision': 'reject', 'note': 'Synthetic',
                                  'review_reference': expired}).status_code == 409

        second = submit(candidate, hr)
        source_changed = hr.post(f'/api/applications/{second}/hr-review-preview').json()['reference']
        with db_for(mode) as db:
            db.execute("UPDATE jobs SET title=title || ' revised' WHERE id=(SELECT job_id FROM applications WHERE id=%s)",
                       (second,))
        assert hr.post(f'/api/applications/{second}/decision', json={
            'decision': 'reject', 'note': 'Synthetic', 'review_reference': source_changed,
        }).status_code == 409

        third = submit(candidate, hr)
        status_changed = hr.post(f'/api/applications/{third}/hr-review-preview').json()['reference']
        with db_for(mode) as db:
            db.execute("UPDATE applications SET status='advanced' WHERE id=%s", (third,))
            db.execute("UPDATE applications SET status='submitted' WHERE id=%s", (third,))
        assert hr.post(f'/api/applications/{third}/decision', json={
            'decision': 'reject', 'note': 'Synthetic', 'review_reference': status_changed,
        }).status_code == 409

