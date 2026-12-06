"""Filtered, HR-only PostgreSQL audit timeline with detail minimization."""

import json

from fastapi.testclient import TestClient
from test_postgres_experimental_api import db_for, login, mode, resume_bytes  # noqa: F401

from app.main import create_app


def test_postgres_legacy_global_audit_matches_primary_hr_access_and_shape(mode):  # noqa: F811
    with (TestClient(create_app(seed_demo=True)) as candidate,
          TestClient(create_app(seed_demo=True)) as hr):
        path = '/api/audit'
        assert candidate.get(path).status_code == 401
        login(candidate, 'candidate')
        login(hr, 'hr')
        assert candidate.get(path).status_code == 403

        job = 'job-backend-python'
        created = candidate.post('/api/applications', params={
            'job_id': job, 'filename': 'synthetic.docx'}, content=resume_bytes())
        assert created.status_code == 201, created.text
        application_id = created.json()['id']
        with db_for(mode) as db:
            hr_id = db.execute("SELECT id FROM users WHERE username='hr'").fetchone()['id']
            db.execute('''INSERT INTO audit_events(application_id,actor_id,action,details)
                VALUES (%s,%s,'decision',%s)''', (
                application_id, hr_id, json.dumps({'decision': 'reject', 'note': 'HR review note'})))

        response = hr.get(path)
        assert response.status_code == 200
        events = response.json()
        decision = next(event for event in events if event['action'] == 'decision')
        assert set(decision) == {'id', 'application_id', 'actor_id', 'action', 'details', 'created_at'}
        assert decision['application_id'] == application_id
        assert decision['actor_id'] == hr_id
        assert json.loads(decision['details']) == {'decision': 'reject', 'note': 'HR review note'}


def test_postgres_legacy_global_audit_rechecks_session(mode):  # noqa: F811
    from app.auth import COOKIE_NAME, token_digest

    app = create_app(seed_demo=True)
    with TestClient(app) as hr:
        login(hr, 'hr')
        assert hr.get('/api/audit').status_code == 200
        with db_for(mode) as db:
            db.execute('DELETE FROM sessions WHERE token_hash=%s',
                       (token_digest(hr.cookies.get(COOKIE_NAME)),))
        assert hr.get('/api/audit').status_code == 401


def test_postgres_global_audit_filters_pages_and_redacts_details(mode):  # noqa: F811
    with (TestClient(create_app(seed_demo=True)) as candidate,
          TestClient(create_app(seed_demo=True)) as other,
          TestClient(create_app(seed_demo=True)) as hr):
        path = '/api/audit/timeline'
        assert candidate.get(path).status_code == 401
        login(candidate, 'candidate')
        login(other, 'candidate2')
        login(hr, 'hr')
        assert candidate.get(path).status_code == 403
        assert other.get(path).status_code == 403

        job = 'job-backend-python'
        created = candidate.post('/api/applications', params={
            'job_id': job, 'filename': 'synthetic.docx'}, content=resume_bytes())
        assert created.status_code == 201, created.text
        application_id = created.json()['id']
        with db_for(mode) as db:
            hr_id = db.execute("SELECT id FROM users WHERE username='hr'").fetchone()['id']
            db.execute('''INSERT INTO audit_events(application_id,actor_id,action,details)
                VALUES (%s,%s,'screened',%s),(%s,%s,'decision',%s),(%s,%s,'note_added',%s)''', (
                application_id, hr_id, json.dumps({'method': 'keyword_mentions_v1', 'score': 72,
                    'required_mentioned': 3, 'required_total': 4, 'resume_excerpt': 'PRIVATE RESUME MARKER'}),
                application_id, hr_id, json.dumps({'decision': 'reject', 'note': 'PRIVATE NOTE MARKER'}),
                application_id, hr_id, json.dumps({'free_text': 'PRIVATE OTHER MARKER'})))

        page_one = hr.get(path, params={'job_id': job, 'limit': 1})
        assert page_one.status_code == 200, page_one.text
        first = page_one.json()
        assert len(first['events']) == 1
        assert first['events'][0]['action'] == 'note_added'
        assert first['events'][0]['summary'] == {}
        assert first['next_before'] == first['events'][0]['id']
        second = hr.get(path, params={'job_id': job, 'limit': 1,
                                      'before': first['next_before']}).json()
        assert second['events'][0]['action'] == 'decision'
        assert second['events'][0]['summary'] == {'decision': 'reject'}
        third = hr.get(path, params={'job_id': job, 'limit': 1,
                                     'before': second['next_before']}).json()
        assert third['events'][0]['action'] == 'screened'
        assert third['events'][0]['summary'] == {
            'method': 'keyword_mentions_v1', 'score': 72,
            'required_mentioned': 3, 'required_total': 4}
        fourth = hr.get(path, params={'job_id': job, 'limit': 1,
                                      'before': third['next_before']}).json()
        assert fourth['events'][0]['action'] == 'submitted'
        assert fourth['next_before'] is None
        assert all(marker not in json.dumps(response) for response in
                   (first, second, third, fourth)
                   for marker in ('PRIVATE RESUME MARKER', 'PRIVATE NOTE MARKER', 'PRIVATE OTHER MARKER'))

        scoped = hr.get(path, params={'application_id': application_id,
                                      'job_id': 'other-job'}).json()
        assert scoped['events'] == []
        assert hr.get(path, params={'application_id': 0}).status_code == 422
        assert hr.get(path, params={'limit': 0}).status_code == 422


def test_postgres_global_audit_rechecks_session(mode):  # noqa: F811
    from app.auth import COOKIE_NAME, token_digest

    app = create_app(seed_demo=True)
    with TestClient(app) as hr:
        login(hr, 'hr')
        path = '/api/audit/timeline'
        assert hr.get(path).status_code == 200
        with db_for(mode) as db:
            db.execute('DELETE FROM sessions WHERE token_hash=%s',
                       (token_digest(hr.cookies.get(COOKIE_NAME)),))
        assert hr.get(path).status_code == 401
