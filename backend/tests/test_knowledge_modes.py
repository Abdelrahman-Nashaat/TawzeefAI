from fastapi.testclient import TestClient

from app.main import create_app


def login(client, role='hr'):
    response = client.post('/api/auth/login', json={
        'username': role, 'password': f'{role}-demo-only',
    })
    assert response.status_code == 200


def test_explicit_provider_generation_does_not_change_default_extractive_search(tmp_path, monkeypatch):
    from app import knowledge

    monkeypatch.setenv('TAWZEEF_ENABLE_GROQ', '1')
    monkeypatch.setenv('GROQ_API_KEY', 'synthetic-test-key')
    path = tmp_path / 'explicit-generation.sqlite3'
    with TestClient(create_app(path, seed_demo=True)) as client:
        login(client)
        created = client.post('/api/knowledge/documents/text', json={
            'title': 'Synthetic comet policy', 'audience': 'public', 'collection': 'handbook',
            'text': 'Comet leave requests use the blue form.',
        })
        assert created.status_code == 201

        calls = []

        def generate(question, sources):
            calls.append((question, sources))
            return f"Use the blue form [{sources[0]['id']}]"

        monkeypatch.setattr(knowledge, 'generate_with_groq', generate)
        ordinary = client.post('/api/knowledge/answer', json={
            'question': 'Comet leave blue form', 'generate_answer': False,
        })
        assert ordinary.status_code == 200
        assert ordinary.json()['mode'] == 'extractive'
        assert calls == []

        generated = client.post('/api/knowledge/answer', json={
            'question': 'Comet leave blue form', 'generate_answer': True,
        })
        assert generated.status_code == 200
        assert generated.json()['mode'] == 'groq'
        assert len(calls) == 1 and calls[0][0] == 'Comet leave blue form'


def test_provider_generation_requires_local_configuration(tmp_path, monkeypatch):
    monkeypatch.delenv('TAWZEEF_ENABLE_GROQ', raising=False)
    monkeypatch.delenv('GROQ_API_KEY', raising=False)
    with TestClient(create_app(tmp_path / 'generation-disabled.sqlite3', seed_demo=True)) as client:
        login(client)
        response = client.post('/api/knowledge/answer', json={
            'question': 'annual leave', 'generate_answer': True,
        })
        assert response.status_code == 503


def test_explicit_hybrid_answer_passes_metadata_filters_to_retriever(tmp_path, monkeypatch):
    from app import hybrid_api

    monkeypatch.delenv('TAWZEEF_USE_HYBRID_ANSWERS', raising=False)
    monkeypatch.setenv('TAWZEEF_ENABLE_HYBRID', '1')
    monkeypatch.setenv('TAWZEEF_EMBEDDING_MODEL_DIR', 'synthetic-model-path')
    path = tmp_path / 'explicit-hybrid.sqlite3'
    with TestClient(create_app(path, seed_demo=True)) as client:
        login(client)
        created = client.post('/api/knowledge/documents/text', json={
            'title': 'Synthetic comet handbook', 'audience': 'public', 'collection': 'handbook',
            'text': 'Comet leave requests use the blue form.',
        })
        assert created.status_code == 201
        source_id = f"db-doc-{created.json()['id']}-p1"
        captured = {}

        def retrieve(db_path, role, question, **filters):
            captured.update(path=db_path, role=role, question=question, filters=filters)
            return {'sources': [{
                'id': source_id, 'title': 'Synthetic comet handbook',
                'text': 'Comet leave requests use the blue form.', 'page': None, 'section': None,
            }]}

        monkeypatch.setattr(hybrid_api, 'retrieve_hybrid', retrieve)
        response = client.post('/api/knowledge/answer', json={
            'question': 'Comet blue form', 'collection': 'handbook', 'experimental_hybrid': True,
        })
        assert response.status_code == 200
        assert response.json()['sources'][0]['id'] == source_id
        assert captured['filters'] == {'collection': 'handbook', 'job_id': None, 'section': None}


def test_hybrid_mode_requires_local_configuration_when_explicit(tmp_path, monkeypatch):
    monkeypatch.delenv('TAWZEEF_ENABLE_HYBRID', raising=False)
    monkeypatch.delenv('TAWZEEF_EMBEDDING_MODEL_DIR', raising=False)
    with TestClient(create_app(tmp_path / 'hybrid-disabled.sqlite3', seed_demo=True)) as client:
        login(client)
        response = client.post('/api/knowledge/answer', json={
            'question': 'annual leave', 'experimental_hybrid': True,
        })
        assert response.status_code == 503
