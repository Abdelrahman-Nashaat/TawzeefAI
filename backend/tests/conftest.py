from datetime import UTC, datetime, timedelta

import pytest

from app.db import connect
from app.scheduling import utc_text


def review_resume_mask(client, application_id, spans=None):
    """Perform an explicit HR mask review in API tests, then restore the caller."""
    identity_response = client.get('/api/auth/me')
    previous = identity_response.json() if identity_response.status_code == 200 else None
    hr_login = client.post('/api/auth/login', json={'username': 'hr', 'password': 'hr-demo-only'})
    assert hr_login.status_code == 200
    path = f'/api/applications/{application_id}/resume/mask'
    view = client.get(path)
    assert view.status_code == 200, view.text
    saved = client.put(path, json={
        'source_sha256': view.json()['source_sha256'],
        'expected_source_revision': view.json()['source_revision'],
        'expected_revision': view.json()['revision'],
        'spans': spans or [],
    })
    assert saved.status_code == 200, saved.text
    if previous and previous.get('username') != 'hr' and previous.get('username') in {'candidate', 'employee'}:
        restored = client.post('/api/auth/login', json={
            'username': previous['username'], 'password': f"{previous['username']}-demo-only",
        })
        assert restored.status_code == 200
    return saved.json()


@pytest.fixture
def accepted_offer():
    def prepare(client, application_id):
        now = datetime.now(UTC)
        with connect(client.app.state.database_path) as db:
            candidate = db.execute('SELECT candidate_id FROM applications WHERE id=?', (application_id,)).fetchone()[0]
            hr = db.execute("SELECT id FROM users WHERE username='hr'").fetchone()[0]
            interview = db.execute('''INSERT INTO interviews(application_id,candidate_id,start_at,end_at,interviewer,interviewer_key,created_by)
                VALUES (?,?,?,?,?,?,?)''', (application_id, candidate, utc_text(now - timedelta(hours=2)),
                                            utc_text(now - timedelta(hours=1)), 'HR', 'hr', hr)).lastrowid
            db.execute('INSERT INTO interview_completions(interview_id,recorded_by) VALUES (?,?)', (interview, hr))
        response = client.post(f'/api/applications/{application_id}/offers', json={'details': 'Synthetic offer'})
        assert response.status_code == 201, response.text
        offer_id = response.json()['id']
        assert client.post('/api/auth/login', json={'username': 'candidate', 'password': 'candidate-demo-only'}).status_code == 200
        assert client.post(f'/api/offers/{offer_id}/respond', json={'decision': 'accepted'}).status_code == 200
        assert client.post('/api/auth/login', json={'username': 'hr', 'password': 'hr-demo-only'}).status_code == 200
    return prepare
