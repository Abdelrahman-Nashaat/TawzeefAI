"""HR-only PostgreSQL provisional queue and threshold audit coverage."""

import json

from fastapi.testclient import TestClient
from test_postgres_experimental_api import db_for, login, mode, resume_bytes  # noqa: F401

from app.main import create_app


def test_postgres_provisional_queue_is_hr_only_bounded_and_audited(mode):  # noqa: F811
    with (TestClient(create_app(seed_demo=True)) as candidate,
          TestClient(create_app(seed_demo=True)) as other,
          TestClient(create_app(seed_demo=True)) as hr):
        job = 'job-backend-python'
        queue = f'/api/jobs/{job}/provisional-queue'
        threshold = f'/api/jobs/{job}/provisional-threshold'
        assert candidate.get(queue).status_code == 401
        login(candidate, 'candidate')
        login(other, 'candidate2')
        login(hr, 'hr')
        assert candidate.get(queue).status_code == 403
        assert other.get(queue).status_code == 403

        application_ids = []
        for filename in ('synthetic-1.docx', 'synthetic-2.docx', 'synthetic-3.docx'):
            submitted = candidate.post('/api/applications', params={
                'job_id': job, 'filename': filename}, content=resume_bytes())
            assert submitted.status_code == 201, submitted.text
            application_ids.append(submitted.json()['id'])
        application_id = application_ids[0]
        initial = hr.get(queue).json()
        assert initial['threshold'] is None and initial['version'] == 0
        assert initial['items'][0]['recommendation'] == 'pending'
        assert initial['worker']['recent_heartbeat'] is False
        assert initial['items'][0]['snapshot_id'] is not None
        assert initial['items'][0]['source_review_status'] == 'unreviewed'
        assert not initial['items'][0]['current'] and initial['items'][0]['score'] is None
        first_page = hr.get(queue + '?limit=1').json()
        assert [item['application_id'] for item in first_page['items']] == [application_ids[0]]
        assert first_page['next_after'] == application_ids[0]
        second_page = hr.get(queue + f'?after={first_page["next_after"]}&limit=1').json()
        assert [item['application_id'] for item in second_page['items']] == [application_ids[1]]
        assert second_page['next_after'] == application_ids[1]
        last_page = hr.get(queue + f'?after={second_page["next_after"]}&limit=1').json()
        assert [item['application_id'] for item in last_page['items']] == [application_ids[2]]
        assert last_page['next_after'] is None

        assert hr.put(threshold, json={'threshold': 50, 'expected_version': 0}).json() == {
            'threshold': 50, 'version': 1}
        assert hr.put(threshold, json={'threshold': 10, 'expected_version': 0}).status_code == 409
        assert hr.put(threshold, json={'threshold': True, 'expected_version': 1}).status_code == 422
        assert hr.put(threshold, json={'threshold': 101, 'expected_version': 1}).status_code == 422

        source = hr.get(f'/api/applications/{application_id}/resume/mask').json()
        mask = hr.put(f'/api/applications/{application_id}/resume/mask', json={
            'source_sha256': source['source_sha256'],
            'expected_source_revision': source['source_revision'],
            'expected_revision': source['revision'],
            'spans': [],
        })
        assert mask.status_code == 200, mask.text
        screened = hr.post(f'/api/applications/{application_id}/screen')
        assert screened.status_code == 200, screened.text
        after = hr.get(queue).json()
        item = after['items'][0]
        assert item['score'] == screened.json()['score']
        assert item['required_total'] == len(screened.json()['required'])
        assert item['recommendation'] in {'priority_review', 'needs_review'}
        assert 'Synthetic candidate' not in str(after)
        assert after['next_after'] is None

        assert hr.get(queue + '?limit=0').status_code == 422
        assert hr.get('/api/jobs/not-a-job/provisional-queue').status_code == 404
        with db_for(mode) as db:
            rows = db.execute('''SELECT threshold,version,actor_id FROM provisional_threshold_history
                WHERE job_id=%s ORDER BY version''', (job,)).fetchall()
            assert len(rows) == 1 and rows[0]['threshold'] == 50 and rows[0]['version'] == 1
            assert db.execute('''SELECT count(*) AS n FROM provisional_threshold_history
                WHERE actor_id=%s''', (rows[0]['actor_id'],)).fetchone()['n'] == 1
            score = db.execute('SELECT score_json FROM applications WHERE id=%s',
                               (application_id,)).fetchone()['score_json']
            assert json.loads(score)['score'] == item['score']


def test_postgres_provisional_unreviewed_refresh_and_history_are_snapshot_bound(mode):  # noqa: F811
    with TestClient(create_app(seed_demo=True)) as candidate, TestClient(create_app(seed_demo=True)) as hr:
        job = 'job-backend-python'
        login(candidate, 'candidate')
        login(hr, 'hr')
        submitted = candidate.post('/api/applications', params={
            'job_id': job, 'filename': 'synthetic.docx'}, content=resume_bytes())
        assert submitted.status_code == 201, submitted.text
        application_id = submitted.json()['id']
        queue_path = f'/api/jobs/{job}/provisional-queue'
        refresh_path = f'/api/applications/{application_id}/provisional-screening'
        history_path = f'/api/applications/{application_id}/provisional-history'
        assert candidate.get(history_path).status_code == 403
        assert candidate.post(refresh_path, json={'expected_snapshot_id': 1}).status_code == 403

        initial = hr.get(queue_path).json()['items'][0]
        assert initial['application_id'] == application_id
        assert initial['recommendation'] == 'pending'
        assert hr.post(refresh_path, json={'expected_snapshot_id': initial['snapshot_id']}).status_code == 409
        assert hr.post(f'/api/applications/{application_id}/screen').status_code == 409

        mask_path = f'/api/applications/{application_id}/resume/mask'
        source = hr.get(mask_path).json()
        saved = hr.put(mask_path, json={
            'source_sha256': source['source_sha256'],
            'expected_source_revision': source['source_revision'],
            'expected_revision': source['revision'], 'spans': [],
        })
        assert saved.status_code == 200, saved.text
        first = hr.post(refresh_path, json={'expected_snapshot_id': initial['snapshot_id']})
        assert first.status_code == 201, first.text
        scored_id = first.json()['snapshot_id']
        assert scored_id > initial['snapshot_id']
        assert hr.post(refresh_path, json={'expected_snapshot_id': initial['snapshot_id']}).status_code == 409

        item = hr.get(queue_path).json()['items'][0]
        assert item['snapshot_id'] == scored_id and item['current']
        assert item['source_review_status'] == 'reviewed'
        assert item['score'] is not None and item['required_total'] > 0
        assert item['recommendation'] in {'priority_review', 'needs_review', 'threshold_not_configured'}
        assert 'Synthetic candidate' not in str(item)

        history = hr.get(history_path)
        assert history.status_code == 200, history.text
        entries = history.json()['items']
        assert len(entries) == 2
        assert entries[0]['id'] == scored_id and entries[0]['snapshot_kind'] == 'scored'
        assert 'audit_event_id' not in entries[0]
        assert entries[1]['snapshot_kind'] == 'pending'
        assert 'Synthetic candidate' not in history.text

        with db_for(mode) as db:
            before = db.execute('SELECT revision FROM provisional_job_revisions WHERE job_id=%s', (job,)).fetchone()
            assert before is None or before['revision'] == 0
            db.execute("UPDATE jobs SET title=title || ' revised' WHERE id=%s", (job,))
        stale = hr.get(queue_path).json()['items'][0]
        assert stale['recommendation'] == 'stale' and not stale['current'] and stale['score'] is None
        assert hr.post(refresh_path, json={'expected_snapshot_id': scored_id}).status_code == 201


def test_postgres_automatic_worker_requires_mask_and_only_records_current_provisional_result(mode, monkeypatch):  # noqa: F811
    """Exercise the opt-in worker's mask gate, requeue path, and non-decision behavior."""
    monkeypatch.delenv('TAWZEEF_POSTGRES_AUTO_PROVISIONAL', raising=False)
    from app.postgres_auto_provisional import _claim, _process

    with TestClient(create_app(seed_demo=True)) as candidate, TestClient(create_app(seed_demo=True)) as hr:
        login(candidate, 'candidate')
        login(hr, 'hr')
        submitted = candidate.post('/api/applications', params={
            'job_id': 'job-backend-python', 'filename': 'synthetic-worker.docx',
        }, content=resume_bytes())
        assert submitted.status_code == 201, submitted.text
        application_id = submitted.json()['id']
        connect = lambda: db_for(mode)

        claim = _claim(connect)
        assert claim is not None
        _process(connect, *claim)
        with db_for(mode) as db:
            queued = db.execute('SELECT state,score FROM auto_provisional_jobs WHERE snapshot_id=%s',
                                (claim[0],)).fetchone()
            application = db.execute('SELECT status,score_json FROM applications WHERE id=%s',
                                     (application_id,)).fetchone()
        assert queued == {'state': 'manual', 'score': None}
        assert application['status'] == 'submitted' and application['score_json'] is None

        mask_path = f'/api/applications/{application_id}/resume/mask'
        source = hr.get(mask_path).json()
        reviewed = hr.put(mask_path, json={
            'source_sha256': source['source_sha256'],
            'expected_source_revision': source['source_revision'],
            'expected_revision': source['revision'],
            'spans': [],
        })
        assert reviewed.status_code == 200, reviewed.text

        retried = _claim(connect)
        assert retried is not None and retried[0] == claim[0]
        _process(connect, *retried)
        with db_for(mode) as db:
            result = db.execute('''SELECT state,attempts,source_review_status,score,required_mentioned,
                    required_total,lease_token,lease_until FROM auto_provisional_jobs WHERE snapshot_id=%s''',
                                (claim[0],)).fetchone()
            application = db.execute('SELECT status,score_json FROM applications WHERE id=%s',
                                     (application_id,)).fetchone()
        assert result['state'] == 'done' and result['attempts'] == 1
        assert result['source_review_status'] == 'reviewed'
        assert isinstance(result['score'], int) and result['required_total'] > 0
        assert result['required_mentioned'] <= result['required_total']
        assert result['lease_token'] is None and result['lease_until'] is None
        assert application['status'] == 'submitted' and application['score_json'] is None

        queue = hr.get('/api/jobs/job-backend-python/provisional-queue').json()
        item = next(value for value in queue['items'] if value['application_id'] == application_id)
        assert item['origin'] == 'system_worker' and item['recommendation'] in {
            'threshold_not_configured', 'priority_review', 'needs_review',
        }
        assert item['score'] == result['score'] and item['source_review_status'] == 'reviewed'

        stale_submission = candidate.post('/api/applications', params={
            'job_id': 'job-backend-python', 'filename': 'synthetic-worker-stale.docx',
        }, content=resume_bytes())
        assert stale_submission.status_code == 201, stale_submission.text
        stale_application_id = stale_submission.json()['id']
        stale_mask_path = f'/api/applications/{stale_application_id}/resume/mask'
        stale_source = hr.get(stale_mask_path).json()
        assert hr.put(stale_mask_path, json={
            'source_sha256': stale_source['source_sha256'],
            'expected_source_revision': stale_source['source_revision'],
            'expected_revision': stale_source['revision'],
            'spans': [],
        }).status_code == 200
        stale_claim = _claim(connect)
        assert stale_claim is not None

        import app.postgres_auto_provisional as worker

        score = worker.score_masked_resume

        def change_job_while_scoring(job, source):
            with db_for(mode) as db:
                db.execute("UPDATE jobs SET title=title || ' updated' WHERE id='job-backend-python'")
            return score(job, source)

        monkeypatch.setattr(worker, 'score_masked_resume', change_job_while_scoring)
        _process(connect, *stale_claim)
        with db_for(mode) as db:
            stale_result = db.execute('SELECT state,score FROM auto_provisional_jobs WHERE snapshot_id=%s',
                                      (stale_claim[0],)).fetchone()
            stale_application = db.execute('SELECT status,score_json FROM applications WHERE id=%s',
                                           (stale_application_id,)).fetchone()
        assert stale_result == {'state': 'superseded', 'score': None}
        assert stale_application['status'] == 'submitted' and stale_application['score_json'] is None


def test_postgres_provisional_queue_requires_active_session(mode):  # noqa: F811
    from app.auth import COOKIE_NAME, token_digest

    app = create_app(seed_demo=True)
    with TestClient(app) as hr:
        login(hr, 'hr')
        path = '/api/jobs/job-backend-python/provisional-queue'
        assert hr.get(path).status_code == 200
        with db_for(mode) as db:
            db.execute('DELETE FROM sessions WHERE token_hash=%s',
                       (token_digest(hr.cookies.get(COOKIE_NAME)),))
        assert hr.get(path).status_code == 401
