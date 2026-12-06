"""Verify a source-bound review against isolated PostgreSQL."""
from fastapi.testclient import TestClient
from test_postgres_experimental_api import db_for, login, mode, resume_bytes  # noqa: F401

from app.main import create_app


def review_mask(hr, app_id):
    url = f'/api/applications/{app_id}/resume/mask'
    source = hr.get(url).json()
    response = hr.put(url, json={'source_sha256': source['source_sha256'],
        'expected_source_revision': source['source_revision'], 'expected_revision': source['revision'], 'spans': []})
    assert response.status_code == 200, response.text


def test_shared_rubric_suggestions_contract_and_source_revalidation(mode, monkeypatch):  # noqa: F811
    with TestClient(create_app(seed_demo=True)) as candidate, TestClient(create_app(seed_demo=True)) as hr:
        login(candidate, 'candidate')
        login(hr, 'hr')
        job = candidate.get('/api/jobs').json()[0]['id']
        app_id = candidate.post('/api/applications', params={'job_id': job, 'filename': 'resume.docx'},
                                content=resume_bytes()).json()['id']
        review_mask(hr, app_id)
        url = f'/api/applications/{app_id}/rubric/suggestions'
        source = hr.get(f'/api/applications/{app_id}/rubric/source').json()['text']
        start = next(index for index, character in enumerate(source) if not character.isspace())

        def fake_suggest(text, criteria):
            excerpt = text[start:start + 1]
            return [{**item, 'candidates': [{'start': start, 'end': start + 1, 'excerpt': excerpt,
                'similarity': None, 'retrieval_method': 'exact_phrase', 'matched_start': start,
                'matched_end': start + 1}]} for item in criteria]

        monkeypatch.setattr('app.semantic_screening.suggest', fake_suggest)
        assert candidate.post(url).status_code == 403
        response = hr.post(url)
        assert response.status_code == 200, response.text
        body = response.json()
        assert body['offset_unit'] == 'unicode_code_points'
        assert body['requires_human_review'] is True
        assert body['criteria'] and body['criteria'][0]['candidates'][0]['excerpt'] == source[start:start + 1]

        def mutate_during_suggestion(text, criteria):
            with db_for(mode) as db:
                db.execute('UPDATE applications SET resume_text=resume_text || %s WHERE id=%s', (' changed', app_id))
            return fake_suggest(text, criteria)

        monkeypatch.setattr('app.semantic_screening.suggest', mutate_during_suggestion)
        assert hr.post(url).status_code == 409


def test_hr_review_and_stale_source(mode):  # noqa: F811
    with TestClient(create_app(seed_demo=True)) as candidate, TestClient(create_app(seed_demo=True)) as hr:
        login(candidate, 'candidate')
        login(hr, 'hr')
        job = candidate.get('/api/jobs').json()[0]['id']
        created = candidate.post('/api/applications', params={'job_id': job, 'filename': 'resume.docx'}, content=resume_bytes())
        assert created.status_code == 201
        app_id = created.json()['id']
        review_mask(hr, app_id)
        source_url = f'/api/applications/{app_id}/rubric-source'
        compatible_source_url = f'/api/applications/{app_id}/rubric/source'
        review_url = f'/api/applications/{app_id}/rubric-assessment'
        compatible_review_url = f'/api/applications/{app_id}/rubric/assessment'
        assert candidate.get(source_url).status_code == 403
        assert candidate.get(compatible_source_url).status_code == 403
        assert candidate.get(review_url).status_code == 403
        assert candidate.get(compatible_review_url).status_code == 403
        source = hr.get(source_url).json()
        compatible_source = hr.get(compatible_source_url).json()
        assert compatible_source['text'] == source['resume_text']
        assert compatible_source['source_digest'] == source['source_digest']
        text = source['resume_text']
        start = next(i for i, c in enumerate(text) if not c.isspace())
        names = ['mandatory_skills', 'preferred_skills', 'experience', 'projects', 'education']
        items = [{'category': key, 'score': None} for key in names]
        items[0] = {'category': names[0], 'score': 75, 'start': start, 'end': start + 1}
        invalid = [dict(item) for item in items]
        invalid[0]['end'] = len(text) + 1
        assert hr.post(review_url, json={'source_digest': source['source_digest'], 'items': invalid}).status_code == 422
        assert hr.post(review_url, json={'source_digest': source['source_digest'], 'items': [items[0]] * 5}).status_code == 422
        response = hr.post(review_url, json={'source_digest': source['source_digest'], 'items': items})
        assert response.status_code == 200, response.text
        assert response.json()['lower'] == 30
        assert response.json()['upper'] == 90
        assert hr.get(review_url).json()['items'] == response.json()['items']
        compatible_review = hr.get(compatible_review_url)
        assert compatible_review.status_code == 200, compatible_review.text
        assert compatible_review.json()['audit_event_id'] == response.json()['audit_event_id']
        assert compatible_review.json()['outdated'] is False
        assert compatible_review.json()['result']['coverage_percent'] == 40
        assert len(compatible_review.json()['result']['components']) == 5
        assert all(component['claims'] == [] for component in compatible_review.json()['result']['components'])
        assert candidate.post(review_url, json={'source_digest': source['source_digest'], 'items': items}).status_code == 403
        with db_for(mode) as db:
            event = db.execute("SELECT details FROM audit_events WHERE application_id=%s AND action='rubric_reviewed'", (app_id,)).fetchone()
            assert text not in event['details']
            db.execute("UPDATE applications SET resume_text=resume_text || ' changed' WHERE id=%s", (app_id,))
        assert hr.get(review_url).status_code == 409
        assert hr.get(compatible_review_url).status_code == 409
        assert hr.post(review_url, json={'source_digest': source['source_digest'], 'items': items}).status_code == 409
        assert candidate.get('/api/applications').json()[0]['status'] == 'submitted'


def test_shared_job_rubric_comparison_is_hr_only_and_uncertainty_aware(mode):  # noqa: F811
    with TestClient(create_app(seed_demo=True)) as candidate, TestClient(create_app(seed_demo=True)) as hr:
        login(candidate, 'candidate')
        job = candidate.get('/api/jobs').json()[0]['id']
        app_ids = [candidate.post('/api/applications', params={
            'job_id': job, 'filename': f'resume-{index}.docx',
        }, content=resume_bytes()).json()['id'] for index in range(3)]
        endpoint = f'/api/jobs/{job}/rubric/comparison'
        assert candidate.get(endpoint).status_code == 403
        assert candidate.get('/api/jobs/not-a-real-job/rubric/comparison').status_code == 403

        login(hr, 'hr')
        assert hr.get('/api/jobs/not-a-real-job/rubric/comparison').status_code == 404
        criteria = hr.get(f'/api/jobs/{job}/rubric/criteria').json()
        for app_id, judgment_status in zip(app_ids[:2], ('met', 'missing'), strict=True):
            review_mask(hr, app_id)
            source = hr.get(f'/api/applications/{app_id}/rubric/source').json()
            text = source['text']
            start = next(index for index, character in enumerate(text) if not character.isspace())
            evidence = hr.post(f'/api/applications/{app_id}/rubric/evidence', json={
                'start': start, 'end': start + 1, 'expected_source_context': source['source_context'],
            })
            assert evidence.status_code == 201, evidence.text
            judgments = [{
                'criterion_ref': criterion['criterion_ref'], 'status': judgment_status,
                'evidence_refs': [evidence.json()['evidence_ref']],
                'absence_review_attested': judgment_status == 'missing',
            } for criterion in criteria]
            saved = hr.post(f'/api/applications/{app_id}/rubric/assessment', json={
                'source_digest': source['source_digest'],
                'expected_source_context': source['source_context'], 'judgments': judgments,
            })
            assert saved.status_code == 201, saved.text

        response = hr.get(endpoint)
        assert response.status_code == 200, response.text
        result = response.json()
        assert [item['application_id'] for item in result['applications']] == app_ids
        reviewed = {item['application_id']: item for item in result['applications']}
        configured_weight = sum({'mandatory': 40, 'preferred': 15, 'experience': 20,
                                 'projects': 15, 'education': 10}[category]
                                for category in {criterion['category'] for criterion in criteria})
        assert reviewed[app_ids[0]]['status'] == 'current'
        assert reviewed[app_ids[0]]['bounds'] == {
            'minimum': float(configured_weight), 'maximum': 100.0,
            'coverage_percent': float(configured_weight),
        }
        assert reviewed[app_ids[0]]['questions'] == []
        assert reviewed[app_ids[1]]['bounds'] == {
            'minimum': 0.0, 'maximum': float(100 - configured_weight),
            'coverage_percent': float(configured_weight),
        }
        assert len(reviewed[app_ids[1]]['questions']) == len(criteria)
        assert reviewed[app_ids[2]]['status'] == 'not_assessed'
        assert result['comparisons'] == [{
            'left_application_id': app_ids[0], 'right_application_id': app_ids[1], 'relation': 'left_higher',
        }]
        assert all('resume_text' not in item and 'evidence' not in item for item in result['applications'])


def test_criterion_review_binds_evidence_and_supports_legacy_readers(mode):  # noqa: F811
    with TestClient(create_app(seed_demo=True)) as candidate, TestClient(create_app(seed_demo=True)) as hr:
        login(candidate, 'candidate')
        login(hr, 'hr')
        job = candidate.get('/api/jobs').json()[0]['id']
        app_id = candidate.post('/api/applications', params={'job_id': job, 'filename': 'resume.docx'},
                                content=resume_bytes()).json()['id']
        review_mask(hr, app_id)
        source_url = f'/api/applications/{app_id}/rubric-source'
        source = hr.get(source_url).json()
        criteria = source['criteria']
        assert criteria and candidate.get(f'/api/hr/jobs/{job}/rubric/criteria').status_code == 403
        assert hr.post(f'/api/hr/jobs/{job}/rubric/criteria', json={'category': 'education', 'label': 'Coursework'}).status_code == 409
        assert candidate.get(f'/api/jobs/{job}/rubric/criteria').status_code == 403
        assert hr.get(f'/api/jobs/{job}/rubric/criteria').json() == criteria
        assert hr.post(f'/api/jobs/{job}/rubric/criteria', json={
            'category': 'education', 'label': 'Coursework'
        }).status_code == 409

        text = source['resume_text']
        start = next(index for index, character in enumerate(text) if not character.isspace())
        evidence_url = f'/api/applications/{app_id}/rubric/evidence'
        evidence = hr.post(evidence_url, json={'source_digest': source['source_digest'], 'start': start, 'end': start + 1})
        assert evidence.status_code == 201, evidence.text
        ref = evidence.json()['evidence_ref']
        compatible = hr.post(evidence_url, json={
            'expected_source_sha256': source['source_sha256'],
            'expected_source_context': source['source_context'],
            'expected_criterion': {key: criteria[0][key] for key in ('criterion_ref', 'category', 'label')},
            'start': start, 'end': start + 1,
        })
        assert compatible.status_code == 201, compatible.text
        assert compatible.json()['evidence_ref'] == ref
        audit = hr.get('/api/audit/rubric', params={'application_id': app_id}).json()['events']
        assert [event['action'] for event in audit].count('evidence_created') == 1
        assert candidate.get(evidence_url).status_code == 403
        listed = hr.get(evidence_url)
        assert listed.status_code == 200, listed.text
        assert listed.json() == [{'evidence_ref': ref, 'application_id': app_id, 'start': start,
                                  'end': start + 1, 'excerpt': text[start:start + 1]}]
        assert hr.post(evidence_url, json={
            'expected_source_context': '0' * 64, 'start': start, 'end': start + 1,
        }).status_code == 409
        wrong_criterion = {key: criteria[0][key] for key in ('criterion_ref', 'category', 'label')}
        wrong_criterion['label'] = 'Changed criterion'
        assert hr.post(evidence_url, json={
            'expected_source_context': source['source_context'],
            'expected_criterion': wrong_criterion, 'start': start, 'end': start + 1,
        }).status_code == 409
        assert hr.post(evidence_url, json={
            'expected_source_context': source['source_context'], 'start': start, 'end': start + 501,
        }).status_code == 422
        judgments = [{'criterion_ref': item['criterion_ref'], 'status': 'unknown'} for item in criteria]
        judgments[0] = {'criterion_ref': criteria[0]['criterion_ref'], 'status': 'met', 'reviewed_by_hr': True,
                        'evidence_refs': [ref]}
        review_url = f'/api/applications/{app_id}/rubric-assessment'
        malformed = [dict(item) for item in judgments]
        malformed[0] = {'criterion_ref': criteria[0]['criterion_ref'], 'status': 'missing', 'reviewed_by_hr': True,
                        'evidence_refs': [ref], 'absence_review_attested': False}
        assert hr.post(review_url, json={'source_digest': source['source_digest'], 'judgments': malformed}).status_code == 422
        compatible_review_url = f'/api/applications/{app_id}/rubric/assessment'
        compatible_judgments = [{key: value for key, value in item.items() if key != 'reviewed_by_hr'}
                                for item in judgments]
        compatible_payload = {
            'source_digest': source['source_digest'], 'expected_source_context': source['source_context'],
            'judgments': compatible_judgments,
        }
        assert candidate.post(compatible_review_url, json=compatible_payload).status_code == 403
        stale_source = hr.post(compatible_review_url, json={
            'source_digest': '0' * 64, 'expected_source_context': source['source_context'],
            'judgments': compatible_judgments,
        })
        assert stale_source.status_code == 409
        response = hr.post(compatible_review_url, json=compatible_payload)
        assert response.status_code == 201, response.text
        assert response.json()['outdated'] is False
        assert response.json()['version'] == 2
        assert response.json()['lower'] <= response.json()['upper']
        assert hr.get(compatible_review_url).json()['assessment'] == response.json()['assessment']
        assert hr.get(compatible_review_url).json()['audit_event_id'] == response.json()['audit_event_id']
        history = hr.get(f'/api/applications/{app_id}/rubric-history').json()['items'][0]
        assert history['version'] == 2 and not history['is_stale']
        guide = hr.get(f'/api/applications/{app_id}/interview-guide')
        assert guide.status_code == 200, guide.text
        assert any(item['criterion'] == criteria[0]['label'] for item in guide.json()['questions'])
        publication = hr.post(f'/api/applications/{app_id}/candidate-feedback', json={
            'audit_event_id': response.json()['audit_event_id'], 'explanation': 'Synthetic review summary',
            'include_details': True,
        })
        assert publication.status_code == 200, publication.text
        audit = hr.get('/api/audit/rubric', params={'application_id': app_id}).json()['events']
        assert audit[0]['action'] == 'assessment_published'
        assert any(event['action'] == 'assessment_created' for event in audit)
        shared = candidate.get(f'/api/applications/{app_id}/candidate-assessment')
        assert shared.status_code == 200, shared.text
        assessment = shared.json()
        assert assessment['status'] == 'current'
        detail = next(item for item in assessment['categories']
                      if any(claim['criterion'] == criteria[0]['label'] for claim in item['criteria']))
        claim = next(item for item in detail['criteria'] if item['criterion'] == criteria[0]['label'])
        assert claim['status'] == 'met' and claim['evidence'] == [text[start:start + 1]]

        shared_publication = f'/api/applications/{app_id}/rubric/candidate-publication'
        preview_response = hr.get(shared_publication)
        assert preview_response.status_code == 200, preview_response.text
        preview = preview_response.json()
        assert preview['status'] == 'current' and preview['published'] is True
        assert preview['preview']['bounds']['minimum'] <= preview['preview']['bounds']['maximum']
        assert preview['preview']['components']
        assert any(item['criterion'] == criteria[0]['label'] for item in preview['preview']['criteria'])
        assert 'resume_text' not in preview['preview'] and 'reviewer_id' not in preview['preview']
        assert candidate.get(shared_publication).status_code == 403
        assert hr.put(shared_publication, json={
            'assessment_id': preview['assessment_id'], 'snapshot_digest': '0' * 64,
        }).status_code == 409
        publication_payload = {key: preview[key] for key in ('assessment_id', 'snapshot_digest')}
        assert hr.put(shared_publication, json=publication_payload).status_code == 200
        refreshed = hr.get(shared_publication).json()
        assert refreshed['published'] is True and refreshed['has_publication'] is True
        candidate_visible = candidate.get(f'/api/applications/{app_id}/candidate-assessment').json()
        assert candidate_visible['status'] == 'current'
        assert candidate_visible['components'] == preview['preview']['components']
        assert candidate_visible['criteria'] == preview['preview']['criteria']
        assert candidate_visible['bounds'] == preview['preview']['bounds']
        assert 'resume_text' not in candidate_visible and 'reviewer_id' not in candidate_visible
        assert hr.delete(shared_publication).status_code == 200
        assert candidate.get(f'/api/applications/{app_id}/candidate-assessment').json() == {'status': 'unavailable'}
        review_mask(hr, app_id)
        assert hr.get(evidence_url).json() == []


def test_reviewed_evidence_bundle_is_snapshot_bound_idempotent_and_atomic(mode):  # noqa: F811
    with TestClient(create_app(seed_demo=True)) as candidate, TestClient(
            create_app(seed_demo=True), raise_server_exceptions=False) as hr:
        login(candidate, 'candidate')
        login(hr, 'hr')
        job = candidate.get('/api/jobs').json()[0]['id']
        app_id = candidate.post('/api/applications', params={'job_id': job, 'filename': 'resume.docx'},
                                content=resume_bytes()).json()['id']
        review_mask(hr, app_id)
        source = hr.get(f'/api/applications/{app_id}/rubric-source').json()
        context_url = f'/api/applications/{app_id}/rubric/evidence-bundle/context'
        bundle_url = f'/api/applications/{app_id}/rubric/evidence-bundle'
        evidence_url = f'/api/applications/{app_id}/rubric/evidence'
        context = hr.get(context_url)
        assert context.status_code == 200, context.text
        assert context.json()['snapshot'] == source['source_digest']
        assert context.json()['offset_unit'] == 'unicode_code_points'
        assert candidate.get(context_url).status_code == 403

        text = source['resume_text']
        criterion_ref = source['criteria'][0]['criterion_ref']
        selected = []
        for excerpt in ('Python', 'services'):
            start = text.index(excerpt)
            selected.append({'criterion_ref': criterion_ref, 'start': start, 'end': start + len(excerpt),
                             'excerpt': excerpt, 'reviewed': True})
        payload = {'snapshot': context.json()['snapshot'], 'items': selected}

        changed_source = hr.post(bundle_url, json={**payload, 'snapshot': '0' * 64})
        assert changed_source.status_code == 409
        invalid_criterion = [dict(selected[0]), {**selected[1], 'criterion_ref': 'c-999999'}]
        assert hr.post(bundle_url, json={'snapshot': payload['snapshot'], 'items': invalid_criterion}).status_code == 409
        assert hr.post(bundle_url, json={'snapshot': payload['snapshot'],
            'items': [selected[0], {**selected[1], 'reviewed': False}]}).status_code == 422
        assert hr.get(evidence_url).json() == []

        with db_for(mode) as db:
            db.execute("ALTER TABLE rubric_audit_events ADD CONSTRAINT reject_evidence_bundle CHECK (action <> 'evidence_created')")
        failed = hr.post(bundle_url, json=payload)
        assert failed.status_code == 500
        with db_for(mode) as db:
            assert db.execute('SELECT count(*) AS n FROM hr_rubric_evidence WHERE application_id=%s',
                              (app_id,)).fetchone()['n'] == 0
            assert db.execute("SELECT count(*) AS n FROM rubric_audit_events WHERE application_id=%s AND action='evidence_created'",
                              (app_id,)).fetchone()['n'] == 0
            db.execute('ALTER TABLE rubric_audit_events DROP CONSTRAINT reject_evidence_bundle')

        saved = hr.post(bundle_url, json=payload)
        assert saved.status_code == 200, saved.text
        items = saved.json()['items']
        assert [item['evidence']['excerpt'] for item in items] == ['Python', 'services']
        assert all(item['created'] for item in items)
        repeated = hr.post(bundle_url, json=payload)
        assert repeated.status_code == 200, repeated.text
        assert all(not item['created'] for item in repeated.json()['items'])
        assert [item['evidence']['evidence_ref'] for item in repeated.json()['items']] == [
            item['evidence']['evidence_ref'] for item in items]
        assert candidate.post(bundle_url, json=payload).status_code == 403
        audit = hr.get('/api/audit/rubric', params={'application_id': app_id}).json()['events']
        assert [event['action'] for event in audit].count('evidence_created') == 2


def test_audit_failure_rolls_back_and_job_change_invalidates(mode):  # noqa: F811
    with TestClient(create_app(seed_demo=True), raise_server_exceptions=False) as candidate, TestClient(create_app(seed_demo=True), raise_server_exceptions=False) as hr:
        login(candidate, 'candidate')
        login(hr, 'hr')
        job = candidate.get('/api/jobs').json()[0]['id']
        app_id = candidate.post('/api/applications', params={'job_id': job, 'filename': 'resume.docx'}, content=resume_bytes()).json()['id']
        review_mask(hr, app_id)
        source_url = f'/api/applications/{app_id}/rubric-source'
        review_url = f'/api/applications/{app_id}/rubric-assessment'
        source = hr.get(source_url).json()
        items = [{'category': key, 'score': None} for key in ['mandatory_skills', 'preferred_skills', 'experience', 'projects', 'education']]
        body = {'source_digest': source['source_digest'], 'items': items}
        with db_for(mode) as db:
            db.execute("ALTER TABLE audit_events ADD CONSTRAINT reject_rubric CHECK (action <> 'rubric_reviewed')")
        assert hr.post(review_url, json=body).status_code == 500
        assert hr.get(review_url).status_code == 404
        assert hr.get(f'/api/applications/{app_id}/rubric-history').json()['items'] == []
        with db_for(mode) as db:
            db.execute('ALTER TABLE audit_events DROP CONSTRAINT reject_rubric')
        assert hr.post(review_url, json=body).status_code == 200
        with db_for(mode) as db:
            db.execute("UPDATE jobs SET title=title || ' changed' WHERE id=%s", (job,))
        assert hr.get(review_url).status_code == 409
        assert hr.post(review_url, json=body).status_code == 409


def test_review_expiring_during_lock_wait_rolls_back(mode, monkeypatch):  # noqa: F811
    import time
    from concurrent.futures import ThreadPoolExecutor
    from types import SimpleNamespace

    from test_postgres_scheduling import wait_for_lock

    import app.postgres_experimental as pg_app

    with TestClient(create_app(seed_demo=True)) as candidate, TestClient(create_app(seed_demo=True)) as hr:
        login(candidate, 'candidate')
        login(hr, 'hr')
        job = candidate.get('/api/jobs').json()[0]['id']
        app_id = candidate.post('/api/applications', params={'job_id': job, 'filename': 'resume.docx'}, content=resume_bytes()).json()['id']
        review_mask(hr, app_id)
        source = hr.get(f'/api/applications/{app_id}/rubric-source').json()
        items = [{'category': key, 'score': None} for key in ['mandatory_skills', 'preferred_skills', 'experience', 'projects', 'education']]
        body = {'source_digest': source['source_digest'], 'items': items}
        with db_for(mode) as blocker, ThreadPoolExecutor(max_workers=1) as pool:
            blocker.execute('UPDATE applications SET status=status WHERE id=%s', (app_id,))
            future = pool.submit(hr.post, f'/api/applications/{app_id}/rubric-assessment', json=body)
            wait_for_lock(mode, 'transactionid')
            monkeypatch.setattr(pg_app, 'time', SimpleNamespace(time=lambda: time.time() + 365 * 24 * 3600))
            blocker.commit()
            assert future.result(timeout=20).status_code == 401
        with db_for(mode) as db:
            assert db.execute('SELECT count(*) AS n FROM hr_rubric_assessments').fetchone()['n'] == 0
            assert db.execute('SELECT count(*) AS n FROM hr_rubric_history').fetchone()['n'] == 0
            assert db.execute("SELECT count(*) AS n FROM audit_events WHERE action='rubric_reviewed'").fetchone()['n'] == 0


def test_history_retains_reviews_and_checks_integrity(mode):  # noqa: F811
    with TestClient(create_app(seed_demo=True)) as candidate, TestClient(create_app(seed_demo=True)) as hr:
        login(candidate, 'candidate')
        login(hr, 'hr')
        job = candidate.get('/api/jobs').json()[0]['id']
        app_id = candidate.post('/api/applications', params={'job_id': job, 'filename': 'resume.docx'}, content=resume_bytes()).json()['id']
        review_mask(hr, app_id)
        source = hr.get(f'/api/applications/{app_id}/rubric-source').json()
        review_url = f'/api/applications/{app_id}/rubric-assessment'
        history_url = f'/api/applications/{app_id}/rubric-history'
        names = ['mandatory_skills', 'preferred_skills', 'experience', 'projects', 'education']
        items = [{'category': name, 'score': None} for name in names]
        body = {'source_digest': source['source_digest'], 'items': items}
        assert hr.post(review_url, json=body).status_code == 200
        text = source['resume_text']
        start = next(i for i, char in enumerate(text) if not char.isspace())
        items[0] = {'category': names[0], 'score': 50, 'start': start, 'end': start + 1}
        assert hr.post(review_url, json=body).status_code == 200
        assert candidate.get(history_url).status_code == 403
        first = hr.get(history_url, params={'limit': 1}).json()
        assert first['items'][0]['lower'] == 20 and not first['items'][0]['is_stale']
        second = hr.get(history_url, params={'limit': 1, 'before': first['next_before']}).json()
        assert second['items'][0]['lower'] == 0 and second['next_before'] is None
        with db_for(mode) as db:
            db.execute("UPDATE jobs SET title=title || ' changed' WHERE id=%s", (job,))
        assert all(item['is_stale'] for item in hr.get(history_url).json()['items'])
        with db_for(mode) as db:
            db.execute("UPDATE hr_rubric_history SET review_json='{}' WHERE audit_event_id=%s", (first['items'][0]['audit_event_id'],))
        assert hr.get(history_url).status_code == 409
