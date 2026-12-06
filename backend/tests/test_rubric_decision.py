"""The primary SQLite decision route accepts only a current HR rubric event when supplied."""

import json
from io import BytesIO

import pytest
from conftest import review_resume_mask
from docx import Document
from fastapi.testclient import TestClient

from app.db import connect
from app.main import create_app


@pytest.fixture
def state(tmp_path):
    path = tmp_path / 'rubric-decision.sqlite3'
    with TestClient(create_app(path, seed_demo=True)) as client:
        yield client, path


def login(client, role):
    response = client.post('/api/auth/login', json={'username': role, 'password': f'{role}-demo-only'})
    assert response.status_code == 200, response.text


def create_application(client):
    document = Document()
    document.add_paragraph('Name: Synthetic Candidate')
    document.add_paragraph('Built Python and SQL services.')
    data = BytesIO()
    document.save(data)
    response = client.post('/api/applications', params={
        'job_id': 'job-backend-python', 'filename': 'resume.docx',
    }, content=data.getvalue())
    assert response.status_code == 201, response.text
    return response.json()['id']


def save_rubric_review(client, application_id):
    criterion = client.post('/api/jobs/job-backend-python/rubric/criteria', json={
        'category': 'mandatory', 'label': 'Python',
    })
    assert criterion.status_code == 201, criterion.text
    criterion_ref = criterion.json()['criterion_ref']
    review_resume_mask(client, application_id)
    source = client.get(f'/api/applications/{application_id}/rubric/source').json()
    start = source['text'].index('Python')
    evidence = client.post(f'/api/applications/{application_id}/rubric/evidence', json={
        'start': start, 'end': start + len('Python'),
        'expected_source_sha256': source['source_sha256'],
        'expected_source_context': source['source_context'],
    })
    assert evidence.status_code == 201, evidence.text
    assessment = client.post(f'/api/applications/{application_id}/rubric/assessment', json={
        'judgments': [{'criterion_ref': criterion_ref, 'status': 'met',
                       'evidence_refs': [evidence.json()['evidence_ref']]}],
        'expected_source_context': source['source_context'],
    })
    assert assessment.status_code == 201, assessment.text
    return assessment.json()['audit_event_id']


def test_current_rubric_event_can_support_hr_advancement_and_is_audited(state):
    client, path = state
    login(client, 'candidate')
    application_id = create_application(client)
    login(client, 'hr')
    event_id = save_rubric_review(client, application_id)
    latest = client.get(f'/api/applications/{application_id}/rubric/assessment').json()
    assert latest['audit_event_id'] == event_id and latest['outdated'] is False

    response = client.post(f'/api/applications/{application_id}/decision', json={
        'decision': 'advance', 'rubric_event_id': event_id,
    })
    assert response.status_code == 200, response.text
    assert response.json()['status'] == 'advanced'
    with connect(path) as db:
        event = db.execute("""SELECT details FROM audit_events
            WHERE application_id=? AND action='decision' ORDER BY id DESC LIMIT 1""",
            (application_id,)).fetchone()
    assert json.loads(event['details'])['rubric_event_id'] == event_id


def test_unknown_old_stale_and_wrong_action_rubric_events_are_rejected(state):
    client, path = state
    login(client, 'candidate')
    application_id = create_application(client)
    login(client, 'hr')
    url = f'/api/applications/{application_id}/decision'
    assert client.post(url, json={'decision': 'advance', 'rubric_event_id': 999999}).status_code == 409

    old_event = save_rubric_review(client, application_id)
    latest_event = save_rubric_review(client, application_id)
    assert old_event != latest_event
    assert client.post(url, json={'decision': 'advance', 'rubric_event_id': old_event}).status_code == 409
    assert client.post(url, json={'decision': 'reject', 'rubric_event_id': latest_event,
                                  'note': 'Invalid event action'}).status_code == 422

    with connect(path) as db:
        db.execute("UPDATE jobs SET title=title || ' revised' WHERE id='job-backend-python'")
    assert client.post(url, json={'decision': 'advance', 'rubric_event_id': latest_event}).status_code == 409

    current_event = save_rubric_review(client, application_id)
    with connect(path) as db:
        db.execute('''UPDATE rubric_assessments SET assessment_json='{}'
            WHERE id=(SELECT reference_id FROM rubric_audit_events WHERE id=?)''', (current_event,))
    assert client.post(url, json={'decision': 'advance', 'rubric_event_id': current_event}).status_code == 409
    assert client.get(f'/api/applications/{application_id}').json()['status'] == 'submitted'
