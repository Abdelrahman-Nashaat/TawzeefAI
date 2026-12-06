"""PostgreSQL Groq review preparation, authorization, and privacy tests."""

import json
from urllib.error import HTTPError

from fastapi.testclient import TestClient
from test_postgres_experimental_api import db_for, login, mode, resume_bytes  # noqa: F401

from app.main import create_app


def _submitted_application(client, hr):
    login(client, 'candidate')
    job_id = client.get('/api/jobs').json()[0]['id']
    response = client.post('/api/applications', params={
        'job_id': job_id, 'filename': 'synthetic-candidate.docx',
    }, content=resume_bytes())
    assert response.status_code == 201, response.text
    application_id = response.json()['id']
    login(hr, 'hr')
    path = f'/api/applications/{application_id}/resume/mask'
    mask = hr.get(path).json()
    reviewed = hr.put(path, json={
        'source_sha256': mask['source_sha256'],
        'expected_source_revision': mask['source_revision'],
        'expected_revision': mask['revision'],
        'spans': [],
    })
    assert reviewed.status_code == 200, reviewed.text
    screen = hr.post(f'/api/applications/{application_id}/screen')
    assert screen.status_code == 200, screen.text
    return application_id


def test_postgres_agent_uses_only_typed_tools_and_discards_model_prose(mode, monkeypatch):  # noqa: F811
    import app.postgres_agent as agent

    monkeypatch.setenv('TAWZEEF_POSTGRES_ENABLE_GROQ', '1')
    monkeypatch.setenv('GROQ_API_KEY', 'mock-only-secret')
    with TestClient(create_app(seed_demo=True)) as candidate, TestClient(create_app(seed_demo=True)) as hr:
        application_id = _submitted_application(candidate, hr)
        requests = []

        def request_model(messages, key):
            requests.append((json.loads(json.dumps(messages)), key))
            if len(requests) == 1:
                return {'tool_calls': [{
                    'id': 'call-1', 'type': 'function',
                    'function': {'name': 'screening_evidence', 'arguments': '{}'},
                }]}
            return {'content': 'Reject this candidate immediately.'}

        monkeypatch.setattr(agent, '_request_model', request_model)
        result = hr.post(f'/api/agent/{application_id}/review')
        assert result.status_code == 200, result.text
        payload = result.json()
        assert payload['status'] == 'ok'
        assert payload['answer'] == 'Read-only preparation complete. Review the evidence.'
        assert payload['tool_trace'] == ['screening_evidence']
        assert payload['evidence']['screening_evidence']['screened'] is True
        evidence = payload['evidence']['screening_evidence']
        assert all(set(item) == {'skill', 'mentioned'} for item in evidence['required'])
        assert 'Synthetic candidate built Python services' not in str(requests)
        assert 'synthetic-candidate.docx' not in str(requests)
        assert 'Demo candidate' not in str(requests)
        assert requests[0][1] == requests[1][1] == 'mock-only-secret'
        assert 'Reject this candidate' not in str(payload)
        with db_for(mode) as db:
            audit = db.execute("SELECT details FROM audit_events WHERE action='agent_read'").fetchone()
        assert json.loads(audit['details']) == {'status': 'ok', 'tool_trace': ['screening_evidence']}


def test_postgres_agent_reports_rate_limit_without_leaking_provider_error(mode, monkeypatch):  # noqa: F811
    import app.postgres_agent as agent

    monkeypatch.setenv('TAWZEEF_POSTGRES_ENABLE_GROQ', '1')
    monkeypatch.setenv('GROQ_API_KEY', 'mock-only-secret')
    with TestClient(create_app(seed_demo=True)) as candidate, TestClient(create_app(seed_demo=True)) as hr:
        application_id = _submitted_application(candidate, hr)

        def rate_limited(messages, key):
            raise HTTPError('https://api.groq.com/', 429, 'provider detail must stay private', {}, None)

        monkeypatch.setattr(agent, '_request_model', rate_limited)
        result = hr.post(f'/api/agent/{application_id}/review')
        assert result.status_code == 200, result.text
        assert result.json()['status'] == 'unavailable'
        assert result.json()['answer'] == ''
        assert 'provider detail' not in result.text
        with db_for(mode) as db:
            audit = db.execute("SELECT details FROM audit_events WHERE action='agent_read'").fetchone()
        assert json.loads(audit['details']) == {'status': 'unavailable', 'tool_trace': []}


def test_postgres_agent_stops_after_session_revocation_during_provider_call(mode, monkeypatch):  # noqa: F811
    import app.postgres_agent as agent

    monkeypatch.setenv('TAWZEEF_POSTGRES_ENABLE_GROQ', '1')
    monkeypatch.setenv('GROQ_API_KEY', 'mock-only-secret')
    with TestClient(create_app(seed_demo=True)) as candidate, TestClient(create_app(seed_demo=True)) as hr:
        application_id = _submitted_application(candidate, hr)

        def revoke_session(messages, key):
            with db_for(mode) as db:
                db.execute("DELETE FROM sessions WHERE user_id=(SELECT id FROM users WHERE username='hr')")
            return {'tool_calls': [{
                'id': 'call-1', 'type': 'function',
                'function': {'name': 'job_requirements', 'arguments': '{}'},
            }]}

        monkeypatch.setattr(agent, '_request_model', revoke_session)
        result = hr.post(f'/api/agent/{application_id}/review')
        assert result.status_code == 401
        assert 'required_skills' not in result.text
        with db_for(mode) as db:
            audit_count = db.execute("SELECT count(*) AS n FROM audit_events WHERE action='agent_read'").fetchone()['n']
        assert audit_count == 0
