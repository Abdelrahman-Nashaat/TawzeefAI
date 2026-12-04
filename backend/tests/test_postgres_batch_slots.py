"""HR-approved PostgreSQL batch slot release and candidate ownership."""
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from test_postgres_experimental_api import db_for, login, mode, resume_bytes  # noqa: F401

from app.main import create_app


def advanced_application(candidate, hr):
    job_id = candidate.get('/api/jobs').json()[0]['id']
    response = candidate.post('/api/applications', params={'job_id': job_id, 'filename': 'resume.docx'},
                              content=resume_bytes())
    assert response.status_code == 201, response.text
    application_id = response.json()['id']
    assert hr.post(f'/api/applications/{application_id}/screen').status_code == 200
    assert hr.post(f'/api/applications/{application_id}/decision', json={'decision': 'advance'}).status_code == 200
    return application_id


def test_batch_slot_preview_commit_is_atomic_audited_and_owner_scoped(mode):  # noqa: F811
    with (TestClient(create_app(seed_demo=True)) as candidate_a,
          TestClient(create_app(seed_demo=True)) as candidate_b,
          TestClient(create_app(seed_demo=True)) as hr):
        for client, username in ((candidate_a, 'candidate'), (candidate_b, 'candidate2'), (hr, 'hr')):
            login(client, username)
        applications = [advanced_application(candidate_a, hr), advanced_application(candidate_b, hr)]
        start = datetime.now(UTC) + timedelta(days=4)
        items = [
            {'application_id': applications[0], 'start_at': start.isoformat(),
             'end_at': (start + timedelta(minutes=45)).isoformat(), 'interviewer': 'Batch Interviewer A'},
            {'application_id': applications[1], 'start_at': (start + timedelta(hours=1)).isoformat(),
             'end_at': (start + timedelta(hours=1, minutes=45)).isoformat(), 'interviewer': 'Batch Interviewer B'},
        ]
        assert candidate_a.post('/api/slots/batches/preview', json={'items': items}).status_code == 403
        preview = hr.post('/api/slots/batches/preview', json={'items': items})
        assert preview.status_code == 201, preview.text
        proposal = preview.json()
        assert [item['application_id'] for item in proposal['items']] == applications
        with db_for(mode) as db:
            assert db.execute('''SELECT count(*) AS n FROM interview_slots
                WHERE target_application_id=ANY(%s)''', (applications,)).fetchone()['n'] == 0
        commit = hr.post(f"/api/slots/batches/{proposal['proposal_id']}/commit",
                         json={'fingerprint': proposal['fingerprint']})
        assert commit.status_code == 200, commit.text
        slots = commit.json()['slots']
        assert [slot['application_id'] for slot in slots] == applications
        assert len({slot['id'] for slot in slots}) == 2
        assert hr.post(f"/api/slots/batches/{proposal['proposal_id']}/commit",
                       json={'fingerprint': proposal['fingerprint']}).status_code == 409
        assert [item['id'] for item in candidate_a.get('/api/slots', params={'application_id': applications[0]}).json()] == [slots[0]['id']]
        assert [item['id'] for item in candidate_b.get('/api/slots', params={'application_id': applications[1]}).json()] == [slots[1]['id']]
        with db_for(mode) as db:
            assert db.execute('''SELECT count(*) AS n FROM slot_audit_events
                WHERE action='created_private' AND slot_id=ANY(%s)''', ([slot['id'] for slot in slots],)).fetchone()['n'] == 2
            assert db.execute("SELECT status FROM slot_batches WHERE id=%s", (proposal['proposal_id'],)).fetchone()['status'] == 'committed'


def test_batch_preview_conflict_and_candidate_change_block_commit(mode):  # noqa: F811
    with (TestClient(create_app(seed_demo=True)) as candidate_a,
          TestClient(create_app(seed_demo=True)) as candidate_b,
          TestClient(create_app(seed_demo=True)) as hr):
        for client, username in ((candidate_a, 'candidate'), (candidate_b, 'candidate2'), (hr, 'hr')):
            login(client, username)
        first = advanced_application(candidate_a, hr)
        second = advanced_application(candidate_b, hr)
        start = datetime.now(UTC) + timedelta(days=6)
        overlapping = [
            {'application_id': first, 'start_at': start.isoformat(),
             'end_at': (start + timedelta(hours=1)).isoformat(), 'interviewer': 'Shared Interviewer'},
            {'application_id': second, 'start_at': (start + timedelta(minutes=30)).isoformat(),
             'end_at': (start + timedelta(hours=1, minutes=30)).isoformat(), 'interviewer': 'Shared Interviewer'},
        ]
        rejected = hr.post('/api/slots/batches/preview', json={'items': overlapping})
        assert rejected.status_code == 409
        proposal = hr.post('/api/slots/batches/preview', json={'items': [overlapping[0]]})
        assert proposal.status_code == 201, proposal.text
        data = proposal.json()
        with db_for(mode) as db:
            candidate_b_id = db.execute("SELECT id FROM users WHERE username='candidate2'").fetchone()['id']
            db.execute('UPDATE applications SET candidate_id=%s WHERE id=%s', (candidate_b_id, first))
        assert candidate_a.post(f"/api/slots/batches/{data['proposal_id']}/commit",
                                json={'fingerprint': data['fingerprint']}).status_code == 403
        commit = hr.post(f"/api/slots/batches/{data['proposal_id']}/commit",
                         json={'fingerprint': data['fingerprint']})
        assert commit.status_code == 409
        with db_for(mode) as db:
            assert db.execute('SELECT count(*) AS n FROM interview_slots WHERE target_application_id=%s', (first,)).fetchone()['n'] == 0
            assert db.execute("SELECT status FROM slot_batches WHERE id=%s", (data['proposal_id'],)).fetchone()['status'] == 'pending'
