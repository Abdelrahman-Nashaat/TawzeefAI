"""Cancellation emails require an earlier confirmed message and human review."""
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from test_postgres_experimental_api import db_for, mode  # noqa: F401
from test_postgres_scheduling import ready_booking

from app.main import create_app


def setup(app, candidate, hr):
    application, slot = ready_booking(candidate, hr)
    interview = candidate.post(f'/api/slots/{slot}/book', json={'application_id': application}).json()['id']
    url = f'/api/google/interviews/{interview}/email'
    app.state.google_email_preflight = lambda kind: lambda **kwargs: {'status': 'confirmed', 'provider_id': 'synthetic'}
    draft = hr.post(url, json={'confirmed': True, 'recipient': 'test@example.com'}).json()
    assert hr.post(url + '/send', json={'confirmed': True, 'delivery_id': draft['id'], 'recipient': draft['recipient']}).json()['state'] == 'confirmed'
    return application, interview


def test_review_confirmation_and_cancellation(mode):  # noqa: F811
    app = create_app(seed_demo=True)
    with TestClient(app) as candidate, TestClient(app) as hr:
        _, interview = setup(app, candidate, hr)
        url = f'/api/google/interviews/{interview}/cancellation-email'
        assert hr.get(url).status_code == 409
        assert candidate.post(f'/api/interviews/{interview}/candidate-cancel').status_code == 200
        assert candidate.get(url).status_code == 403
        preview = hr.get(url).json()
        assert preview['recipient'] == 'test@example.com'
        assert preview['subject'] == 'Interview cancellation'
        assert 'cancelled' in preview['body'] and preview['state'] is None
        calls = []
        def preflight(kind):
            assert kind == 'cancellation_email'
            def send(**kwargs):
                calls.append(kwargs)
                return {'status': 'confirmed', 'provider_id': 'synthetic'}
            return send
        app.state.google_email_preflight = preflight
        assert hr.post(url, json={'confirmed': True, 'fingerprint': 'a' * 64}).status_code == 409
        payload = {'confirmed': True, 'fingerprint': preview['fingerprint']}
        assert hr.post(url, json=payload).json()['state'] == 'confirmed'
        assert calls[0]['recipient'] == 'test@example.com' and calls[0]['kind'] == 'cancellation_email'
        assert hr.post(url, json=payload).status_code == 409 and len(calls) == 1


def test_concurrent_and_uncertain_send_never_retry(mode):  # noqa: F811
    app = create_app(seed_demo=True)
    started, release = threading.Event(), threading.Event()
    calls = []
    with TestClient(app) as candidate, TestClient(app) as hr, ThreadPoolExecutor(max_workers=1) as pool:
        _, interview = setup(app, candidate, hr)
        assert candidate.post(f'/api/interviews/{interview}/candidate-cancel').status_code == 200
        url = f'/api/google/interviews/{interview}/cancellation-email'
        preview = hr.get(url).json()
        def preflight(kind):
            def send(**kwargs):
                calls.append(kwargs)
                started.set()
                assert release.wait(20)
                raise TimeoutError('ambiguous')
            return send
        app.state.google_email_preflight = preflight
        payload = {'confirmed': True, 'fingerprint': preview['fingerprint']}
        future = pool.submit(hr.post, url, json=payload)
        assert started.wait(20)
        try:
            assert hr.post(url, json=payload).status_code == 409
        finally:
            release.set()
        assert future.result(timeout=20).json()['state'] == 'uncertain'
        assert hr.post(url, json=payload).status_code == 409 and len(calls) == 1


@pytest.mark.parametrize('action', ['withdraw', 'reject'])
def test_withdrawal_and_rejection_offer_original_recipient(mode, action):  # noqa: F811
    app = create_app(seed_demo=True)
    with TestClient(app) as candidate, TestClient(app) as hr:
        application, interview = setup(app, candidate, hr)
        if action == 'withdraw':
            cancelled = candidate.post(f'/api/applications/{application}/withdraw', json={'confirmed': True})
        else:
            cancelled = hr.post(f'/api/applications/{application}/decision', json={'decision': 'reject', 'note': 'reviewed'})
        assert cancelled.status_code == 200, cancelled.text
        assert hr.get(f'/api/google/interviews/{interview}/cancellation-email').json()['recipient'] == 'test@example.com'


def test_expired_session_during_preflight_does_not_send(mode):  # noqa: F811
    app = create_app(seed_demo=True)
    started, release = threading.Event(), threading.Event()
    calls = []
    with TestClient(app) as candidate, TestClient(app) as hr, ThreadPoolExecutor(max_workers=1) as pool:
        _, interview = setup(app, candidate, hr)
        assert candidate.post(f'/api/interviews/{interview}/candidate-cancel').status_code == 200
        url = f'/api/google/interviews/{interview}/cancellation-email'
        preview = hr.get(url).json()
        def preflight(kind):
            started.set()
            assert release.wait(20)
            return lambda **kwargs: calls.append(kwargs)
        app.state.google_email_preflight = preflight
        future = pool.submit(hr.post, url, json={'confirmed': True, 'fingerprint': preview['fingerprint']})
        assert started.wait(20)
        try:
            with db_for(mode) as db:
                db.execute("DELETE FROM sessions WHERE user_id=(SELECT id FROM users WHERE username='hr')")
        finally:
            release.set()
        assert future.result(timeout=20).status_code == 401
        assert not calls


def test_post_claim_session_expiry_does_not_contact_provider(mode, monkeypatch):  # noqa: F811
    import app.postgres_cancellation_email as cancellation
    import app.postgres_experimental as pg_app

    app = create_app(seed_demo=True)
    with TestClient(app) as candidate, TestClient(app) as hr:
        _, interview = setup(app, candidate, hr)
        assert candidate.post(f'/api/interviews/{interview}/candidate-cancel').status_code == 200
        url = f'/api/google/interviews/{interview}/cancellation-email'
        preview = hr.get(url).json()
        calls = []
        app.state.google_email_preflight = lambda kind: lambda **kwargs: calls.append(kwargs)
        original_snapshot = cancellation._snapshot
        count = 0
        def snapshot(db, interview_id):
            nonlocal count
            result = original_snapshot(db, interview_id)
            count += 1
            if count == 3:  # Initial check, claim, then post-claim revalidation.
                monkeypatch.setattr(pg_app, 'time', SimpleNamespace(time=lambda: time.time() + 365 * 24 * 3600))
            return result
        monkeypatch.setattr(cancellation, '_snapshot', snapshot)
        result = hr.post(url, json={'confirmed': True, 'fingerprint': preview['fingerprint']})
        assert result.status_code == 401
        assert not calls
        with db_for(mode) as db:
            assert db.execute('SELECT state FROM pg_cancellation_emails').fetchone()['state'] == 'rejected'
            assert db.execute("SELECT count(*) AS n FROM audit_events WHERE action='cancellation_email_preflight_rejected'").fetchone()['n'] == 1


def test_uncertain_confirmation_is_never_used(mode):  # noqa: F811
    app = create_app(seed_demo=True)
    with TestClient(app) as candidate, TestClient(app) as hr:
        _, interview = setup(app, candidate, hr)
        assert candidate.post(f'/api/interviews/{interview}/candidate-cancel').status_code == 200
        with db_for(mode) as db:
            db.execute("UPDATE pg_email_deliveries SET state='uncertain' WHERE interview_id=%s", (interview,))
        assert hr.get(f'/api/google/interviews/{interview}/cancellation-email').status_code == 409
