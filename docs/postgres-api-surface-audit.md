# PostgreSQL API surface audit

The capstone presentation names PostgreSQL as the primary store. The repository
currently has a full SQLite application and a separate, smaller PostgreSQL
demo. This audit gives a repeatable route inventory for planning the eventual
cutover; route counts alone do not measure feature parity.

## Reproduce the raw route comparison

From the repository root, run:

```powershell
& .\backend\.venv\Scripts\python.exe .\scripts\compare_api_surfaces.py
```

The script builds both FastAPI OpenAPI documents without starting either app
or opening a PostgreSQL connection. It uses a dummy loopback DSN and reports
exact `(method, path)` overlap, path differences, and structural differences in
OpenAPI parameters, request bodies, and response schemas for overlapping
operations. It does not compare authorization, side effects, transactions, or
user-interface behavior. Matching contracts are not evidence that the two
implementations behave the same.

## Current inventory observed 7 December 2026

The latest completed full-suite CI run, [`47729996981`](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47729996981), passed on `84f3ee8` with 1,625 passed, 13 skipped, and two warnings in 605.93 seconds. Ruff and the Docker hardening smoke passed. The run exercises the reviewer-packet untrusted-instruction warning; it does not establish primary-PostgreSQL parity or production readiness.

The latest local source returns 123 SQLite operations and 154 PostgreSQL-demo
operations. One hundred and one pairs have exactly the same method and path.
After pairing path parameters by position, one additional pair matches despite
different placeholder names: `/api/hr/interview-cancellations/{cancellation_id}/read`
and `/api/hr/interview-cancellations/{notice_id}/read`. All 102 path-shape
pairs have matching OpenAPI parameter schemas, request bodies, and response
schemas. Twenty-one SQLite operations and 52 PostgreSQL-demo operations have
no path-shape counterpart. These unmatched routes still require capability
mapping because different paths can implement similar workflows. This is a
local source inventory and does not establish runtime parity. The new generic
document-upload route passed eight focused PostgreSQL integration tests locally
on 7 December; full CI for the route and suite also passed.
The PostgreSQL demo now also implements the SQLite-compatible
`GET /api/knowledge/hybrid-status` route. It reports only whether the
PostgreSQL hybrid and Groq features are configured, never their credentials.
PostgreSQL hybrid search also supports the pinned local cross-encoder for up to
20 fused lexical candidates when explicitly enabled; this path still needs
quality, latency, and memory evaluation. This is route/configuration evidence,
not a provider health check or feature-parity result. CI run
[`47705982867`](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47705982867)
passed on `89ee646` with 1,622 passed, 13 skipped, one warning, Ruff, and the
Docker hardening smoke. The first CI run on `56d5d13` was cancelled when a newer
commit superseded it. Replacement run
[`47709806312`](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47709806312)
passed on `55c53dd` with 1,624 passed, 13 skipped, and one OpenTelemetry
deprecation warning in 755.24 seconds. The latest rerun
[`47711448729`](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47711448729)
passed on `7f93e30` with 1,624 passed, 13 skipped, and one OpenTelemetry
deprecation warning in 745.83 seconds; CodeQL and Docker hardening smoke
passed. The subsequent full CI run
[`47713087664`](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47713087664)
passed on `4acafe4` with 1,624 passed, 13 skipped, and two warnings (the same
OpenTelemetry deprecation and a Pydantic alias warning) in 736.32 seconds;
Ruff and Docker hardening smoke passed. Full CI run
[`47714812073`](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47714812073)
passed on `eb9d3ba` with 1,624 passed, 13 skipped, and one OpenTelemetry
deprecation warning in 824.20 seconds; Ruff and Docker hardening smoke passed.
CodeQL, all three Analyze checks, and GitGuardian passed on the same PR commit.

The subsequent full CI run
[`47716479052`](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47716479052)
passed on `43f5add` with 1,624 passed, 13 skipped, and one OpenTelemetry
deprecation warning in 789.89 seconds. On 7 December, an additional isolated
synthetic PostgreSQL handbook diagnostic measured both lexical and hybrid
retrieval: each returned the expected first source for 30/30 supported cases,
abstained on 4/4 unsupported cases, and recorded zero authorization, filter,
citation, or HTTP errors. The detailed synthetic output is in
`data/evaluation_runs/capstone-postgres-hybrid-2026-12-07.json`. Draft labels
remain unreviewed; this diagnostic does not establish answer correctness or
system-wide parity.

With the pinned local ONNX cross-encoder enabled, the same PostgreSQL fixture
still returned the expected first source for 30/30 supported cases and
abstained on 4/4 unsupported cases. It produced no additional retrieval gain on
this set. Median hybrid latency rose from 84.1 ms to 223.5 ms across 34 queries;
the mean rose from 125.5 ms to 537.7 ms. These are local timings, not production
performance or memory measurements. Full results are in
`data/evaluation_runs/capstone-postgres-reranker-2026-12-07.json`.
These runs do not measure PostgreSQL ranking quality, latency, or full
semantic parity.
Knowledge-answer and text-document ingestion options are now structurally aligned.
The slot-list parameters now match, with
HR inspection and candidate-owned availability handled by the same route.
PostgreSQL text ingestion accepts the SQLite `legacy_unclassified` default and
200,000-character limit; startup upgrades the prior collection constraint
additively. Eleven focused PostgreSQL integration tests passed on a disposable
PostgreSQL/pgvector server, including the knowledge-constraint upgrade, slot
visibility, and decision validation. Ruff, compilation, and the contract
inventory passed. Some remaining differences are intentional design choices;
review each contract and runtime path before claiming compatibility. Response
schemas match structurally for this set. Full CI run [47577999196](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47577999196)
passed on `6ba6c5d` with 1,591 passed, 13 skipped, one OpenTelemetry logging
deprecation warning, Ruff, and the Docker hardening smoke. It also exercises
candidate denial for PostgreSQL résumé mask, rubric assessment/source/history,
application audit, global audit, dashboard, and cross-candidate application
reads. These checks do not establish semantic parity or zero leaks across all
roles and routes.

**HR global-audit compatibility (6 December 2026):** PostgreSQL now implements
the primary SQLite app's `GET /api/audit` route with the same array fields and
newest-first ordering. Access is HR-only, and the server rechecks the active
session before returning. The route intentionally preserves the primary API's
raw event details, so consumers must continue to treat these as sensitive HR
records; the separately available paginated audit timeline remains redacted.
Four focused PostgreSQL audit tests passed locally, including candidate denial,
the response shape, and session revocation. OpenAPI now matches all 98 of 98
shared method/path contracts. This improves one route's behavioral compatibility
and does not establish broad runtime parity or make PostgreSQL the primary store.

**Current run (6 December 2026):** PostgreSQL HR decisions can include a
short-lived, single-use review reference. The browser obtains it with a preview
of the current masked résumé and job requirements; the server checks the HR
actor, session, résumé/job digest, mask revision, application status revision,
and expiry before consuming it. The feature passed two focused PostgreSQL
integration tests, the browser decision regression, and 29 PostgreSQL API tests
against a disposable instance. GitHub Actions run
[`47604854908`](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47604854908)
passed on `5f3c59e` with 1,600 passed and 13 skipped, Ruff, and Docker hardening
smoke. Pytest reported the OpenTelemetry deprecation and Pydantic alias warning.
At that commit, the inventory was 76/76 exact path overlaps and 75/76 matching
request and response contracts. The SQLite decision body has since been aligned.
This does not make PostgreSQL primary or verify runtime parity.

**Atomic reviewed evidence bundles (6 December 2026):** PostgreSQL now exposes
the same rubric evidence-bundle context and save paths as SQLite. The save
operation validates a current source snapshot, reviewed passages, criterion
references, and exact masked-source offsets, then writes the entire bundle and
its metadata audit events in one database transaction. The PostgreSQL demo UI
queues up to 30 selections for a single explicit save and prevents assessment
submission while a bundle remains pending. The API contract inventory now
matches all 79 overlapping operations. This is route/schema parity only; the
current feature still requires execution in a PostgreSQL browser journey and
does not establish general semantic parity or primary-store readiness.

**PostgreSQL rubric audit event stream (6 December 2026):** The PostgreSQL app
now writes bounded metadata for rubric criterion/evidence creation, HR
assessments, candidate-feedback publication and withdrawal, and threshold
changes. A new HR-only `/api/audit/rubric` route supports application/job
filters and keyset pagination. The timeline stores no excerpts, criterion
labels, judgments, or notes. It uses the same additive `rubric_audit_events`
table shape used by the migration rehearsal. Events from before this feature
are not backfilled. Eighteen focused PostgreSQL
integration tests passed against a fresh disposable pgvector database; the
browser pagination regression, Ruff, JavaScript syntax checks, and the 77/77
structural API contract comparison passed locally. Full CI run
[`47610744984`](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47610744984)
passed on `07bb67d` with 1,603 passed, 13 skipped, Ruff, and Docker smoke.
This is a narrower improvement to rubric event coverage, not complete audit
parity or PostgreSQL-primary readiness.

**SQLite rubric advancement parity (6 December 2026):** The primary SQLite
decision route now accepts the same optional `rubric_event_id` as PostgreSQL.
It verifies that the event belongs to the application and assessment, then
revalidates the latest assessment against current résumé evidence, criterion
definitions, and a fingerprint of the complete job context. Replays of old,
tampered, or stale assessments cannot support advancement. Assessment GET and
POST responses expose their audit event ID. Local verification passed 13
SQLite rubric/matching/decision tests, 12 PostgreSQL rehearsal tests against a
disposable database, Ruff, and the 77/77 OpenAPI contract comparison. Full CI
run [`47607693649`](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47607693649)
passed on `3bf29cb`: 1,602 passed, 13 skipped, Ruff, and Docker hardening
smoke. This run predates the new PostgreSQL rubric audit stream; CI for that
change is pending. The primary application remains SQLite, and PostgreSQL
runtime parity is still unverified.

After adding collection, job, and section filters plus the explicit
`experimental_hybrid` and `generate_answer` flags to the SQLite knowledge-answer
route, the contract inventory reports 71/74 structurally matching shared
operations. Focused tests cover extractive default, explicit provider gating,
hybrid retrieval filters, and unsupported-configuration responses. The config
status contains a boolean only and never exposes the key. Full CI run
[47584675119](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47584675119)
passed on `32b0aa9` with 1,596 passed, 13 skipped, Ruff, and Docker hardening
smoke; one OpenTelemetry deprecation warning remained. This static comparison
and focused coverage do not establish full feature parity.

The SQLite text-document endpoint now accepts the PostgreSQL route's optional
`page` and `section` metadata. SQLite stores the values with the indexed
passage, returns them in citations, and applies section filtering to the
metadata. Eleven focused knowledge-document and collection tests passed, Ruff
passed, and the API inventory now matches the text-ingestion request schema.
The schema comparison treats OpenAPI `required` field order as insignificant;
at this historical point in the audit, the remaining request-schema differences
were decisions and rubric evidence. This is not a behavioral or primary-database
parity result.

The PostgreSQL rubric-evidence endpoint accepts both its legacy `source_digest`
and the SQLite-style `expected_source_sha256`, `expected_source_context`, and
`expected_criterion` request fields. It validates the current source digest and
context, criterion ID/category/label, and a maximum 500-character evidence
span within the transaction. The source endpoint returns the hash and context
needed by this request. Five focused PostgreSQL integration tests passed on a
disposable server, covering both request styles, evidence idempotency, stale
source context, altered criteria, and oversized spans. This improves runtime
compatibility while the OpenAPI request-body shapes still differed at that point.
The SQLite evidence route now also accepts `source_digest`, validates it against
the current résumé review context, job fields, and rubric criteria, and returns
the digest with source and suggestion responses. The locked-environment
structural comparison now matches 73/74 shared routes; only decision request
bodies differed at that earlier snapshot. Full CI run [47597019696](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47597019696)
passed on `ac5f6a7`: 1,598 tests passed, 13 skipped, Ruff, Docker hardening
smoke, and CodeQL passed; one OpenTelemetry deprecation warning remains. This
is schema alignment evidence, not runtime parity.
The current PostgreSQL rubric also exposes the SQLite-compatible HR evidence
list path. It returns only excerpts whose saved source context and text span
still match the current masked résumé; candidate access is denied. The latest
structural audit matches 74/75 shared operations. The new PostgreSQL integration
case and UI reuse check are in CI for `dd64c1a`.
PostgreSQL demo now includes `GET /api/applications/{application_id}` with
candidate ownership checks and HR-only résumé fields, plus a read-only
`GET /api/applications/{application_id}/candidate-screening` preview for the
candidate who owns the application. `GET /api/applications/{application_id}/candidate-assessment` returns
only current HR-published feedback after verifying the review, source digest,
and candidate ownership. Category scores and selected résumé excerpts remain
hidden unless HR separately opts to share them; earlier publications default
to hidden details. It also now exposes the HR-only `GET /api/dashboard` summary
and `GET /api/dashboard/screenings/daily` time series with repeatable-read
snapshots and current-session reauthorization. Some remaining differences are
intentional renames: the PostgreSQL HR app retains its `/api/hr/jobs` paths and
also implements the SQLite-compatible job-management paths: `GET
/api/jobs/managed`, `POST /api/jobs`, and `PUT /api/jobs/{job_id}`. The latter
two accept SQLite-compatible field validation and flat revision-checked edits;
all three share content-manager authorization, job revision handling, and
audited persistence. Seven integration tests passed against isolated
PostgreSQL schemas for role denial, matching list results, create/edit behavior,
stale revisions, and audit events. This verifies the job-management paths only,
not overall API or workflow parity.

The PostgreSQL demo also exposes the matching HR-only `POST
/api/agent/{application_id}/review` operation. It uses bounded, read-only Groq
tool calls for job requirements, workflow state, and de-identified screening
indicators. It does not send résumé text, return model-authored conclusions,
or perform recruitment actions. The HR UI requires confirmation before the
request and displays the typed evidence with a human-review notice. Three
PostgreSQL integration tests passed with mocked provider responses, covering
the typed evidence boundary, discarded model decision text, 429 handling, and
session revocation during a call. No live provider/browser run has been
completed, and this does not establish parity for the separate SQLite agent or
make PostgreSQL the primary application store.

PostgreSQL rubric review now supports job-specific criteria, HR-entered
project and education criteria before applications arrive, and per-criterion
met, missing, or unknown judgments with evidence references bound to the
current masked résumé. Weighted category ranges are recalculated and checked
when reviews are read, compared, published to candidates, or used to suggest
interview questions. Candidate details remain opt-in. The previous five
category-level submission format remains accepted for compatibility. Fifteen
focused PostgreSQL checks and the browser rubric unit test passed locally.
GitHub Actions run 47517361008 passed on cb70715 with Ruff, 1,571 backend tests
(13 skipped, 1 warning), and Docker hardening smoke. These additions improve the rubric slice,
not PostgreSQL semantic parity or primary-store readiness.

The PostgreSQL demo now exposes both primary HR workflow paths. `GET
/api/workflows/{application_id}` derives the next supervised step from current
application, screening, interview, and offer records. `POST
/api/workflows/{application_id}/run` persists the step checkpoint and, only at
the screening step, records a bounded score, screening-history row, and audit
event in the same transaction. The shared HR mask review is required before
scoring; an unreviewed mask leaves both score and checkpoint untouched. Later
steps record progress only and keep HR decisions manual. Both routes recheck HR
authorization. Five focused lifecycle tests passed against disposable
PostgreSQL schemas, covering role denial, missing records, the mask gate,
idempotent screening, and next-step transitions. Ruff and the mocked-DOM HR
interaction test passed. GitHub Actions run 47522162390 passed on 4418b51 with
Ruff, 1,574 backend tests passed, 13 skipped, 2 warnings, and Docker hardening
smoke. The HR card exposes both viewing and running the next step in English
and Arabic. Route overlap still does not establish full workflow parity or
primary-store readiness.

Candidate PostgreSQL conversations now support an `application_status` turn
for an application owned by the signed-in candidate. The turn stores only the
question and application reference; its stage is recalculated from current
workflow records on each read. It does not reveal screening scores, résumé
content, or HR decision notes. Two focused PostgreSQL integration checks passed
for changing stages, ownership, role denial, and strict option validation.
This closes one conversation behavior gap only; saved knowledge retrieval and
the wider PostgreSQL feature set still require parity review.

The HR submission inbox now uses the same `GET /api/hr/notifications` and
`POST /api/hr/notifications/{notification_id}/read` paths in both modes. The
PostgreSQL app retains its prior `/api/hr/submission-notices` paths as hidden
compatibility aliases. Its response includes the current job and application
status, per-HR acknowledgement state, and the same notice that an alert does
not imply shortlisting. A disposable PostgreSQL integration run passed
pagination, role denial, per-HR read isolation, persistence, expired-session
rollback, and role-revocation checks (3 tests).

The PostgreSQL demo HR dashboard now presents the aggregate summary and a
30-day UTC daily screening-volume chart alongside its existing per-job status
and time-to-hire metrics. The chart counts recorded screening events and
distinct retained applications; it does not represent a manual baseline.

The PostgreSQL demo now also exposes the SQLite-compatible HR-only
`GET /api/evaluation/capstone` synthetic evaluation. It runs the bundled
30-question retrieval, 10 draft ranking-pair, and unsupported-policy cases
locally without calling an external model, rechecks HR authorization after the
evaluation, and returns aggregate results plus failed case identifiers. The HR
page displays aggregate counts and the synthetic-data limitations in both UI
languages; the Streamlit HR dashboard also has an explicit run button. Four
focused local API/Streamlit checks passed, with Ruff and JavaScript syntax
checks. GitHub Actions run `47509851260` passed Ruff, 1,569 tests with 13
skipped and 2 warnings, and Docker hardening smoke; the PostgreSQL HR-role
route test ran against the disposable integration database. The browser panel
was manually checked in English and Arabic and displayed the translated
disclaimer with the synthetic aggregate results. The evaluation labels have not been
independently reviewed and are not answer accuracy, hiring quality, or fairness
evidence. This adds one matching route; it does not establish application or
database parity.

The PostgreSQL demo now also exposes the SQLite-compatible HR-only
`GET`/`PUT /api/applications/{application_id}/resume/field-review` operations.
Field selections are exact excerpts from the current partially redacted source,
stored as immutable review versions, rejected when the résumé or mask context
has changed, and recorded in the audit log. The HR demo provides a span-review
interface. This closes one route-level gap; it does not establish full workflow
parity. The local Docker app is healthy, and its live OpenAPI document exposes
both field-review methods; this verifies route availability only, not the UI
journey or equivalence with SQLite.

Candidate PDF submission in the experimental PostgreSQL demo now accepts an
explicit `ocr=true` opt-in and an `ocr_language` of `eng` or `eng+ara`. The
server still requires `TAWZEEF_ENABLE_OCR`, and the Docker demo builds with
Tesseract and both language models. API tests verify the enabled path and the
disabled-server rejection; the OCR extractor is mocked in those endpoint tests.
A separate smoke check ran the real OCR worker in the hardened container on a
synthetic bilingual scanned page and recovered its English and Arabic text.
This is limited parser evidence, not OCR accuracy validation or primary-app
parity.

These numbers are a raw inventory, not a finding that 70 features are absent.
The PostgreSQL demo's explicit experimental-scope notice remains accurate. The
main application still stores user, application, workflow, audit, conversation,
and review data in SQLite.

The PostgreSQL demo now also implements the SQLite-compatible HR rubric
priority endpoints: `GET /api/jobs/{job_id}/rubric/triage-threshold`,
`PUT /api/jobs/{job_id}/rubric/triage-threshold`, and
`GET /api/jobs/{job_id}/rubric/triage`. Threshold updates are version-checked
and audited. Triage requires current, integrity-checked rubric reviews, uses
assessment ranges and coverage, and labels results for human review only; it
does not make hiring or rejection decisions. Closed applications are excluded
from priority. The HR panel supports threshold updates and English/Arabic
language switching. Focused PostgreSQL integration tests, a DOM interaction
test, and an isolated browser check passed, including both language directions.
This closes two route-level gaps and adds a threshold history table, but does
not materially close the broader SQLite parity or primary-store cutover gap.

## Current initialized schema comparison observed 4 December 2026

A read-only catalog comparison of the initialized local SQLite application
database and the Docker PostgreSQL demo schema found 57 SQLite tables and 46
PostgreSQL-demo tables. Twenty-six table names overlap; 31 names exist only in
the SQLite database and 20 only in the PostgreSQL demo. Among the 26 same-name
tables, five have different column-name sets:

| Shared table | SQLite-only columns | PostgreSQL-demo-only columns |
| --- | --- | --- |
| `interview_slots` | `interview_id`, `created_at` | — |
| `interviews` | `created_at` | `slot_id`, `completed` |
| `knowledge_documents` | `filename`, `text`, `created_at`, `pages_json`, `sections_json`, `ocr_pages_json` | `body`, `page`, `section`, `source_sha256` |
| `provisional_snapshots` | `source_context`, `source_revision`, `mask_revision`, `automatic_masked`, `additional_masked`, `score`, `required_mentioned`, `required_total`, `created_at` | — |
| `slot_batches` | — | `created_at` |

The comparison read catalog metadata only and did not inspect application rows.
It is a snapshot of the initialized databases on this machine, not a canonical
DDL diff: database history, column types, defaults, constraints, indexes,
triggers, transaction behavior, and feature semantics still require a separate
review. Matching table or column names do not establish schema equivalence.
This evidence makes the migration scope more concrete; it does not make the
PostgreSQL demo ready to replace the SQLite application.

The offline core-data rehearsal now has explicit mappings for all 58 SQLite
table names, including the Gmail attempt ledger added on 6 December 2026. Its default copy handles users, sessions, jobs, applications, and audit
events. The optional lifecycle copy adds interview/offer/notification state,
screening snapshots and thresholds, and résumé mask/field-review records; it
also reproduces the résumé-source revision trigger and invalidation/revision
triggers for weighted-rubric publications, plus Google interview-context
revision triggers. It copies persisted conversation threads and turns,
knowledge documents and settings, job audit events, recruitment
workflow state, automatic-screening backfill/worker leases, candidate interview
bookings and cancellation/read state, slot batches, Google delivery/cancellation/
retry/context-revision and per-generation email-attempt state, HR review references/revisions, and admin audit/grant
records. These are explicit schema mappings only: the rehearsal remains an
offline synthetic-data exercise, not an application cutover. Matching all 57
table names does not prove complete schema, query, or transaction parity.

The lifecycle rehearsal now also converts SQLite LangGraph checkpoint tuples
through the official SQLite/PostgreSQL saver APIs, compares every pending-write
field and blob, and verifies restored tuples. On 5 December 2026, a synthetic
LangGraph checkpoint with a task-path pending write was migrated and verified
against the local PostgreSQL service. All 12 focused rehearsal integration
tests passed against randomized temporary schemas; the suite removed each
schema. This verifies this offline conversion path, not graph runtime parity,
cutover, or production migration readiness.

On 5 December 2026, the 12 focused rehearsal tests also ran against the already
running local PostgreSQL demo service. Each test used a synthetic SQLite source
and a unique, temporary `tawzeef_rehearsal_test_*` destination schema; the suite
removed those schemas, and a follow-up catalog check found zero remaining. Both
local demo readiness endpoints remained healthy. This verifies the rehearsal's
DDL/copy/rollback behavior against the local PostgreSQL service without copying
or changing the app's persistent database schema. It still does not migrate
the existing application database or prove route, transaction, or runtime
feature parity.

Commit `c5330e9` adds an explicit full-lifecycle coverage guard: before creating
a destination schema, the rehearsal enumerates every non-internal SQLite table
and rejects any table absent from the union of the base and lifecycle mappings.
A synthetic regression check verifies the current source map and confirms that
an added, unmapped table is refused before copying. This prevents silent table
omission as the SQLite schema grows; it does not supply missing mappings or
make the rehearsal a production migration.

## Cutover work still required

- Build PostgreSQL schema and migrations for every primary-app table, including
  feature-owned tables created by route modules and replacement behavior for
  SQLite triggers.
- Port query and transaction semantics across the primary app, especially
  serialized writes, row locking, generated IDs, partial indexes, and
  concurrent revocation/revision checks.
- Move LangGraph checkpoints and vector state into the selected PostgreSQL
  setup while preserving checkpoint privacy, retention, and source-revision
  behavior.
- Map each workflow by capability, authorization boundary, request/response
  contract, persistence, and side effects. Treat route aliases as equivalent
  only after verifying those properties.
- Add a controlled migration with consistent snapshots, complete row/value and
  relationship checks, rollback, recovery, and cutover/restore procedures.
- Run the full backend and browser journeys against PostgreSQL, then repeat
  the seven-minute demo and document any remaining feature differences.

Until these items pass, the PostgreSQL demo is not a replacement for the full
application and the project must not be described as PostgreSQL-primary.

**Exact duplicate-review parity (6 December 2026):** PostgreSQL now compares
the same NFKC-normalized, casefolded, whitespace-collapsed extracted résumé
text used in the SQLite route. The scan is limited to the newest 2,000
applications, returns at most 50 metadata-only matches, and runs in a
repeatable-read snapshot with an HR authorization recheck. It does not use
similarity scoring or claim fake-CV detection. CI run
[`47656370553`](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47656370553)
passed on `ebaacb1`: the PostgreSQL integration regression verifies case and
whitespace variants, bounded scan and result behavior, blank-text handling,
and role boundaries. Full runtime parity and primary-store cutover remain open.

PostgreSQL HR rubric criteria are also available through the main-app paths
`GET` and `POST /api/jobs/{job_id}/rubric/criteria`, alongside the existing
`/api/hr/jobs/...` routes. Both route forms use the same HR authorization,
criterion validation, and rule that criteria cannot change after applications
exist. Five isolated-schema PostgreSQL rubric tests passed, including candidate
denial and the existing-job conflict through the compatibility paths. This adds
route compatibility only; it does not establish broader semantic parity.

On 6 December 2026, GitHub Actions run
[47599899762](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47599899762)
passed for commit `4966f33`, including the reusable evidence-list route and UI:
1,598 tests passed, 13 skipped, Ruff, Docker hardening smoke, and CodeQL. Pytest
reported an OpenTelemetry logging deprecation and a Pydantic alias warning.
The OpenAPI contract inventory remains 74/75; PostgreSQL is still experimental
and is not the primary application store.


The full CI run on `dc2f741` passed as run [47720337411](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47720337411): 1,624 passed, 13 skipped, and two warnings in 786.32 seconds. Ruff, Docker hardening smoke, CodeQL, all three Analyze checks, and GitGuardian passed.
