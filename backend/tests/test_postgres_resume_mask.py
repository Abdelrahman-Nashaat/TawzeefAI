"""PostgreSQL résumé masking protects screening and review snapshots."""

import io
import json

from docx import Document
from fastapi.testclient import TestClient
from test_postgres_experimental_api import db_for, login, mode  # noqa: F401

from app.main import create_app


def _resume():
    document = Document()
    document.add_paragraph('Python Smith')
    document.add_paragraph('Built SQL services for synthetic projects.')
    content = io.BytesIO()
    document.save(content)
    return content.getvalue()


def test_reviewed_mask_drives_postgres_screening_and_invalidates_prior_review(mode):  # noqa: F811
    with TestClient(create_app(seed_demo=True)) as candidate, TestClient(create_app(seed_demo=True)) as hr:
        login(candidate, 'candidate')
        login(hr, 'hr')
        job_id = candidate.get('/api/jobs').json()[0]['id']
        with db_for(mode) as db:
            db.execute('UPDATE jobs SET required_skills=%s,preferred_skills=%s WHERE id=%s',
                       (json.dumps(['Python']), json.dumps([]), job_id))
        created = candidate.post('/api/applications', params={'job_id': job_id, 'filename': 'resume.docx'},
                                 content=_resume())
        assert created.status_code == 201, created.text
        application_id = created.json()['id']
        base = f'/api/applications/{application_id}'
        mask_url = base + '/resume/mask'
        assert candidate.get(mask_url).status_code == 403
        source = hr.get(mask_url).json()
        assert source['status'] == 'unreviewed'
        assert source['offset_unit'] == 'unicode_code_points'
        assert source['source'].startswith('Python Smith')

        before = hr.post(base + '/screen')
        assert before.status_code == 409, before.text

        initial_review = hr.put(mask_url, json={
            'source_sha256': source['source_sha256'],
            'expected_source_revision': source['source_revision'],
            'expected_revision': source['revision'],
            'spans': [],
        })
        assert initial_review.status_code == 200, initial_review.text
        assert initial_review.json()['status'] == 'reviewed'

        before = hr.post(base + '/screen')
        assert before.status_code == 200, before.text
        assert before.json()['required'][0]['mentioned'] is True

        rubric_source = hr.get(base + '/rubric-source').json()
        items = [{'category': category, 'score': None} for category in
                 ('mandatory_skills', 'preferred_skills', 'experience', 'projects', 'education')]
        review = hr.post(base + '/rubric-assessment', json={
            'source_digest': rubric_source['source_digest'], 'items': items,
        })
        assert review.status_code == 200, review.text

        stale = {'source_sha256': source['source_sha256'],
                 'expected_source_revision': source['source_revision'],
                 'expected_revision': source['revision'] + 2,
                 'spans': [{'start': 0, 'end': 12}]}
        assert hr.put(mask_url, json=stale).status_code == 409
        invalid = {'source_sha256': source['source_sha256'],
                   'expected_source_revision': source['source_revision'],
                   'expected_revision': source['revision'] + 1,
                   'spans': [{'start': 0, 'end': 12}, {'start': 5, 'end': 14}]}
        assert hr.put(mask_url, json=invalid).status_code == 422
        assert candidate.put(mask_url, json=invalid).status_code == 403

        saved = hr.put(mask_url, json={
            'source_sha256': source['source_sha256'],
            'expected_source_revision': source['source_revision'],
            'expected_revision': source['revision'] + 1,
            'spans': [{'start': 0, 'end': 12}],
        })
        assert saved.status_code == 200, saved.text
        assert saved.json()['status'] == 'reviewed'
        assert saved.json()['mask_revision'] == 2
        assert hr.get(base + '/rubric-assessment').status_code == 409
        assert hr.get(base + '/rubric-history').json()['items'][0]['is_stale'] is True
        archived_response = hr.get(mask_url + '/prior-scores')
        assert archived_response.status_code == 200
        assert archived_response.json()['entries'][0]['result']['required'][0]['mentioned'] is True
        assert candidate.get(mask_url + '/prior-scores').status_code == 403

        from app.postgres_graph_review import _specialist_nodes
        with db_for(mode) as db:
            nodes = dict(_specialist_nodes(db, application_id, '', keyword_preview=True))
            graph_preview = nodes['matching']({})['matching']['keyword_preview']
        assert graph_preview['required'][0]['mentioned'] is False

        after = hr.post(base + '/screen')
        assert after.status_code == 200, after.text
        assert after.json()['required'][0]['mentioned'] is False
        assert 'Python Smith' not in json.dumps(after.json())
        with db_for(mode) as db:
            assert db.execute('SELECT score_json FROM applications WHERE id=%s', (application_id,)).fetchone()['score_json'] is not None
            archived = db.execute('SELECT score_json FROM resume_mask_prior_scores WHERE application_id=%s AND mask_revision=2',
                                  (application_id,)).fetchone()
            assert archived is not None
            assert json.loads(archived['score_json'])['required'][0]['mentioned'] is True
            audit = db.execute("SELECT details FROM audit_events WHERE application_id=%s AND action='resume_mask_reviewed'",
                               (application_id,)).fetchone()
            assert 'Python Smith' not in audit['details']
            assert db.execute("SELECT count(*) AS n FROM screening_history h JOIN audit_events e ON e.id=h.audit_event_id WHERE e.application_id=%s",
                              (application_id,)).fetchone()['n'] == 2

        with db_for(mode) as db:
            db.execute("UPDATE applications SET resume_text=resume_text || ' revised' WHERE id=%s", (application_id,))
        assert hr.get(mask_url).json()['status'] == 'stale'
        assert hr.get(base + '/rubric-source').status_code == 409


def test_postgres_resume_fields_and_structured_sections_follow_current_mask(mode):  # noqa: F811
    document = Document()
    for line in ('Name: Synthetic Person', 'Skills: Python, SQL', 'Experience',
                 'Role: Analyst', 'Company: Example Corp', 'Dates: 2022-2024'):
        document.add_paragraph(line)
    content = io.BytesIO()
    document.save(content)
    with TestClient(create_app(seed_demo=True)) as candidate, TestClient(create_app(seed_demo=True)) as hr:
        login(candidate, 'candidate')
        login(hr, 'hr')
        job_id = candidate.get('/api/jobs').json()[0]['id']
        created = candidate.post('/api/applications', params={'job_id': job_id, 'filename': 'resume.docx'},
                                 content=content.getvalue())
        assert created.status_code == 201, created.text
        application_id = created.json()['id']
        base = f'/api/applications/{application_id}/resume'
        assert candidate.get(base + '/fields').status_code == 403
        assert candidate.get(base + '/structured').status_code == 403

        fields = hr.get(base + '/fields')
        structured = hr.get(base + '/structured')
        assert fields.status_code == structured.status_code == 200
        assert fields.json()['status'] == 'current'
        result = structured.json()
        assert result['mask_review_status'] == 'unreviewed'
        assert (result['source_revision'], result['mask_revision']) == (0, 0)
        assert [item['text'] for item in result['skill_candidates']['items']] == ['Python', 'SQL']
        role = fields.json()['sections']['experience']['records'][0]['fields']['role']
        assert role['value'] == 'Analyst'

        mask_url = base + '/mask'
        source = hr.get(mask_url).json()
        start = source['source'].index('Python')
        saved = hr.put(mask_url, json={
            'source_sha256': source['source_sha256'],
            'expected_source_revision': source['source_revision'],
            'expected_revision': source['revision'],
            'spans': [{'start': start, 'end': start + len('Python')}],
        })
        assert saved.status_code == 200, saved.text
        updated = hr.get(base + '/structured')
        assert updated.status_code == 200, updated.text
        assert [item['text'] for item in updated.json()['skill_candidates']['items']] == ['SQL']
        assert updated.json()['mask_review_status'] == 'reviewed'
        assert updated.json()['mask_revision'] == 1
        assert 'Python' not in updated.text

        with db_for(mode) as db:
            db.execute('UPDATE applications SET resume_text=resume_text || %s WHERE id=%s',
                       (' revised', application_id))
        assert hr.get(base + '/structured').status_code == 409
