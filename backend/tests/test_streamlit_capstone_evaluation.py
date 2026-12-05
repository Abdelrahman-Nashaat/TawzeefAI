"""Exercise the explicit HR capstone evaluation panel through Streamlit."""

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

pytest.importorskip('streamlit')
from streamlit.testing.v1 import AppTest

from app.main import create_app
from streamlit_client import LocalApi


def test_hr_can_run_capstone_evaluation_from_streamlit(tmp_path):
    app = create_app(tmp_path / 'streamlit-evaluation.sqlite3', seed_demo=True)
    evaluation_calls = []
    synthetic_result = {
        'summary': {
            'ranking_correct': 8, 'ranking_total': 10,
            'retrieval_recall_at_3': 27, 'retrieval_total': 30,
            'negative_passed': 4, 'negative_total': 4,
        },
        'missed_retrieval_cases': ['case-1', 'case-2', 'case-3'],
        'failed_negative_cases': [],
        'failed_ranking_cases': ['case-4', 'case-5'],
        'disclaimer': 'Synthetic draft labels are not human reviewed.',
    }
    with TestClient(app) as server:
        def forward(request):
            if request.url.path == '/api/evaluation/capstone':
                evaluation_calls.append(request.method)
                return httpx.Response(200, json=synthetic_result)
            server.cookies.clear()
            response = server.request(request.method, request.url.raw_path.decode(),
                                      headers=dict(request.headers), content=request.content)
            return httpx.Response(response.status_code, headers=response.headers, content=response.content)

        api = LocalApi(8000, transport=httpx.MockTransport(forward))
        try:
            user = api.request('POST', '/api/auth/login', json={
                'username': 'hr', 'password': 'hr-demo-only',
            })
            ui = AppTest.from_file(str(Path(__file__).resolve().parents[1] / 'streamlit_app.py'),
                                   default_timeout=30)
            ui.session_state['local_api'] = api
            ui.session_state['current_user'] = user
            ui.run()
            assert not ui.exception
            assert not evaluation_calls

            next(button for button in ui.button if button.key == 'run_capstone_evaluation').click().run()
            assert not ui.exception
            assert evaluation_calls == ['GET']
            assert {metric.label: metric.value for metric in ui.metric}['Ranking pairs passed'] == '8 / 10'
            assert {metric.label: metric.value for metric in ui.metric}['Policy sources retrieved'] == '27 / 30'
            assert any('3 retrieval, 0 policy, 2 ranking cases' in item.value for item in ui.caption)
            assert any(synthetic_result['disclaimer'] in item.value for item in ui.caption)
        finally:
            api.close()
