# Google Calendar and Gmail integration: development status

Delivery drafts created before candidate-context tracking have no verified
context and cannot be sent or reprepared. A pending or rejected legacy or stale
draft can be bound to a current interview through the local
`POST /api/google/deliveries/{id}/review-context` endpoint: first request an
HR delivery proposal, inspect its candidate, application, recipient, interview
and exact contents, then submit that proposal's fingerprint, recipient and
`confirmed: true` to the endpoint. This increments the delivery generation,
invalidating older send confirmations. Rejected drafts still require the separate
reprepare operation; no provider action is performed by the review. The existing
delivery proposal panel displays recovery controls for eligible stale drafts.
Address ownership remains unverified.
Only interview cancellation is serialized against dispatch; a concurrent
candidate account change or direct database change to application ownership
immediately after the last validation can race a provider call. Application
ownership changes are not a supported UI operation. Do not use this demo for
real candidate data.

Primary SQLite confirmation emails now have a durable attempt ledger, an HR-only
attempt-history view, and an audited resolution route. Each send is serialized
against resolution with a canonical per-database OS lock shared by local app
processes. If a send is interrupted or Gmail's outcome is uncertain, HR must
inspect Gmail and explicitly attest either `sent` or `not_sent`; the application
does not infer provider truth. A verified send closes the attempt. A verified
non-send rejects the current delivery and requires a newly prepared, reviewed
generation before any retry. Migration backfills only the current delivery
state and generation for older databases; it cannot reconstruct attempts that
were never recorded. This recovery flow has synthetic regression coverage only;
no live Gmail recovery has been verified.

After a provider call returns, the server checks the delivery's recorded
candidate and interview context against its monotonic revision in the same
transaction that saves the outcome. If it changed, even temporarily, the
delivery retains the actual provider outcome and shows an HR warning; an audit
event records the change without storing address or message contents. The
warning remains on that delivery across later attempts. This detects changes
that commit before result recording, not every possible race. If the process
stops after claiming a send, the result can remain `sending` and this warning
may not be written; manual provider reconciliation remains necessary.

This is an unfinished local integration. OAuth credentials can be authorized on
Windows, and provider calls and a durable delivery outbox are covered by tests
with fake Google responses. An explicitly enabled Windows host can configure a
live dispatcher using the current Windows user's credentials. A private synthetic
Calendar event was created and removed with the service adapter on 30 October
2026. A subsequent synthetic private event without attendees was created and
removed through the local UI and Google Calendar; Google reported it cancelled.

### Live application outbox and Calendar reconciliation (2026-12-03)

The application's durable Gmail outbox was exercised with a fictional candidate and a future interview in an isolated temporary database. HR reviewed the exact proposal and prepared the draft before sending. Google accepted the message and returned a provider message ID. Inbox receipt could not be verified. The test used the user's own previously approved test mailbox; no candidate or teammate was contacted.

Two isolated application-level attempts used private, attendee-free events for synthetic future interviews. The first creation was recorded as `uncertain`; lookup by its unique event ID returned 404, so there was no provider event to remove. In the second run, Google accepted the create request, the app's `calendar-removal` route returned `removed`, and the local interview was then cancelled successfully. The removal route must run while the local interview is still scheduled; only after it returns `removed` can HR cancel locally. The route's conditional delete checks the credential binding, event version, private visibility, timestamp, no-attendee state, and unique marker. No attendee or applicant data was involved.

The live app-level Calendar create, removal, and local-cancellation sequence now has one confirmed synthetic exercise. The uncertain first attempt shows that ambiguous provider outcomes remain possible and need continued recovery checks. Inbox receipt and Gmail interruption/recovery remain unverified; this single Calendar run does not establish reliable delivery or production readiness.

### Live authorization check (2026-12-01)

The saved Calendar and Gmail refresh tokens returned `invalid_grant`. Both
services were reauthorized for the same previously approved scopes; no scopes
were added. A new private Calendar event was confirmed by Google and removed
immediately. The Gmail API accepted one clearly labeled smoke-test message
addressed to the mailbox selected in OAuth consent. It contained no candidate or
team data and was not an interview invitation. The connected Gmail review tool
is signed into a different mailbox, so inbox receipt could not be independently
checked. This verifies provider acceptance for the local Gmail send scope, not
receipt, the application's interview outbox/dispatcher flow, or candidate
delivery. No candidate or teammate was emailed.

The app requests only `gmail.send`; that scope cannot inspect inbox messages.
Verifying receipt through the app would require a separate, explicitly approved
read scope and the correct mailbox. A Gmail connector signed into a different
mailbox is not evidence of receipt for the test recipient.

The backend has an experimental, explicit Calendar removal API for newly
confirmed deliveries with saved event version and credential binding. HR must
remove a confirmed provider event while the local interview is still scheduled;
only a `removed` response unblocks a separate local cancellation. The route checks
the original identity, private event marker, content, and version before a
conditional delete; failures and lost results block local cancellation. An old
unbound delivery, an interrupted or ambiguous send, and an ambiguous deletion
remain unresolved. Removing an event does not itself cancel the local interview
or notify a recipient.

HR can explicitly reprepare a definitely rejected delivery as a new local draft;
the rejected attempt remains recorded, and sending or correcting the new draft
requires its current generation. Repreparing does not contact Google. Interrupted
or ambiguous delivery still needs external reconciliation. For an interview with
a confirmed earlier email, HR can separately preview and explicitly approve a
cancellation notice to the same recipient after local cancellation. The app
cannot verify that the currently authorized Gmail account sent the earlier
confirmation; HR must check. An interrupted or uncertain attempt requires HR
to verify Gmail and attest the outcome before another attempt. This attestation
is not provider proof; all processes using the local SQLite database must share
its canonical cancellation-notice lock file. No cancellation notice is sent
automatically, and the cancellation email has not been tested live. Never retry an ambiguous Gmail send
automatically: the first attempt may have succeeded. Google may send some
notifications even when an event write requests `sendUpdates=none`.

For opt-in host configuration, `app.google_dispatch.prepare_dispatch`
and `app.google_dispatch.prepare_calendar_removal` return request-local actions
bound to a fingerprint derived from the client ID and refresh token. Changing
credentials causes old events to fail closed; it does not prove the Google
account changed. Both factories are dormant unless the Windows host opts in. The
`POST /api/google/deliveries/{id}/calendar-removal` endpoint requires HR access
and explicit confirmation while the local interview is still scheduled. After
it returns `removed`, HR can separately cancel the local interview.

## Preparing a test account

The account owner needs a Google Cloud project with Google Calendar API and
Gmail API enabled, an OAuth consent configuration, and an OAuth client of type
Desktop app. Add the intended Google account as a test user if the consent
configuration requires it. Download its client JSON to a private local location
outside the repository; do not paste the file contents into chat or commit it.
The app's OAuth client is separate from any connected Gmail or Calendar integration.

With the project's Windows Python environment and optional Google dependencies
installed, the following commands initiate separate consent flows, each for one
service, and store the resulting refresh credential in the current Windows
user's Credential Manager. Substitute the path without exposing the file:

```powershell
cd backend
uv sync --all-extras
uv run python -m app.google_auth calendar --client-file "C:\private\client.json"
uv run python -m app.google_auth gmail --client-file "C:\private\client.json"
```

The user must finish each consent in their browser. Granting consent alone does
not enable the app's live dispatcher. Start `start-demo.ps1 -Google` from the
repository root to enable it on the Windows host; normal startup and Docker
remain disabled. Explicit HR actions may create events or send messages when
the provider is enabled. The credentials are shared by the local
application, not per HR user, and are unavailable to the Linux Docker container;
do not use the demo account system or this integration as production access
control. Revoke access through the Google account if the connection is no longer
needed. The local demonstration is not a production deployment.
