"""Verify the PostgreSQL evaluation route's response and HR rechecks."""

from contextlib import contextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient

from app.auth import User
from app.postgres_evaluation import install_routes


def test_capstone_evaluation_requires_hr_and_rechecks_after_work(monkeypatch):
    import evaluate_capstone

    report = {
        'summary': {'ranking_correct': 8, 'ranking_total': 10,
                    'retrieval_recall_at_3': 27, 'retrieval_total': 30,
                    'negative_passed': 4, 'negative_total': 4},
        'settings': {'answer_correctness': 'not evaluated'},
        'disclaimer': 'Synthetic labels are not human reviewed.',
        'retrieval': [{'id': 'case-qa-01', 'source_recall_at_3': False}],
        'negative_checks': [{'id': 'case-neg-01', 'passed': True}],
        'ranking': [{'id': 'case-rank-01', 'passed': False}],
    }
    monkeypatch.setattr(evaluate_capstone, 'evaluate', lambda: report)
    authorization_checks = []

    @contextmanager
    def connect():
        yield object()

    def authenticate(request: Request) -> User:
        role = request.headers.get('x-test-role')
        if role not in {'candidate', 'employee', 'hr'}:
            raise HTTPException(status_code=401, detail='Authentication required')
        return User(id=1, username='synthetic', display_name='Synthetic User', role=role)

    def authorize_locked(_db, _request, user, expected_role):
        authorization_checks.append((user.role, expected_role))
        if user.role != expected_role:
            raise HTTPException(status_code=403, detail='Forbidden')

    app = FastAPI()
    install_routes(app, connect, authenticate, authorize_locked)
    with TestClient(app) as client:
        path = '/api/evaluation/capstone'
        assert client.get(path).status_code == 401
        assert client.get(path, headers={'x-test-role': 'candidate'}).status_code == 403
        assert client.get(path, headers={'x-test-role': 'employee'}).status_code == 403
        assert authorization_checks == [('candidate', 'hr'), ('employee', 'hr')]

        result = client.get(path, headers={'x-test-role': 'hr'})
        assert result.status_code == 200, result.text
        assert authorization_checks[-2:] == [('hr', 'hr'), ('hr', 'hr')]
        body = result.json()
        assert body['summary'] == report['summary']
        assert body['settings'] == report['settings']
        assert body['missed_retrieval_cases'] == ['case-qa-01']
        assert body['failed_negative_cases'] == []
        assert body['failed_ranking_cases'] == ['case-rank-01']
        assert body['disclaimer'] == report['disclaimer']
        assert 'scores' not in body and 'answers' not in body
