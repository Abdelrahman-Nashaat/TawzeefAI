"""The recorded diagnostic is visible only to HR and is not a live metric."""
from fastapi.testclient import TestClient
from test_postgres_experimental_api import login, mode  # noqa: F401

from app.main import create_app


def test_recorded_evaluation_is_hr_only_and_uses_bundled_data(mode):  # noqa: F811
    app = create_app(seed_demo=True)
    with TestClient(app) as hr, TestClient(app) as candidate, TestClient(app) as employee:
        login(hr, 'hr')
        login(candidate, 'candidate')
        login(employee, 'employee')
        path = '/api/hr/evaluations/retrieval-recorded'
        assert candidate.get(path).status_code == 403
        assert employee.get(path).status_code == 403
        result = hr.get(path)
        assert result.status_code == 200, result.text
        report = result.json()
        assert 'earlier revision' in report['notice']
        assert 'not a held-out benchmark' in report['notice']
        assert report['summary']['lexical']['expected_in_excerpts'] == 9
        assert report['summary']['hybrid']['unsupported_with_suggestions'] == 1
        assert 'cases' not in report and 'runtime_sha256' not in report


def test_missing_report_fails_closed(mode, monkeypatch, tmp_path):  # noqa: F811
    import app.postgres_evaluation as evaluation

    monkeypatch.setattr(evaluation, 'REPORT', tmp_path / 'absent.json')
    with TestClient(create_app(seed_demo=True)) as hr:
        login(hr, 'hr')
        result = hr.get('/api/hr/evaluations/retrieval-recorded')
        assert result.status_code == 503
        assert str(tmp_path) not in result.text


def test_capstone_evaluation_is_hr_only_and_returns_aggregate_report(mode, monkeypatch):  # noqa: F811
    import evaluate_capstone

    synthetic_report = {
        'summary': {
            'ranking_correct': 8, 'ranking_total': 10,
            'retrieval_recall_at_3': 27, 'retrieval_total': 30,
            'negative_passed': 4, 'negative_total': 4,
        },
        'settings': {'answer_correctness': 'not evaluated'},
        'disclaimer': 'Synthetic draft labels are not human reviewed.',
        'retrieval': [{'id': 'case-1', 'source_recall_at_3': False}],
        'negative_checks': [{'id': 'case-2', 'passed': True}],
        'ranking': [{'id': 'case-3', 'passed': False}],
    }
    monkeypatch.setattr(evaluate_capstone, 'evaluate', lambda: synthetic_report)
    app = create_app(seed_demo=True)
    with TestClient(app) as anonymous, TestClient(app) as candidate, TestClient(app) as employee, TestClient(app) as hr:
        path = '/api/evaluation/capstone'
        assert anonymous.get(path).status_code == 401
        login(candidate, 'candidate')
        login(employee, 'employee')
        login(hr, 'hr')
        assert candidate.get(path).status_code == 403
        assert employee.get(path).status_code == 403

        response = hr.get(path)
        assert response.status_code == 200, response.text
        result = response.json()
        assert result['summary'] == synthetic_report['summary']
        assert result['missed_retrieval_cases'] == ['case-1']
        assert result['failed_negative_cases'] == []
        assert result['failed_ranking_cases'] == ['case-3']
        assert result['disclaimer'] == synthetic_report['disclaimer']
        assert 'scores' not in result and 'answers' not in result
