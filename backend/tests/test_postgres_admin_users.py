"""Account administration remains separate from recruitment permissions."""

import os
import uuid

import pytest
from fastapi.testclient import TestClient

psycopg = pytest.importorskip('psycopg')
from psycopg import sql
from psycopg.rows import dict_row

from app.main import create_app
from app.postgres_admin_users import bootstrap_admin


@pytest.fixture
def mode(monkeypatch):
    dsn = os.environ.get('TAWZEEF_TEST_POSTGRES_DSN')
    if not dsn:
        pytest.skip('Set TAWZEEF_TEST_POSTGRES_DSN to a disposable PostgreSQL database')
    schema = 'tawzeef_exp_' + uuid.uuid4().hex
    monkeypatch.setenv('TAWZEEF_DATABASE_ENGINE', 'postgres-experimental')
    monkeypatch.setenv('TAWZEEF_POSTGRES_DSN', dsn)
    monkeypatch.setenv('TAWZEEF_POSTGRES_SCHEMA', schema)
    yield dsn, schema
    with psycopg.connect(dsn, autocommit=True) as db:
        db.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(schema)))


def login(client, username, password):
    result = client.post('/api/auth/login', json={'username': username, 'password': password})
    assert result.status_code == 200, result.text


def grant_admin(mode, username):
    dsn, schema = mode
    with psycopg.connect(dsn, row_factory=dict_row) as db:
        db.execute(sql.SQL('SET LOCAL search_path TO {}, pg_catalog').format(sql.Identifier(schema)))
        user_id = db.execute('SELECT id FROM users WHERE username=%s', (username,)).fetchone()['id']
        db.execute('INSERT INTO user_admins(user_id) VALUES (%s)', (user_id,))
        return user_id


def test_bootstrap_admin_and_account_management(mode):
    dsn, schema = mode
    with TestClient(create_app(seed_demo=True)):
        created_id = bootstrap_admin(dsn, schema, 'localadmin', 'Local Administrator', 'secure-local-admin-password')
        assert created_id > 0
        with TestClient(create_app(seed_demo=True)) as admin, TestClient(create_app(seed_demo=True)) as hr:
            login(admin, 'localadmin', 'secure-local-admin-password')
            login(hr, 'hr', 'hr-demo-only')
            assert admin.get('/api/admin/access').json() == {'is_admin': True}
            assert hr.get('/api/admin/access').json() == {'is_admin': False}
            assert hr.get('/api/admin/users').status_code == 403
            assert admin.get('/api/applications').status_code == 403
            created = admin.post('/api/admin/users', json={
                'username': 'newhr', 'display_name': 'New HR', 'password': 'newhr-temporary-password',
                'role': 'hr', 'is_admin': False})
            assert created.status_code == 201, created.text
            account = created.json()
            assert account['role'] == 'hr' and account['active'] and not account['is_admin']
            with TestClient(create_app(seed_demo=True)) as target:
                login(target, 'newhr', 'newhr-temporary-password')
                updated = admin.patch(f"/api/admin/users/{account['id']}", json={'active': False})
                assert updated.status_code == 200 and not updated.json()['active']
                assert target.get('/api/jobs').status_code == 401
            assert admin.post(f"/api/admin/users/{created.json()['id']}/password",
                              json={'password': 'another-temporary-password'}).status_code == 200
            assert admin.patch(f'/api/admin/users/{created_id}', json={'is_admin': False}).status_code == 409
            events = admin.get('/api/admin/audit')
            assert events.status_code == 200
            assert any(row['action'] == 'created' for row in events.json())
            assert any(row['action'] == 'updated' for row in events.json())
            assert any(row['action'] == 'password_reset' for row in events.json())


def test_admin_creation_validation_and_session_revocation(mode):
    with TestClient(create_app(seed_demo=True)) as admin, TestClient(create_app(seed_demo=True)) as peer:
        first_id = grant_admin(mode, 'employee')
        second_id = grant_admin(mode, 'hr')
        login(admin, 'employee', 'employee-demo-only')
        login(peer, 'hr', 'hr-demo-only')
        assert admin.post('/api/admin/users', json={
            'username': 'bad name', 'display_name': 'Bad', 'password': 'long-enough-password',
            'role': 'candidate'}).status_code == 422
        assert admin.patch(f'/api/admin/users/{first_id}', json={'active': False}).status_code == 200
        assert admin.get('/api/admin/users').status_code == 401
        assert peer.get('/api/admin/users').status_code == 200
        assert peer.patch(f'/api/admin/users/{second_id}', json={'is_admin': False}).status_code == 409


def test_account_admin_can_manage_jobs_and_shared_knowledge_without_recruitment_access(mode):
    with TestClient(create_app(seed_demo=True)) as admin, TestClient(create_app(seed_demo=True)) as candidate, TestClient(create_app(seed_demo=True)) as hr:
        grant_admin(mode, 'employee')
        login(admin, 'employee', 'employee-demo-only')
        login(candidate, 'candidate', 'candidate-demo-only')
        login(hr, 'hr', 'hr-demo-only')
        job = {'id': 'admin-managed-job', 'title': 'Analyst', 'location': 'Remote',
               'required_skills': ['Python'], 'preferred_skills': [], 'responsibilities': ['Review data']}
        created_job = admin.post('/api/hr/jobs', json=job)
        assert created_job.status_code == 201, created_job.text
        assert candidate.post('/api/hr/jobs', json={**job, 'id': 'candidate-job'}).status_code == 403
        assert admin.get('/api/applications').status_code == 403

        handbook = admin.post('/api/knowledge/documents/text', json={
            'title': 'Staff handbook', 'text': 'Synthetic handbook text.', 'audience': 'staff', 'collection': 'handbook'})
        assert handbook.status_code == 201, handbook.text
        private = hr.post('/api/knowledge/documents/text', json={
            'title': 'HR patterns', 'text': 'Synthetic HR-only patterns.', 'audience': 'hr',
            'collection': 'past_hire_patterns'})
        assert private.status_code == 201, private.text
        listed = admin.get('/api/knowledge/documents')
        assert listed.status_code == 200, listed.text
        visible_ids = {item['id'] for item in listed.json()['items']}
        assert handbook.json()['id'] in visible_ids
        assert private.json()['id'] not in visible_ids
        assert admin.post(f"/api/knowledge/documents/{private.json()['id']}/deactivate").status_code == 404
        assert admin.post('/api/knowledge/documents/text', json={
            'title': 'Unauthorized collection', 'text': 'Must not be stored.', 'audience': 'hr',
            'collection': 'past_hire_patterns'}).status_code == 403
