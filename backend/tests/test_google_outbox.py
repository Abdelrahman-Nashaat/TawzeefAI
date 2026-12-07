import importlib
import importlib.util
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.db import connect
from app.main import create_app


@pytest.fixture
def demo(tmp_path):
    assert importlib.util.find_spec('app.google_outbox') is not None
    outbox = importlib.import_module('app.google_outbox')
    path = tmp_path / 'outbox.sqlite3'
    app = create_app(path, seed_demo=True)
    app.include_router(outbox.router)
    with TestClient(app) as client:
        outbox.initialize_google_outbox(path)
        with connect(path) as db:
            candidate = db.execute("SELECT id FROM users WHERE username='candidate'").fetchone()[0]
            hr = db.execute("SELECT id FROM users WHERE username='hr'").fetchone()[0]
            app_id = db.execute('''INSERT INTO applications(candidate_id,job_id,filename,resume_text)
                VALUES (?, 'job-backend-python', 'synthetic.docx', 'synthetic')''', (candidate,)).lastrowid
            start = (datetime.now(UTC) + timedelta(days=2)).isoformat()
            end = (datetime.now(UTC) + timedelta(days=2, hours=1)).isoformat()
            interview = db.execute('''INSERT INTO interviews(application_id,candidate_id,start_at,end_at,
                interviewer,interviewer_key,created_by) VALUES (?,?,?,?,?,?,?)''',
                (app_id, candidate, start, end, 'synthetic', 'synthetic', hr)).lastrowid
        yield client, app, path, interview, hr


def login(client, username):
    assert client.post('/api/auth/login', json={'username': username, 'password': f'{username}-demo-only'}).status_code == 200


def test_reprepare_definite_rejection_preserves_history_and_requires_new_review(demo):
    client, app, path, interview, _ = demo
    login(client, 'hr')
    delivery = client.post(f'/api/google/interviews/{interview}/deliveries', json={
        'kind': 'email', 'recipient': 'old@example.test', 'confirmed': True,
    }).json()
    target = f"/api/google/deliveries/{delivery['id']}"
    calls = []
    app.state.google_dispatcher = lambda **kw: calls.append(kw) or {'status': 'rejected'}
    assert client.post(target + '/send', json={'confirmed': True, 'expected_recipient': 'old@example.test'}).json()['state'] == 'rejected'
    assert client.post(target + '/reprepare', json={'confirmed': False, 'expected_generation': 0}).status_code == 422
    login(client, 'candidate')
    assert client.post(target + '/reprepare', json={'confirmed': True, 'expected_generation': 0}).status_code == 403
    login(client, 'hr')
    renewed = client.post(target + '/reprepare', json={'confirmed': True, 'expected_generation': 0})
    assert renewed.status_code == 200
    assert renewed.json()['state'] == 'pending' and renewed.json()['retry_generation'] == 1
    assert len(calls) == 1  # Repreparing does not contact Google.
    assert client.post(target + '/reprepare', json={'confirmed': True, 'expected_generation': 0}).status_code == 409
    correction = {'confirmed': True, 'expected_recipient': 'old@example.test', 'recipient': 'new@example.test'}
    assert client.patch(target + '/recipient', json=correction).status_code == 409
    assert client.patch(target + '/recipient', json={**correction, 'expected_generation': 1}).status_code == 200
    assert client.post(target + '/send', json={'confirmed': True, 'expected_recipient': 'new@example.test'}).status_code == 409
    assert client.post(target + '/send', json={'confirmed': True, 'expected_generation': 0, 'expected_recipient': 'new@example.test'}).status_code == 409
    assert len(calls) == 1
    with connect(path) as db:
        record = db.execute('SELECT * FROM google_rejected_attempts WHERE delivery_id=?', (delivery['id'],)).fetchone()
        assert record['generation'] == 0 and record['recipient'] == 'old@example.test'
        assert db.execute("SELECT count(*) FROM audit_events WHERE action='google_delivery_reprepared'").fetchone()[0] == 1
    assert client.post(target + '/send', json={'confirmed': True, 'expected_generation': 1,
                                               'expected_recipient': 'new@example.test'}).json()['state'] == 'rejected'
    assert client.post(target + '/reprepare', json={'confirmed': True, 'expected_generation': 0}).status_code == 409
    assert client.post(target + '/reprepare', json={'confirmed': True, 'expected_generation': 1}).json()['retry_generation'] == 2
    with connect(path) as db:
        assert db.execute('SELECT count(*) FROM google_rejected_attempts WHERE delivery_id=?', (delivery['id'],)).fetchone()[0] == 2


@pytest.mark.parametrize('state', ['pending', 'sending', 'uncertain', 'confirmed'])
def test_reprepare_refuses_nonrejected_delivery(demo, state):
    client, app, path, interview, _ = demo
    login(client, 'hr')
    delivery = client.post(f'/api/google/interviews/{interview}/deliveries', json={
        'kind': 'calendar', 'confirmed': True,
    }).json()
    with connect(path) as db:
        db.execute('UPDATE google_deliveries SET state=? WHERE id=?', (state, delivery['id']))
    app.state.google_dispatcher = lambda **kw: pytest.fail('must not send')
    assert client.post(f"/api/google/deliveries/{delivery['id']}/reprepare", json={
        'confirmed': True, 'expected_generation': 0,
    }).status_code == 409
    with connect(path) as db:
        assert db.execute('SELECT count(*) FROM google_rejected_attempts').fetchone()[0] == 0


def test_concurrent_reprepare_claims_only_one_new_draft(demo):
    client, _, path, interview, _ = demo
    login(client, 'hr')
    delivery = client.post(f'/api/google/interviews/{interview}/deliveries', json={
        'kind': 'calendar', 'confirmed': True,
    }).json()
    with connect(path) as db:
        db.execute("UPDATE google_deliveries SET state='rejected' WHERE id=?", (delivery['id'],))
    target = f"/api/google/deliveries/{delivery['id']}/reprepare"
    barrier = threading.Barrier(2)
    def request():
        barrier.wait(timeout=5)
        return client.post(target, json={'confirmed': True, 'expected_generation': 0}).status_code
    with ThreadPoolExecutor(max_workers=2) as executor:
        assert sorted(executor.map(lambda _: request(), range(2))) == [200, 409]
    with connect(path) as db:
        assert db.execute('SELECT count(*) FROM google_rejected_attempts').fetchone()[0] == 1
        row = db.execute('SELECT state,retry_generation,event_id FROM google_deliveries WHERE id=?', (delivery['id'],)).fetchone()
        assert row['state'] == 'pending' and row['retry_generation'] == 1 and row['event_id'] != delivery['event_id']


def test_old_send_cannot_claim_reprepared_generation_after_preflight(demo):
    client, app, path, interview, _ = demo
    login(client, 'hr')
    delivery = client.post(f'/api/google/interviews/{interview}/deliveries', json={
        'kind': 'email', 'recipient': 'person@example.test', 'confirmed': True,
    }).json()
    target = f"/api/google/deliveries/{delivery['id']}"
    calls = []
    def preflight(kind):
        # Simulate a concurrent request which was definitely rejected and then
        # explicitly reprepared while this request performed its preflight.
        with connect(path) as db:
            db.execute("UPDATE google_deliveries SET state='rejected' WHERE id=?", (delivery['id'],))
        assert client.post(target + '/reprepare', json={'confirmed': True, 'expected_generation': 0}).status_code == 200
        return lambda **kw: calls.append(kw)
    app.state.google_preflight = preflight
    result = client.post(target + '/send', json={'confirmed': True, 'expected_generation': 0,
                                                'expected_recipient': 'person@example.test'})
    assert result.status_code == 409 and calls == []
    with connect(path) as db:
        row = db.execute('SELECT state,retry_generation FROM google_deliveries WHERE id=?', (delivery['id'],)).fetchone()
        assert row['state'] == 'pending' and row['retry_generation'] == 1


def test_drafts_require_hr_and_confirmation_and_never_send_by_default(demo):
    client, _, path, interview, _ = demo
    endpoint = f'/api/google/interviews/{interview}/deliveries'
    assert client.get(endpoint).status_code == 401
    login(client, 'candidate')
    assert client.get(endpoint).status_code == 403
    assert client.post(endpoint, json={'kind': 'calendar', 'confirmed': True}).status_code == 403
    login(client, 'hr')
    assert client.post(endpoint, json={'kind': 'email', 'recipient': 'candidate@example.test'}).status_code == 422
    assert client.post(endpoint, json={'kind': 'calendar', 'recipient': 'candidate@example.test', 'confirmed': True}).status_code == 422
    created = client.post(endpoint, json={'kind': 'calendar', 'confirmed': True})
    assert created.status_code == 201
    delivery = created.json()
    assert delivery['state'] == 'pending' and delivery['recipient'] is None
    assert len(delivery['event_id']) == 32
    same = client.post(endpoint, json={'kind': 'calendar', 'confirmed': True}).json()
    assert same['id'] == delivery['id'] and same['event_id'] == delivery['event_id']
    assert client.post(f"/api/google/deliveries/{delivery['id']}/send", json={'confirmed': True}).status_code == 503
    with connect(path) as db:
        assert db.execute('SELECT state FROM google_deliveries WHERE id=?', (delivery['id'],)).fetchone()[0] == 'pending'


def test_missing_provider_credentials_leave_draft_pending(demo):
    client, app, path, interview, _ = demo
    login(client, 'hr')
    delivery = client.post(f'/api/google/interviews/{interview}/deliveries', json={
        'kind': 'calendar', 'confirmed': True,
    }).json()
    calls = []
    app.state.google_dispatcher = lambda **kwargs: calls.append(kwargs)

    def unavailable(kind):
        raise RuntimeError('sensitive credential details')

    app.state.google_preflight = unavailable
    response = client.post(f"/api/google/deliveries/{delivery['id']}/send", json={'confirmed': True})
    assert response.status_code == 503 and 'sensitive credential details' not in response.text
    assert not calls
    with connect(path) as db:
        assert db.execute('SELECT state FROM google_deliveries WHERE id=?', (delivery['id'],)).fetchone()[0] == 'pending'


def test_pending_email_recipient_can_be_corrected_only_with_current_review(demo):
    client, app, path, interview, _ = demo
    login(client, 'hr')
    delivery = client.post(f'/api/google/interviews/{interview}/deliveries', json={
        'kind': 'email', 'recipient': 'wrong@example.test', 'confirmed': True,
    }).json()
    target = f"/api/google/deliveries/{delivery['id']}"
    corrected = {'expected_recipient': 'wrong@example.test', 'recipient': 'correct@example.test', 'confirmed': True}
    assert client.patch(target + '/recipient', json={**corrected, 'confirmed': False}).status_code == 422
    assert client.patch(target + '/recipient', json={**corrected, 'recipient': 'bad address'}).status_code == 422
    login(client, 'candidate')
    assert client.patch(target + '/recipient', json=corrected).status_code == 403
    login(client, 'hr')
    assert client.patch(target + '/recipient', json=corrected).json()['recipient'] == 'correct@example.test'
    assert client.patch(target + '/recipient', json=corrected).status_code == 409
    calls = []
    app.state.google_dispatcher = lambda **kw: calls.append(kw) or {'status': 'confirmed', 'provider_id': 'fake'}
    assert client.post(target + '/send', json={'confirmed': True, 'expected_recipient': 'wrong@example.test'}).status_code == 409
    assert client.post(target + '/send', json={'confirmed': True}).status_code == 409
    assert calls == []
    assert client.post(target + '/send', json={'confirmed': True, 'expected_recipient': 'correct@example.test'}).json()['state'] == 'confirmed'
    assert calls[0]['recipient'] == 'correct@example.test'
    assert client.patch(target + '/recipient', json={**corrected, 'expected_recipient': 'correct@example.test'}).status_code == 409
    with connect(path) as db:
        audits = str([dict(row) for row in db.execute("SELECT details FROM audit_events WHERE action='google_recipient_corrected'")])
        assert 'wrong@example.test' not in audits and 'correct@example.test' not in audits


def test_correct_recipient_race_against_send_never_delivers_unreviewed_address(demo):
    client, app, _, interview, _ = demo
    login(client, 'hr')
    delivery = client.post(f'/api/google/interviews/{interview}/deliveries', json={
        'kind': 'email', 'recipient': 'old@example.test', 'confirmed': True,
    }).json()
    calls = []
    def preflight(kind):
        response = client.patch(f"/api/google/deliveries/{delivery['id']}/recipient", json={
            'confirmed': True, 'expected_recipient': 'old@example.test', 'recipient': 'new@example.test',
        })
        assert response.status_code == 200
        return lambda **kw: calls.append(kw)
    app.state.google_preflight = preflight
    response = client.post(f"/api/google/deliveries/{delivery['id']}/send", json={
        'confirmed': True, 'expected_recipient': 'old@example.test',
    })
    assert response.status_code == 409 and calls == []


@pytest.mark.parametrize('state', ['sending', 'uncertain', 'rejected', 'confirmed'])
def test_recipient_cannot_be_edited_after_an_attempt(demo, state):
    client, _, path, interview, _ = demo
    login(client, 'hr')
    delivery = client.post(f'/api/google/interviews/{interview}/deliveries', json={
        'kind': 'email', 'recipient': 'old@example.test', 'confirmed': True,
    }).json()
    with connect(path) as db:
        db.execute('UPDATE google_deliveries SET state=? WHERE id=?', (state, delivery['id']))
    response = client.patch(f"/api/google/deliveries/{delivery['id']}/recipient", json={
        'confirmed': True, 'expected_recipient': 'old@example.test', 'recipient': 'new@example.test',
    })
    assert response.status_code == 409
    with connect(path) as db:
        assert db.execute('SELECT recipient FROM google_deliveries WHERE id=?', (delivery['id'],)).fetchone()[0] == 'old@example.test'


def test_preflight_prepares_request_local_dispatch_and_rechecks_interview(demo):
    client, app, path, interview, _ = demo
    login(client, 'hr')
    delivery = client.post(f'/api/google/interviews/{interview}/deliveries', json={
        'kind': 'calendar', 'confirmed': True,
    }).json()
    calls = []
    app.state.google_dispatcher = lambda **kwargs: pytest.fail('global dispatcher should not be used')

    def preflight(kind):
        assert kind == 'calendar'
        with connect(path) as db:
            db.execute("UPDATE interviews SET status='cancelled' WHERE id=?", (interview,))
        return lambda **kwargs: calls.append(kwargs)

    app.state.google_preflight = preflight
    response = client.post(f"/api/google/deliveries/{delivery['id']}/send", json={'confirmed': True})
    assert response.status_code == 409
    assert calls == []
    with connect(path) as db:
        assert db.execute('SELECT state FROM google_deliveries WHERE id=?', (delivery['id'],)).fetchone()[0] == 'pending'


def test_preflight_request_local_dispatcher_is_used(demo):
    client, app, _, interview, _ = demo
    login(client, 'hr')
    delivery = client.post(f'/api/google/interviews/{interview}/deliveries', json={
        'kind': 'calendar', 'confirmed': True,
    }).json()
    def prepare(kind):
        def dispatch(**kwargs):
            return {'status': 'confirmed', 'provider_id': kwargs['event_id'], 'etag': '"original"'}
        dispatch.google_credential_binding = 'a' * 64
        return dispatch
    app.state.google_preflight = prepare
    response = client.post(f"/api/google/deliveries/{delivery['id']}/send", json={'confirmed': True})
    assert response.status_code == 200 and response.json()['state'] == 'confirmed'


def test_timeout_and_crash_state_prevent_duplicate_send(demo):
    client, app, _path, interview, _ = demo
    login(client, 'hr')
    endpoint = f'/api/google/interviews/{interview}/deliveries'
    delivery = client.post(endpoint, json={'kind': 'email', 'recipient': 'candidate@example.test', 'confirmed': True}).json()
    entered, release = threading.Event(), threading.Event()
    calls = []

    def dispatch(**kwargs):
        calls.append(kwargs)
        entered.set()
        assert release.wait(timeout=10)
        raise TimeoutError('private provider details')

    app.state.google_dispatcher = dispatch
    target = f"/api/google/deliveries/{delivery['id']}/send"
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(client.post, target, json={'confirmed': True, 'expected_recipient': 'candidate@example.test'})
        try:
            assert entered.wait(timeout=10)
            assert client.post(target, json={'confirmed': True, 'expected_recipient': 'candidate@example.test'}).status_code == 409
        finally:
            release.set()
        result = first.result(timeout=10)
    assert result.status_code == 200 and result.json()['state'] == 'uncertain'
    assert 'private provider details' not in result.text and len(calls) == 1
    assert client.post(target, json={'confirmed': True, 'expected_recipient': 'candidate@example.test'}).status_code == 409
    with connect(_path) as db:
        audit = str([dict(row) for row in db.execute("SELECT * FROM audit_events WHERE action LIKE 'google_%'")])
    assert 'candidate@example.test' not in audit


@pytest.mark.parametrize('outcome,attempt_state,delivery_state', [
    ('sent', 'verified_sent', 'confirmed'),
    ('not_sent', 'verified_not_sent', 'rejected'),
])
def test_uncertain_email_requires_audited_hr_resolution_before_any_retry(demo, outcome, attempt_state, delivery_state):
    client, app, path, interview, hr = demo
    login(client, 'hr')
    delivery = client.post(f'/api/google/interviews/{interview}/deliveries', json={
        'kind': 'email', 'recipient': 'candidate@example.test', 'confirmed': True,
    }).json()
    app.state.google_dispatcher = lambda **kwargs: (_ for _ in ()).throw(TimeoutError('synthetic timeout'))
    target = f"/api/google/deliveries/{delivery['id']}"
    result = client.post(target + '/send', json={
        'confirmed': True, 'expected_recipient': 'candidate@example.test', 'expected_generation': 0,
    })
    assert result.status_code == 200 and result.json()['state'] == 'uncertain'
    history = client.get(target + '/email-attempts')
    assert history.status_code == 200 and len(history.json()['attempts']) == 1
    attempt = history.json()['attempts'][0]
    assert attempt['state'] == 'uncertain' and attempt['generation'] == 0
    resolve = f"/api/google/email-attempts/{attempt['id']}/resolve"
    payload = {'confirmed': True, 'outcome': outcome}
    login(client, 'candidate')
    assert client.post(resolve, json=payload).status_code == 403
    login(client, 'hr')
    assert client.post(resolve, json={**payload, 'confirmed': False}).status_code == 422
    resolved = client.post(resolve, json=payload)
    assert resolved.status_code == 200 and resolved.json()['state'] == attempt_state
    assert resolved.json()['delivery_state'] == delivery_state
    assert client.post(resolve, json=payload).status_code == 409
    calls = []
    app.state.google_dispatcher = lambda **kwargs: calls.append(kwargs)
    assert client.post(target + '/send', json={
        'confirmed': True, 'expected_recipient': 'candidate@example.test', 'expected_generation': 0,
    }).status_code == 409
    assert calls == []
    with connect(path) as db:
        row = db.execute('SELECT state,retry_generation FROM google_deliveries WHERE id=?', (delivery['id'],)).fetchone()
        attempt_row = db.execute('SELECT state,resolved_by FROM google_email_attempts WHERE id=?', (attempt['id'],)).fetchone()
        audit = db.execute("SELECT action,details FROM audit_events WHERE action LIKE 'google_email_attempt_%'").fetchone()
    assert row['state'] == delivery_state and row['retry_generation'] == 0
    assert attempt_row['state'] == attempt_state and attempt_row['resolved_by'] == hr
    assert audit['action'] == f'google_email_attempt_{attempt_state}'
    assert json.loads(audit['details']) == {'delivery_id': delivery['id'], 'attempt_id': attempt['id'], 'kind': 'email'}


def test_email_attempt_migration_backfills_existing_uncertain_state(demo):
    client, _, path, interview, _ = demo
    login(client, 'hr')
    delivery = client.post(f'/api/google/interviews/{interview}/deliveries', json={
        'kind': 'email', 'recipient': 'candidate@example.test', 'confirmed': True,
    }).json()
    with connect(path) as db:
        db.execute("UPDATE google_deliveries SET state='uncertain' WHERE id=?", (delivery['id'],))
        db.execute('DELETE FROM google_email_attempts WHERE delivery_id=?', (delivery['id'],))
    importlib.import_module('app.google_outbox').initialize_google_outbox(path)
    with connect(path) as db:
        attempt = db.execute('SELECT generation,state FROM google_email_attempts WHERE delivery_id=?', (delivery['id'],)).fetchone()
    assert attempt['generation'] == 0 and attempt['state'] == 'uncertain'


def test_inactive_account_and_cancelled_interview_cannot_be_dispatched(demo):
    client, app, path, interview, hr = demo
    login(client, 'hr')
    endpoint = f'/api/google/interviews/{interview}/deliveries'
    delivery = client.post(endpoint, json={'kind': 'calendar', 'confirmed': True}).json()
    calls = []
    app.state.google_dispatcher = lambda **kwargs: calls.append(kwargs)
    with connect(path) as db:
        db.execute('UPDATE users SET active=0 WHERE id=?', (hr,))
    assert client.post(f"/api/google/deliveries/{delivery['id']}/send", json={'confirmed': True}).status_code == 401
    with connect(path) as db:
        db.execute('UPDATE users SET active=1 WHERE id=?', (hr,))
        db.execute("UPDATE interviews SET status='cancelled' WHERE id=?", (interview,))
    assert client.post(f"/api/google/deliveries/{delivery['id']}/send", json={'confirmed': True}).status_code == 409
    assert not calls


def test_revocation_during_dispatch_hides_result_but_records_outcome(demo):
    client, app, path, interview, hr = demo
    login(client, 'hr')
    delivery = client.post(f'/api/google/interviews/{interview}/deliveries', json={
        'kind': 'email', 'recipient': 'candidate@example.test', 'confirmed': True,
    }).json()

    def dispatch(**kwargs):
        with connect(path) as db:
            db.execute('UPDATE users SET active=0 WHERE id=?', (hr,))
        return {'status': 'confirmed', 'provider_id': 'message-1'}

    app.state.google_dispatcher = dispatch
    result = client.post(f"/api/google/deliveries/{delivery['id']}/send", json={'confirmed': True, 'expected_recipient': 'candidate@example.test'})
    assert result.status_code == 401 and 'candidate@example.test' not in result.text
    with connect(path) as db:
        assert db.execute('SELECT state FROM google_deliveries WHERE id=?', (delivery['id'],)).fetchone()[0] == 'confirmed'


def test_calendar_removal_precedes_local_cancellation_and_unblocks_it(demo):
    client, app, path, interview, _ = demo
    login(client, 'hr')
    delivery = client.post(f'/api/google/interviews/{interview}/deliveries', json={
        'kind': 'calendar', 'confirmed': True,
    }).json()
    binding = 'b' * 64

    def prepare(kind):
        assert kind == 'calendar'

        def dispatch(**kwargs):
            return {'status': 'confirmed', 'provider_id': kwargs['event_id'], 'etag': '"v1"'}

        dispatch.google_credential_binding = binding
        return dispatch

    app.state.google_preflight = prepare
    sent = client.post(f"/api/google/deliveries/{delivery['id']}/send", json={'confirmed': True})
    assert sent.status_code == 200 and sent.json()['state'] == 'confirmed'

    # A confirmed external event must be removed while the local interview is still scheduled.
    assert client.post(f"/api/interviews/{interview}/cancel").status_code == 409
    calls = []

    def removal_preflight():
        def remove(**kwargs):
            calls.append(kwargs)
            return {'status': 'removed'}

        remove.google_credential_binding = binding
        return remove

    app.state.google_calendar_removal_preflight = removal_preflight
    removed = client.post(
        f"/api/google/deliveries/{delivery['id']}/calendar-removal", json={'confirmed': True},
    )
    assert removed.status_code == 200 and removed.json()['state'] == 'removed'
    assert len(calls) == 1 and calls[0]['etag'] == '"v1"'

    cancelled = client.post(f"/api/interviews/{interview}/cancel")
    assert cancelled.status_code == 200 and cancelled.json()['status'] == 'cancelled'
    assert client.post(
        f"/api/google/deliveries/{delivery['id']}/calendar-removal", json={'confirmed': True},
    ).status_code == 409
    with connect(path) as db:
        assert db.execute(
            'SELECT state FROM google_calendar_removals WHERE delivery_id=?', (delivery['id'],)
        ).fetchone()[0] == 'removed'


def test_sending_survives_restart_and_blocks_retries_and_cancellation(demo):
    client, _, path, interview, _ = demo
    module = importlib.import_module('app.google_outbox')
    login(client, 'hr')
    delivery = client.post(f'/api/google/interviews/{interview}/deliveries', json={
        'kind': 'calendar', 'confirmed': True,
    }).json()
    with connect(path) as db:
        db.execute('BEGIN IMMEDIATE')
        assert module.cancellation_block_reason(db, interview) is None
        db.execute("UPDATE google_deliveries SET state='sending' WHERE id=?", (delivery['id'],))
        assert module.cancellation_block_reason(db, interview) == 'google_delivery_in_flight_or_unresolved'
    restarted = create_app(path, seed_demo=True)
    restarted.include_router(module.router)
    calls = []
    restarted.state.google_dispatcher = lambda **kwargs: calls.append(kwargs)
    with TestClient(restarted) as again:
        module.initialize_google_outbox(path)
        login(again, 'hr')
        assert again.get(f'/api/google/interviews/{interview}/deliveries').json()[0]['state'] == 'sending'
        assert again.post(f"/api/google/deliveries/{delivery['id']}/send", json={'confirmed': True}).status_code == 409
    assert calls == []
    with connect(path) as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute("UPDATE google_deliveries SET state='confirmed' WHERE id=?", (delivery['id'],))
        assert module.cancellation_block_reason(db, interview) == 'google_calendar_requires_reconciliation'


def test_actor_disabled_after_authentication_is_rechecked_in_transaction(demo):
    from app.auth import User, get_current_user

    client, app, path, interview, hr = demo
    login(client, 'hr')

    def stale_identity():
        with connect(path) as db:
            row = db.execute('SELECT username,display_name FROM users WHERE id=?', (hr,)).fetchone()
            db.execute('UPDATE users SET active=0 WHERE id=?', (hr,))
        return User(id=hr, username=row['username'], display_name=row['display_name'], role='hr')

    app.dependency_overrides[get_current_user] = stale_identity
    try:
        response = client.post(f'/api/google/interviews/{interview}/deliveries', json={
            'kind': 'calendar', 'confirmed': True,
        })
        assert response.status_code == 401
        with connect(path) as db:
            assert db.execute('SELECT count(*) FROM google_deliveries').fetchone()[0] == 0
    finally:
        app.dependency_overrides.clear()
