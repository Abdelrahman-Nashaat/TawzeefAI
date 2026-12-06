"""Candidate status turns remain owner-bound and reflect current PostgreSQL state."""

from datetime import UTC, datetime, timedelta

from conftest import review_resume_mask
from fastapi.testclient import TestClient
from test_postgres_experimental_api import login, mode, resume_bytes  # noqa: F401

from app.main import create_app


def test_saved_status_turns_are_candidate_owned_current_and_private(mode):  # noqa: F811
    with (TestClient(create_app(seed_demo=True)) as candidate,
          TestClient(create_app(seed_demo=True)) as other,
          TestClient(create_app(seed_demo=True)) as employee,
          TestClient(create_app(seed_demo=True)) as hr):
        login(candidate, 'candidate')
        login(other, 'candidate2')
        login(employee, 'employee')
        login(hr, 'hr')

        job = candidate.get('/api/jobs').json()[0]['id']
        application = candidate.post('/api/applications',
            params={'job_id': job, 'filename': 'resume.docx'}, content=resume_bytes()).json()['id']
        conversation = candidate.post('/api/knowledge/conversations')
        assert conversation.status_code == 201
        conversation_id = conversation.json()['id']
        path = f'/api/knowledge/conversations/{conversation_id}/turns'

        status = candidate.post(path, json={
            'question': 'Where is my application?',
            'mode': 'application_status',
            'application_id': application,
        })
        assert status.status_code == 201, status.text
        assert status.json()['mode'] == 'application_status'
        assert status.json()['stage'] == 'applied'
        assert status.json()['sources'] == []
        assert status.json()['suggestions'] == []
        assert 'Synthetic candidate built Python services' not in status.text
        assert 'score' not in status.json()

        review_resume_mask(hr, application)
        assert hr.post(f'/api/applications/{application}/screen').status_code == 200
        turns = candidate.get(path)
        assert turns.status_code == 200, turns.text
        assert turns.json()['items'][0]['stage'] == 'screened'

        assert hr.post(f'/api/applications/{application}/decision',
                       json={'decision': 'reject', 'note': 'Private HR rationale'}).status_code == 200
        turns = candidate.get(path).json()['items'][0]
        assert turns['stage'] == 'rejected'
        assert 'Private HR rationale' not in str(turns)

        other_conversation = other.post('/api/knowledge/conversations').json()['id']
        assert other.get(path).status_code == 404
        assert other.post(f'/api/knowledge/conversations/{other_conversation}/turns', json={
            'question': 'Status?', 'mode': 'application_status', 'application_id': application,
        }).status_code == 404
        employee_conversation = employee.post('/api/knowledge/conversations').json()['id']
        assert employee.post(f'/api/knowledge/conversations/{employee_conversation}/turns', json={
            'question': 'Status?', 'mode': 'application_status', 'application_id': application,
        }).status_code == 403


def test_status_mode_rejects_model_and_knowledge_options(mode):  # noqa: F811
    with TestClient(create_app(seed_demo=True)) as candidate:
        login(candidate, 'candidate')
        conversation = candidate.post('/api/knowledge/conversations').json()['id']
        path = f'/api/knowledge/conversations/{conversation}/turns'
        payload = {'question': 'Status?', 'mode': 'application_status', 'application_id': 1}
        for extra in ({'generate_answer': True}, {'experimental_hybrid': True}, {'collection': 'handbook'}):
            response = candidate.post(path, json=payload | extra)
            assert response.status_code == 422
        assert candidate.post(path, json=payload | {'application_id': True}).status_code == 422


def test_primary_conversation_routes_reuse_postgres_knowledge_and_status_turns(mode):  # noqa: F811
    with (TestClient(create_app(seed_demo=True)) as candidate,
          TestClient(create_app(seed_demo=True)) as other,
          TestClient(create_app(seed_demo=True)) as hr):
        login(candidate, 'candidate')
        login(other, 'candidate2')
        login(hr, 'hr')

        created = candidate.post('/api/conversations', json={'title': '  My questions  '})
        assert created.status_code == 201, created.text
        conversation = created.json()
        assert conversation['title'] == 'My questions'
        conversation_id = conversation['id']
        assert candidate.get('/api/conversations').json() == [conversation]

        document = hr.post('/api/knowledge/documents/text', json={
            'title': 'Candidate handbook', 'text': 'Synthetic annual leave requires prior approval.',
            'audience': 'public', 'collection': 'handbook',
        })
        assert document.status_code == 201, document.text
        answer = candidate.post(f'/api/conversations/{conversation_id}/messages', json={
            'question': 'annual leave', 'mode': 'policy',
        })
        assert answer.status_code == 201, answer.text
        assert answer.json()['mode'] == 'extractive'
        assert answer.json()['sources'][0]['title'] == 'Candidate handbook'

        job = candidate.get('/api/jobs').json()[0]['id']
        application = candidate.post('/api/applications',
            params={'job_id': job, 'filename': 'resume.docx'}, content=resume_bytes()).json()['id']
        status = candidate.post(f'/api/conversations/{conversation_id}/messages', json={
            'question': 'Where is my application?', 'mode': 'application_status',
            'application_id': application,
        })
        assert status.status_code == 201, status.text
        assert status.json()['mode'] == 'application_status'
        assert status.json()['stage'] == 'applied'
        assert status.json()['sources'] == []
        assert 'Synthetic candidate built Python services' not in status.text

        history = candidate.get(f'/api/conversations/{conversation_id}')
        assert history.status_code == 200, history.text
        assert [item['mode'] for item in history.json()['messages']] == ['extractive', 'application_status']
        assert other.get(f'/api/conversations/{conversation_id}').status_code == 404
        assert other.post(f'/api/conversations/{conversation_id}/messages', json={
            'question': 'annual leave',
        }).status_code == 404
        assert candidate.post('/api/conversations', json={'title': '   '}).status_code == 422


def test_status_turn_exposes_candidate_slots_then_scheduled_interview(mode):  # noqa: F811
    with TestClient(create_app(seed_demo=True)) as candidate, TestClient(create_app(seed_demo=True)) as hr:
        login(candidate, 'candidate')
        login(hr, 'hr')
        job = candidate.get('/api/jobs').json()[0]['id']
        application = candidate.post('/api/applications',
            params={'job_id': job, 'filename': 'resume.docx'}, content=resume_bytes()).json()['id']
        review_resume_mask(hr, application)
        assert hr.post(f'/api/applications/{application}/screen').status_code == 200
        assert hr.post(f'/api/applications/{application}/decision',
                       json={'decision': 'advance'}).status_code == 200

        start = datetime.now(UTC) + timedelta(days=1)
        slot = hr.post('/api/slots', json={
            'start_at': start.isoformat(),
            'end_at': (start + timedelta(hours=1)).isoformat(),
            'interviewer': 'Example Interviewer',
        })
        assert slot.status_code == 201, slot.text

        conversation = candidate.post('/api/knowledge/conversations').json()['id']
        path = f'/api/knowledge/conversations/{conversation}/turns'
        response = candidate.post(path, json={
            'question': 'What happens next?', 'mode': 'application_status',
            'application_id': application,
        })
        assert response.status_code == 201, response.text
        status = response.json()
        assert status['stage'] == 'shortlisted'
        assert status['interview'] is None
        assert [item['id'] for item in status['available_slots']] == [slot.json()['id']]
        assert status['slots_truncated'] is False
        assert 'score' not in status

        booked = candidate.post(f"/api/slots/{slot.json()['id']}/book",
                                json={'application_id': application})
        assert booked.status_code == 201, booked.text
        refreshed = candidate.get(path)
        assert refreshed.status_code == 200, refreshed.text
        turn = refreshed.json()['items'][0]
        assert turn['stage'] == 'interview_scheduled'
        assert turn['interview']['interviewer'] == 'Example Interviewer'
        assert turn['interview']['completed'] is False
        assert turn['available_slots'] == []
