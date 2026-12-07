"""PostgreSQL rubric timeline records bounded metadata and denies non-HR users."""

from fastapi.testclient import TestClient
from test_postgres_experimental_api import db_for, login, mode  # noqa: F401

from app.main import create_app


def test_postgres_rubric_timeline_records_filters_and_pages(mode):  # noqa: F811
    with TestClient(create_app(seed_demo=True)) as candidate, TestClient(create_app(seed_demo=True)) as hr:
        path = '/api/audit/rubric'
        assert candidate.get(path).status_code == 401
        login(candidate, 'candidate')
        login(hr, 'hr')
        assert candidate.get(path).status_code == 403
        job_id = 'job-backend-python'
        criterion = hr.post(f'/api/jobs/{job_id}/rubric/criteria', json={
            'category': 'experience', 'label': 'PostgreSQL audit timeline criterion',
        })
        assert criterion.status_code == 201, criterion.text
        created = hr.get(path, params={'job_id': job_id, 'limit': 1})
        assert created.status_code == 200, created.text
        first = created.json()
        assert len(first['events']) == 1
        assert first['events'][0]['action'] == 'criterion_created'
        assert first['events'][0]['job_id'] == job_id
        criterion_id = int(criterion.json()['criterion_ref'][2:])
        assert first['events'][0]['reference_id'] == criterion_id
        assert first['next_before'] is None
        assert 'label' not in first['events'][0]

        with db_for(mode) as db:
            hr_id = db.execute("SELECT id FROM users WHERE username='hr'").fetchone()['id']
            other_job = db.execute('SELECT id FROM jobs WHERE id<>%s ORDER BY id LIMIT 1',
                                   (job_id,)).fetchone()['id']
            db.execute('''INSERT INTO rubric_audit_events(actor_id,action,job_id,reference_id)
                VALUES (%s,'criterion_created',%s,101),(%s,'criterion_created',%s,102)''',
                (hr_id, job_id, hr_id, other_job))
        page = hr.get(path, params={'job_id': job_id, 'limit': 1}).json()
        assert page['events'][0]['reference_id'] == 101
        assert page['next_before'] == page['events'][0]['id']
        next_page = hr.get(path, params={
            'job_id': job_id, 'limit': 1, 'before': page['next_before'],
        }).json()
        assert next_page['events'][0]['action'] == 'criterion_created'
        assert next_page['events'][0]['reference_id'] == criterion_id
        assert next_page['next_before'] is None
        assert hr.get(path, params={'application_id': 0}).status_code == 422
        assert hr.get(path, params={'before': 9223372036854775808}).status_code == 422
        assert 'PostgreSQL audit timeline criterion' not in repr(first)
