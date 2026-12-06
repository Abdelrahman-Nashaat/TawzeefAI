"""The PostgreSQL demo serves only its own browser assets."""
from fastapi.testclient import TestClient
from test_postgres_experimental_api import mode  # noqa: F401

from app.main import create_app


def test_postgres_demo_assets_and_isolation(mode):  # noqa: F811
    with TestClient(create_app(seed_demo=True)) as client:
        page = client.get('/')
        assert page.status_code == 200
        assert 'Synthetic CV' in page.text
        assert '/postgres-demo.js' in page.text
        assert '/postgres-demo-evidence-bundle.js' in page.text
        assert '/postgres-demo-ocr-options.js' in page.text
        assert '/postgres-demo-favicon.svg' in page.text
        assert page.headers['cache-control'] == 'no-store'
        script = client.get('/postgres-demo.js')
        assert script.status_code == 200
        assert 'textContent' in script.text
        assert 'innerHTML' not in script.text
        evidence_bundle = client.get('/postgres-demo-evidence-bundle.js')
        assert evidence_bundle.status_code == 200
        assert 'createReviewedPassage' in evidence_bundle.text
        ocr_options = client.get('/postgres-demo-ocr-options.js')
        assert ocr_options.status_code == 200
        assert 'requestParameters' in ocr_options.text
        assert client.get('/postgres-demo.css').status_code == 200
        favicon = client.get('/postgres-demo-favicon.svg')
        assert favicon.status_code == 200
        assert favicon.headers['content-type'].startswith('image/svg+xml')
        assert '<svg' in favicon.text
        assert client.get('/assets/app.js').status_code == 404
        assert client.get('/api/applications').status_code == 401
