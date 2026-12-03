import json
from types import SimpleNamespace

from conftest import review_resume_mask
from fastapi.testclient import TestClient
from langgraph.checkpoint.sqlite import SqliteSaver

from app.db import connect
from app.graph_orchestrator import _config, _view, build_review_graph
from app.main import create_app


def login(client, role):
    assert client.post('/api/auth/login', json={
        'username': role, 'password': f'{role}-demo-only',
    }).status_code == 200


def test_matching_graph_exposes_reviewed_evidence_and_fails_closed_on_change(tmp_path):
    path = tmp_path / 'matching.sqlite3'
    with TestClient(create_app(path, seed_demo=True)) as client:
        login(client, 'hr')
        source = 'Skills\nPython services\nProjects\nBuilt a reliable worker'
        with connect(path) as db:
            candidate = db.execute("SELECT id FROM users WHERE username='candidate'").fetchone()[0]
            app_id = db.execute('''INSERT INTO applications(candidate_id,job_id,filename,resume_text)
                VALUES (?, 'job-backend-python', 'synthetic.docx', ?)''', (candidate, source)).lastrowid
        review_resume_mask(client, app_id)
        source_context = client.get(f'/api/applications/{app_id}/rubric/source').json()

        criteria_endpoint = '/api/jobs/job-backend-python/rubric/criteria'
        required = client.post(criteria_endpoint, json={'category': 'mandatory', 'label': 'Python'}).json()
        projects = client.post(criteria_endpoint, json={'category': 'projects', 'label': 'Reliable worker'}).json()
        evidence = client.post(f'/api/applications/{app_id}/rubric/evidence', json={
            'start': source.index('Python services'), 'end': source.index('Python services') + len('Python services'),
            'expected_source_sha256': source_context['source_sha256'],
            'expected_source_context': source_context['source_context'],
        }).json()
        assessment = client.post(f'/api/applications/{app_id}/rubric/assessment', json={
            'judgments': [{'criterion_ref': required['criterion_ref'], 'status': 'met',
                           'evidence_refs': [evidence['evidence_ref']]}],
            'expected_source_context': source_context['source_context'],
        })
        assert assessment.status_code == 201, assessment.text
        with connect(path) as db:
            row = db.execute('SELECT id,result_json FROM rubric_assessments WHERE application_id=?', (app_id,)).fetchone()
            altered = json.loads(row['result_json'])
            altered['minimum_score'] = 99
            db.execute('UPDATE rubric_assessments SET result_json=? WHERE id=?', (json.dumps(altered), row['id']))
        assert client.get(f'/api/applications/{app_id}/rubric/assessment').json()['result']['minimum_score'] == 40
        response = client.post('/api/graph-reviews', json={'application_id': app_id})
        assert response.status_code == 201, response.text
        review = response.json()
        report = review['state']['matching_specialist']
        assert report['status'] == 'current'
        components = {component['category']: component for component in report['components']}
        assert components['mandatory'] == {'category': 'mandatory', 'weight': 40,
            'minimum_points': 40.0, 'maximum_points': 40.0, 'covered_weight': 40.0,
            'counts': {'met': 1, 'missing': 0, 'unknown': 0}, 'unconfigured': False}
        assert components['projects']['minimum_points'] == 0.0
        assert components['projects']['maximum_points'] == 15.0
        assert components['education']['unconfigured'] is True
        assert all('claims' not in component for component in components.values())
        assert report['bounds']['minimum'] == 40
        python = next(item for item in report['criteria'] if item['criterion_ref'] == required['criterion_ref'])
        assert python['status'] == 'met'
        assert python['evidence'][0]['excerpt'] == 'Python services'
        project = next(item for item in report['criteria'] if item['criterion_ref'] == projects['criterion_ref'])
        assert project['status'] == 'unknown' and project['evidence'] == [] and project['question_ar']
        with SqliteSaver.from_conn_string(str(path)) as saver:
            snapshot = build_review_graph(path, saver).get_state(_config(review['id']))
            assert 'Python services' not in str(snapshot.values)
            assert 'Reliable worker' not in str(snapshot.values)
        with connect(path) as db:
            original_job = db.execute("SELECT required_skills FROM jobs WHERE id='job-backend-python'").fetchone()[0]
            db.execute("UPDATE jobs SET required_skills='[\"Rust\"]' WHERE id='job-backend-python'")
        stale_job = client.get(f"/api/graph-reviews/{review['id']}").json()['state']
        assert stale_job['matching_specialist']['status'] == 'stale' and 'matching' not in stale_job
        with connect(path) as db:
            db.execute("UPDATE jobs SET required_skills=? WHERE id='job-backend-python'", (original_job,))
            assert db.execute('SELECT count(*) FROM rubric_assessments').fetchone()[0] == 1
            db.execute('UPDATE rubric_evidence SET excerpt=? WHERE id=?', ('changed', int(evidence['evidence_ref'][2:])))
        updated = client.get(f"/api/graph-reviews/{review['id']}").json()
        assert updated['state']['matching_specialist']['status'] == 'stale'
        assert 'matching' not in updated['state']
        assert 'Python services' not in str(updated['state']['matching_specialist'])
        assert client.get(f'/api/applications/{app_id}/rubric/assessment').json()['outdated'] is True
        comparison = client.get('/api/jobs/job-backend-python/rubric/comparison').json()
        assert next(item for item in comparison['applications'] if item['application_id'] == app_id)['status'] == 'outdated'
        assert client.post(f'/api/applications/{app_id}/rubric/assessment', json={'judgments': [
            {'criterion_ref': required['criterion_ref'], 'status': 'met', 'evidence_refs': [evidence['evidence_ref']]},
        ]}).status_code == 409
        login(client, 'candidate')
        assert client.get(f"/api/graph-reviews/{review['id']}").status_code == 403


def test_assessment_fingerprint_detects_changed_labels_and_unversioned_history(tmp_path):
    path = tmp_path / 'matching-label.sqlite3'
    with TestClient(create_app(path, seed_demo=True)) as client:
        login(client, 'hr')
        with connect(path) as db:
            candidate = db.execute("SELECT id FROM users WHERE username='candidate'").fetchone()[0]
            app_id = db.execute('''INSERT INTO applications(candidate_id,job_id,filename,resume_text)
                VALUES (?, 'job-backend-python', 'synthetic.docx', 'Skills\nPython')''', (candidate,)).lastrowid
        review_resume_mask(client, app_id)
        criterion = client.post('/api/jobs/job-backend-python/rubric/criteria', json={
            'category': 'mandatory', 'label': 'Python',
        }).json()
        endpoint = f'/api/applications/{app_id}/rubric/assessment'
        source = client.get(f'/api/applications/{app_id}/rubric/source').json()
        assert client.post(endpoint, json={'judgments': [], 'expected_source_context': source['source_context']}).status_code == 201
        assert client.get(endpoint).json()['outdated'] is False
        with connect(path) as db:
            db.execute('UPDATE rubric_criteria SET label=? WHERE id=?', ('Rust', int(criterion['criterion_ref'][2:])))
        assert client.get(endpoint).json()['outdated'] is True
        comparison = client.get('/api/jobs/job-backend-python/rubric/comparison').json()
        assert next(item for item in comparison['applications'] if item['application_id'] == app_id)['status'] == 'outdated'
        review = client.post('/api/graph-reviews', json={'application_id': app_id}).json()
        assert review['state']['matching_specialist']['status'] == 'outdated'
        assert client.post(endpoint, json={'judgments': [], 'expected_source_context': source['source_context']}).status_code == 201
        assert client.get(endpoint).json()['outdated'] is False
        review = client.post('/api/graph-reviews', json={'application_id': app_id}).json()
        assert review['state']['matching_specialist']['status'] == 'current'
        with connect(path) as db:
            db.execute('UPDATE applications SET resume_text=? WHERE id=?', ('Skills\nPython\nProjects\nNew work', app_id))
        review_resume_mask(client, app_id)
        assert client.get(endpoint).json()['outdated'] is True
        source = client.get(f'/api/applications/{app_id}/rubric/source').json()
        review = client.post('/api/graph-reviews', json={'application_id': app_id}).json()
        assert review['state']['matching_specialist']['status'] == 'outdated'
        assert client.post(endpoint, json={'judgments': [], 'expected_source_context': source['source_context']}).status_code == 201
        assert client.get(endpoint).json()['outdated'] is False
        with connect(path) as db:
            db.execute('UPDATE rubric_assessments SET criteria_fingerprint=NULL WHERE application_id=?', (app_id,))
        assert client.get(endpoint).json()['outdated'] is True
        assert client.post('/api/graph-reviews', json={'application_id': app_id}).json()['state']['matching_specialist']['status'] == 'outdated'


def test_matching_graph_distinguishes_not_assessed_and_outdated(tmp_path):
    path = tmp_path / 'matching-missing.sqlite3'
    with TestClient(create_app(path, seed_demo=True)) as client:
        login(client, 'hr')
        with connect(path) as db:
            candidate = db.execute("SELECT id FROM users WHERE username='candidate'").fetchone()[0]
            app_id = db.execute('''INSERT INTO applications(candidate_id,job_id,filename,resume_text)
                VALUES (?, 'job-backend-python', 'synthetic.docx', 'Skills\nPython')''', (candidate,)).lastrowid
        review_resume_mask(client, app_id)
        review = client.post('/api/graph-reviews', json={'application_id': app_id}).json()
        assert review['state']['matching_specialist']['status'] == 'not_assessed'
        criterion = client.post('/api/jobs/job-backend-python/rubric/criteria', json={
            'category': 'mandatory', 'label': 'Python',
        }).json()
        source = client.get(f'/api/applications/{app_id}/rubric/source').json()
        assert client.post(f'/api/applications/{app_id}/rubric/assessment', json={
            'judgments': [], 'expected_source_context': source['source_context'],
        }).status_code == 201
        client.post('/api/jobs/job-backend-python/rubric/criteria', json={'category': 'preferred', 'label': 'SQL'})
        current = client.post('/api/graph-reviews', json={'application_id': app_id}).json()
        assert current['state']['matching_specialist']['status'] == 'outdated'
        assert criterion['criterion_ref'] not in str(current['state']['matching_specialist'])


def test_legacy_matching_checkpoint_without_snapshot_is_not_exposed():
    legacy = SimpleNamespace(values={'application_id': 1, 'matching': {'score': 100}}, next=('human_review',))
    result = _view(legacy)['state']
    assert 'matching' not in result
    assert result['matching_specialist']['status'] == 'stale'


def test_matching_includes_only_current_hr_reviewed_fields_without_checkpoint_content(tmp_path):
    path = tmp_path / 'matching-reviewed-fields.sqlite3'
    source = 'Experience\n😀 Role: Data Engineer\nCompany: Synthetic Co\nOther text'
    with TestClient(create_app(path, seed_demo=True)) as client:
        login(client, 'hr')
        with connect(path) as db:
            candidate = db.execute("SELECT id FROM users WHERE username='candidate'").fetchone()[0]
            app_id = db.execute('''INSERT INTO applications(candidate_id,job_id,filename,resume_text)
                VALUES (?, 'job-backend-python', 'synthetic.docx', ?)''', (candidate, source)).lastrowid
        review_resume_mask(client, app_id)
        endpoint = f'/api/applications/{app_id}/resume/field-review'
        initial = client.get(endpoint).json()
        selected = initial['source']
        start = selected.index('Data Engineer')
        saved = client.put(endpoint, json={'source_sha256': initial['source_sha256'],
            'expected_source_context': initial['source_context'], 'expected_version': 0,
            'fields': [{'record_ref': 'r-1', 'section': 'experience', 'field': 'role',
                        'start': start, 'end': start + len('Data Engineer')}]})
        assert saved.status_code == 200, saved.text
        response = client.post('/api/graph-reviews', json={'application_id': app_id})
        assert response.status_code == 201, response.text
        review = response.json()
        report = review['state']['matching_specialist']
        assert report['status'] == 'not_assessed'
        assert report['reviewed_fields']['status'] == 'current'
        assert report['reviewed_fields']['fields'][0]['value'] == 'Data Engineer'
        assert 'source' not in report['reviewed_fields']
        with SqliteSaver.from_conn_string(str(path)) as saver:
            snapshot = build_review_graph(path, saver).get_state(_config(review['id']))
            assert 'Data Engineer' not in str(snapshot.values)
        # A different reviewer snapshot changes the evidence context. An older
        # graph review must not silently incorporate the new selection.
        newer = client.put(endpoint, json={'source_sha256': initial['source_sha256'],
            'expected_source_context': initial['source_context'], 'expected_version': 1,
            'fields': []})
        assert newer.status_code == 200, newer.text
        stale = client.get(f"/api/graph-reviews/{review['id']}").json()['state']
        assert stale['matching_specialist']['status'] == 'stale'
        assert 'Data Engineer' not in str(stale['matching_specialist'])
        new_review = client.post('/api/graph-reviews', json={'application_id': app_id}).json()
        assert new_review['state']['matching_specialist']['reviewed_fields']['fields'] == []
        login(client, 'candidate')
        assert client.get(f"/api/graph-reviews/{new_review['id']}").status_code == 403


def test_matching_does_not_expose_reviewed_fields_when_source_has_changed(tmp_path):
    path = tmp_path / 'matching-stale-fields.sqlite3'
    with TestClient(create_app(path, seed_demo=True)) as client:
        login(client, 'hr')
        with connect(path) as db:
            candidate = db.execute("SELECT id FROM users WHERE username='candidate'").fetchone()[0]
            app_id = db.execute('''INSERT INTO applications(candidate_id,job_id,filename,resume_text)
                VALUES (?, 'job-backend-python', 'synthetic.docx', 'Role: Synthetic Engineer')''', (candidate,)).lastrowid
        review_resume_mask(client, app_id)
        endpoint = f'/api/applications/{app_id}/resume/field-review'
        initial = client.get(endpoint).json()
        assert client.put(endpoint, json={'source_sha256': initial['source_sha256'],
            'expected_source_context': initial['source_context'], 'expected_version': 0,
            'fields': [{'record_ref': 'r-1', 'section': 'experience', 'field': 'role',
                        'start': 6, 'end': 24}]}).status_code == 200
        with connect(path) as db:
            db.execute('UPDATE applications SET resume_text=? WHERE id=?', ('Role: New Engineer', app_id))
        response = client.post('/api/graph-reviews', json={'application_id': app_id})
        assert response.status_code == 409
        assert 'Synthetic Engineer' not in response.text
