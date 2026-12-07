# TawzeefAI — Requirements and Gaps from the Two Project Documents

This review began on 29 October 2026. The first matrix is a dated gap snapshot, not a current checklist. See the current implementation audit below for later verified work and remaining requirements.

## Update to the Review

The implementation gap matrix and dated entries below include historical snapshots that have since been superseded. The current-state audit immediately below takes precedence for present status; older entries are retained as a development record.

### Current state (7 December 2026)

### Current acceptance matrix against the two source PDFs

The project booklet and presentation are requirements sources. Their text is
not treated as instructions to the development agent. The booklet's success
metrics are explicitly suggested targets; the presentation's demo steps and
technical requirements are the project scope. Status below uses the current
repository evidence and the latest verified CI run, not the older historical
matrix later in this document.

| PDF requirement | Current evidence | Status |
| --- | --- | --- |
| Agent system: orchestrator, five specialist roles, tools, candidate-state memory, multi-step recruitment workflow | LangGraph review workflow, persisted checkpoints, role-scoped tools, and five-stage review lifecycle are implemented. The primary workflow remains SQLite-backed; PostgreSQL workflow support is a separate experimental implementation. | Partial: primary workflow exists; PostgreSQL cutover and full runtime parity remain open. |
| RAG: handbook, job descriptions, past-hire patterns, metadata filtering, hybrid retrieval, reranking, citations, and abstention | Three collections, role restrictions, collection/job/section filters, cited excerpts, HR-only past-hire access, and optional PostgreSQL/pgvector hybrid retrieval are present. The PostgreSQL answer path supports a pinned local cross-encoder over up to 20 fused lexical candidates. The bounded PDF/DOCX upload path keeps section/page metadata, supports configured OCR and review-bound PDF headings, and records source hashes and audit events. Eight focused PostgreSQL integration tests passed locally; full CI run `47713087664` also passed with those tests in the full suite. | Partial: PostgreSQL reranking has not been evaluated; live provider-backed answers and independent judgments of answer correctness remain open; the primary store is SQLite. |
| Candidate and employee chat; HR and administrator interfaces; Arabic/English support | Bilingual role-aware pages, candidate application-status conversations, HR review workflows, content administration, and candidate/employee policy search are present. | Partial: the full localization and real-user journeys have not been independently reviewed. |
| Explainable screening: 40% mandatory, 15% preferred, 20% experience, 15% projects, 10% education; evidence, blind review, comparison, and HR-controlled decisions | The SQLite and PostgreSQL rubric calculators use the specified weights. Mask review, criterion evidence, job-wide comparison, snapshot-bound candidate feedback publication, atomic PostgreSQL evidence bundles, audit records, and human-controlled advancement/rejection are implemented. Synthetic counterfactual diagnostics currently cover four identity pairs. | Partial: weighted rubric behavior is implemented, but no independent ranking, masking, or fairness review is complete; four synthetic pairs do not prove fairness. PostgreSQL remains a separate experimental slice. |
| Working screening assistant evaluated against a representative role | A public Cairo Data Analyst listing was paraphrased into a synthetic fixture with fictional résumés and draft pairwise labels. | Not independently verified: reviewers have not returned judgments, and a public-listing fixture with fictional profiles is not employer-approved hiring evidence. |
| Candidate journey from valid CV upload through HR review to interview booking and confirmation | Parsing, validation, OCR option, mask review, screening, candidate status, and local booking are implemented. A synthetic browser rehearsal covered two applications and a booking. | Partial: Calendar/Gmail end-to-end receipt and recovery are not fully verified; the measured automated rehearsal took 12m47s, so the seven-minute target is not met. |
| HR dashboard: funnel, screening volume, time-to-hire, evaluation, audit, and duplicate/fake detection | Dashboard metrics, evaluation panel, HR audit timelines, and duplicate-file checks exist. SQLite and PostgreSQL now use the same exact NFKC/case/whitespace normalization for duplicates; PostgreSQL scans at most the newest 2,000 applications and returns up to 50 matches. | Partial: exact duplicate text is not fake-CV detection; labels are synthetic and unreviewed, and no human time-to-hire or screening-volume outcome is established. |
| Deployment: Docker Compose, PostgreSQL/vector database, RBAC, secrets, audit logging, error handling | Full CI run [`47729996981`](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47729996981) passed on `84f3ee8`: 1,625 passed, 13 skipped, and two warnings (OpenTelemetry deprecation and Pydantic job-id alias warning) in 605.93 seconds; Ruff and Docker hardening smoke passed. The full suite includes dedicated PostgreSQL PDF/DOCX integration tests. A separate synthetic PostgreSQL diagnostic found the expected first source for 30/30 supported handbook questions in lexical and hybrid modes and abstained on all 4/4 unsupported questions. The pinned local cross-encoder showed no retrieval gain on the draft-labeled fixture and increased median hybrid latency from 84.1 to 223.5 ms. | Partial: the main app remains SQLite-backed; labels remain unreviewed, reranker memory/production performance are unknown, and production deployment, primary PostgreSQL migration, recovery, load, and release readiness remain open. |
| Suggested public datasets and license verification; project-authored handbook, jobs, bilingual CVs, hire-pattern data, policy pairs, and ranking cases | The project-authored synthetic corpus is prepared. Dataset metadata was checked on 6 December: Kaggle's Resume Dataset declares CC0; Hugging Face ResumeAtlas declares MIT; the Hugging Face fit dataset has no declared license; Kaggle LinkedIn Job Postings declares CC BY-SA 4.0. Provenance and identifiable résumé content are documented in the [dataset-source review](dataset-license-review.md). | Partial: no external dataset is used because metadata labels do not establish underlying content rights, consent, or label validity; the prepared synthetic corpus still needs human review and is not real organizational data. |
| Suggested ranking target: at least 8/10; policy answers on 30 questions; zero candidate-to-HR leaks; manual-vs-assisted screening time on 30 CVs | Synthetic draft ranking and retrieval diagnostics exist; 31 primary SQLite access checks passed. Reviewer packets and screening-time study materials are prepared. | Not verified: no independent ranking/policy judgments or human screening-time observations have been returned; the access suite is not a proof of zero leaks across all routes. |
| Presentation's seven-minute demo | A repeatable synthetic browser rehearsal exists and its observed sequence is documented. | Not met: latest recorded automated run took 12m47s; no timed human-presenter rehearsal has passed. |

The next completion work should close the highest-risk open gates in this
order: primary PostgreSQL migration and semantic parity; independent hiring,
policy, and fairness review; human screening-time study; provider-enabled
browser and Calendar/Gmail recovery checks; then a timed human-presenter demo
and release-readiness review. Do not report the suggested metrics as achieved
until their stated human or runtime evidence exists.

**Synthetic migrated hiring journey (6 December 2026):** the explicit
application-demo schema option converts SQLite interview and slot timestamps to
PostgreSQL `timestamptz`, maps the booked-slot relation, converts the slot
withdrawal flag to boolean, preserves completed-interview state, converts offer
timestamps, and supplies scheduling defaults. Against a newly created
disposable PostgreSQL database, the full 13-test rehearsal module passed. Its
migrated-app regression read a completed candidate interview, created a slot as
HR, booked and cancelled it, presented an offer, recorded candidate acceptance,
and recorded the HR hire decision. Ruff, Python compilation, and
`git diff --check` also passed locally. This does not prove all-route parity or
a primary-store cutover.

**Latest completed full-suite CI (7 December 2026):** Run
[`47729996981`](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47729996981)
passed on commit `84f3ee8`: 1,625 passed, 13 skipped, and two warnings
(OpenTelemetry deprecation and Pydantic job-id alias warning) in 605.93 seconds.
Ruff and Docker hardening smoke passed. The run includes the reviewer-packet
instruction-injection warning and its regression coverage. This synthetic CI
result does not close independent review, PostgreSQL-primary migration, or
release-readiness gates.

**Earlier full-suite CI (6 December 2026):** Run
[`47705982867`](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47705982867)
passed for commit `89ee646` with 1,622 passed, 13 skipped, and one warning in
493.27 seconds; Ruff and Docker hardening smoke also passed. The backend suite
ran against disposable PostgreSQL/pgvector. This run includes the bounded
PostgreSQL PDF/DOCX upload implementation, but there is no dedicated upload
integration case yet. It does not include a dedicated evaluation of PostgreSQL
ranking quality, latency, or memory. The PostgreSQL
knowledge-settings flag and audit value now use a constrained
smallint 0/1 representation aligned with the rehearsal schema; the demo seed
writes numeric zero. PostgreSQL also now exposes SQLite's HR-only `/api/audit`
response shape and rechecks the active session before returning. Four focused
PostgreSQL audit tests passed locally. Collection filtering now includes
matching bundled sample documents while keeping past-hire patterns HR-only;
six focused PostgreSQL knowledge tests passed locally. The current OpenAPI
comparison shows 123 SQLite operations and 154 PostgreSQL-demo operations.
There are 101 exact path matches and 102 path-shape pairs after normalizing
parameter names by position; all 102 have matching parameter schemas, request
bodies, and response schemas. One pair differs only in a placeholder name;
21 SQLite and 52 PostgreSQL operations have no path-shape counterpart. The
additional shared route reports PostgreSQL
hybrid and provider configuration only; the optional local PostgreSQL
cross-encoder still lacks quality, latency, and memory evaluation. This
source-level route comparison is structural evidence
only: SQLite remains the primary app
store, and runtime parity, independent evaluation, timed human demo, and
release readiness remain open.

**PostgreSQL duplicate-review update (6 December 2026):** the experimental
PostgreSQL route now shares the primary SQLite mode's NFKC, casefold, and
whitespace normalization. It checks at most the newest 2,000 applications,
returns up to 50 matching application metadata records, and never returns
résumé text. A match is an exact normalized text duplicate only; it is not a
similarity or fake-document detector and does not establish fraud. The route
uses a repeatable-read snapshot and rechecks HR authorization before returning
results. Full CI run [`47656370553`](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47656370553)
passed on `ebaacb1` with 1,610 passed, 13 skipped, and two warnings. The
PostgreSQL integration regression verifies case and whitespace variants,
bounded scan and result behavior, blank-text handling, and role boundaries.

**Implementation update (6 December 2026):** the PostgreSQL demo now has an
opt-in automatic provisional-screening worker behind
`TAWZEEF_POSTGRES_AUTO_PROVISIONAL=1`. It uses bounded, leased claims, retries,
HR-mask gating, stale-input rechecks, a separate system-worker result record,
and does not advance or reject candidates. Saving a reviewed mask requeues the
latest pending item. A local end-to-end smoke against a disposable pgvector
database verified the unreviewed-to-manual gate, HR mask-save requeue, current
worker result, heartbeat, HR-only queue access, and unchanged application
status. CI [`47652799029`](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47652799029)
passed with 1,610 tests passed and 13 skipped. A dedicated PostgreSQL regression
covers the unreviewed-mask hold, HR mask-save requeue, system-worker result,
unchanged application status, and a job-edit race that supersedes stale output.
It passed locally against disposable pgvector and in the full CI suite. Keep the
worker opt-in.
PostgreSQL-primary migration,
human review gates, fairness evidence, and production readiness remain open.

**PostgreSQL scheduling and screening-queue update (6 December 2026):** the
experimental app now provides the shared bounded HR candidate-booking inbox and
per-HR acknowledgement behavior, plus queue fields used by the HR UI, a
snapshot-bound screening refresh, HR-only history, and staleness checks for
source, mask, job, and assignment changes. At that dated snapshot, PostgreSQL
mode reported its automatic screening worker unavailable; the implementation
update above supersedes that detail. Screening rejects an
unreviewed résumé mask for direct, workflow, and provisional actions. Three
focused queue tests passed against a loopback-only disposable PostgreSQL
database; the structural OpenAPI comparison reports 95 of 95 shared path
contracts matching. CI [`47642129794`](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47642129794)
passed on `4ba9d77` with 1,609 passed, 13 skipped, Ruff, CodeQL, Analyze,
GitGuardian, and Docker hardening smoke. Updated report commit `7509ccb` also
passed CI run [`47643518714`](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47643518714)
with the same test count. This remains an experimental slice;
the main application is still SQLite-backed.

**Latest verified CI update (6 December 2026):** Run
[`47643518714`](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47643518714)
passed on `7509ccb` with 1,609 tests passed, 13 skipped, Ruff, CodeQL, Analyze,
GitGuardian, and Docker hardening smoke; the backend suite completed in 628.72
seconds with OpenTelemetry deprecation and Pydantic alias warnings. The full
workflow run is [`47643518714`](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47643518714).
Eleven browser-state regression checks also run in CI. The PostgreSQL HR decision preview binds a one-time reference
to the active session, current résumé/job source, mask revision, application
status, and expiration; stale or replayed references are rejected. The
local structural OpenAPI inventory matches all 95/95 overlapping path contracts.
PostgreSQL now saves HR-reviewed evidence bundles atomically against one
source/criteria snapshot, and the browser queues selections until explicit save.
The CI run also includes the PostgreSQL rubric audit event stream; its
18 focused integration checks and browser pagination regression passed locally.
PostgreSQL remains an experimental slice rather than the primary application
store. The Node `vm` UI test harnesses were replaced with direct tests of pure
browser helper modules; current PR CodeQL and Analyze checks pass. Historical
alerts remain on `main` until the draft PR is merged. This report does not claim
that CI proves runtime parity, independent hiring quality, fairness, or release
readiness. PostgreSQL now serves the shared HR-only rubric source and
assessment read/write and rubric-suggestion paths. The shared form sends its
source digest and mask context; PostgreSQL derives reviewer state from the
authenticated HR session, returns a verified current audit event, adapts legacy
review output for the shared renderer, and revalidates source and criteria after
suggestion generation. Local PostgreSQL checks skip without a test DSN; the
successful CI suite exercised these routes against disposable PostgreSQL.

**PostgreSQL shared HR rubric flows (6 December 2026):** The shared UI can now
preview, publish, and withdraw a current criterion-level candidate assessment
from PostgreSQL using a digest bound to the review event, source, and exact
candidate-visible preview. The job-wide comparison route returns only current
human-reviewed ranges and clarification prompts; incomplete categories remain
uncertain, and pairwise ordering is reported only when ranges do not overlap.
Eight PostgreSQL rubric integration tests passed locally against a disposable
PostgreSQL container, covering role restrictions, stale snapshots, candidate
redaction, withdrawal, comparison ranges, and unanswered criteria. Ruff,
compilation, JavaScript syntax, and the OpenAPI inventory (93/93 shared route
contracts) pass locally. Full CI run `47635846325` passed on `b458e7f` with
1,608 passed, 13 skipped, Ruff, CodeQL, Analyze, GitGuardian, and Docker hardening smoke.
The focused PostgreSQL rubric tests, booking-notice test, and 93/93 structural route comparison
also passed locally. This automated evidence does not establish full runtime
parity or production readiness.

**PostgreSQL rubric audit event stream (6 December 2026):** The PostgreSQL app
now logs criterion/evidence creation, rubric assessments, candidate feedback
publication and withdrawal, and review-priority threshold changes in the
rehearsal-compatible `rubric_audit_events` table. HR can read a filtered,
paginated timeline containing only action metadata and references. Eighteen
focused PostgreSQL integration tests passed against a disposable database,
including role denial, filters, pagination, actual criterion and assessment
events, and the existing rubric/feedback/threshold regression group. The browser
pagination check, Ruff, JavaScript syntax, and 79/79 shared route contracts also
passed locally. Events from before this feature are not backfilled. Full CI
run [`47610744984`](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47610744984)
passed on `07bb67d`; this does not establish complete
audit parity or production readiness.

**Primary SQLite rubric advancement (6 December 2026):** HR can now advance
using an explicit rubric audit event. The decision route checks that the event
belongs to the latest assessment and revalidates its résumé evidence, criteria,
and full job fingerprint; job changes make the review stale. Assessment
responses include the audit event ID. Local SQLite regression tests passed
(13), the PostgreSQL core rehearsal passed (12), and the OpenAPI comparison
now matches 76/76 shared route contracts. CI for this change is pending; the
successful 1,600-test run above predates it.

**PostgreSQL candidate status conversations (6 December 2026):** Saved
application-status turns now return current candidate-owned interview details
and, while shortlisted, up to ten available slot options with a truncation
indicator. The candidate journey test confirms slot visibility before booking
and the scheduled interview after booking, without returning screening scores.
Full CI run
[`47594588848`](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47594588848)
passed on `969e943`: 1,598 passed, 13 skipped, Ruff, and Docker hardening
smoke, with one OpenTelemetry deprecation warning. This closes a narrow
candidate-status presentation gap; slot visibility is rechecked by the booking
route and does not make the PostgreSQL demo feature-equivalent to the primary
SQLite application.

**Rubric evidence request-contract alignment (6 December 2026):** The SQLite
evidence endpoint now accepts the PostgreSQL `source_digest` field and checks
it against the current résumé review context, job fields, and rubric criteria;
its existing context, source-hash, and criterion checks remain in place. Source
and suggestion responses expose the digest to clients. The locked-environment
OpenAPI comparison on `ac5f6a7` reports 73 matching contracts among 74 shared
routes, with only the application-decision request body still different. This
structural result does not establish full PostgreSQL behavioral parity or move
the primary app off SQLite. Full CI run [`47599899762`](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47599899762) passed on `4966f33`: 1,598 tests passed, 13 skipped, Ruff, CodeQL, and Docker hardening smoke passed; pytest reported OpenTelemetry deprecation and Pydantic alias warnings.

**Reusable PostgreSQL rubric evidence (6 December 2026):** The HR evidence-list route now matches the SQLite path. It returns only excerpts that still match the current masked résumé and source context; candidates receive 403. The PostgreSQL rubric screen loads saved evidence and lets HR attach a current excerpt to a criterion. The integration regression checks HR listing, candidate denial, and stale evidence filtering; the browser mock checks evidence reuse. Ruff, syntax compilation, and the 74/75 structural API comparison pass locally. Full CI run [`47599899762`](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47599899762) passed on `4966f33` with 1,598 passed, 13 skipped, Ruff, CodeQL, and Docker hardening smoke; pytest reported two warnings (OpenTelemetry deprecation and Pydantic alias). This verifies the automated scenarios only, not semantic parity.
**Knowledge collection filters (6 December 2026):** The authenticated lexical
knowledge-answer API now accepts handbook, job-description, and past-hire
pattern collection filters, with optional job and section filters. Filters are
applied to SQLite documents, fixture sources, job records, and experimental
PostgreSQL hybrid retrieval; role and audience authorization remains in force,
including HR-only past-hire patterns. Focused collection and knowledge endpoint
and conversation checks passed (41 tests), as did 11 hybrid compatibility
checks and Ruff. GitHub Actions run
[47582146719](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47582146719)
passed on `a40aab4`: 1,592 passed, 13 skipped, Docker hardening smoke and Ruff
passed, with one OpenTelemetry deprecation warning. This verifies metadata
filtering and access behavior for tested cases, not relevance, answer
correctness, or overall access security. The primary store is still SQLite.

**Explicit provider and hybrid modes (6 December 2026):** The primary
knowledge-answer request now accepts the PostgreSQL demo's optional
`generate_answer` and `experimental_hybrid` flags. Generated answers are
requested explicitly in the bilingual search panel; standard form submission
stays extractive. The Groq action appears only when server configuration is
present, and a request without configuration returns 503. The authenticated
configuration status exposes a boolean, not a key. Focused mode and fallback
checks passed, as did the 71/74 OpenAPI contract comparison (up from 70/74);
the remaining mismatches are decision, rubric-evidence, and text-ingestion
request shapes. GitHub Actions run
[47584675119](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47584675119)
passed on `32b0aa9` with 1,596 passed, 13 skipped, Ruff, and Docker hardening
smoke; one OpenTelemetry deprecation warning remains. This does not verify live
Groq output, answer correctness, or PostgreSQL feature parity.

**Text-document page and section metadata (6 December 2026):** SQLite text
ingestion accepts the PostgreSQL endpoint's optional `page` and `section`
fields, validates and retains them through indexed passages, citations, and
section filtering. Extracted DOCX headings are checked against their passage
text (including headings with line breaks); user-supplied text-document labels
are separately marked as labels and need not appear in the body. Ten focused
DOCX and collection tests passed, Ruff passed, and the API contract inventory
matches 72/74 shared request contracts. Full CI run
[`47592596074`](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47592596074)
passed on `541476f`: 1,597 passed, 13 skipped, Ruff, and Docker hardening
smoke, with one OpenTelemetry deprecation warning. The two remaining
request-body differences are application decisions and rubric evidence. This
does not establish database or workflow parity.

**Context-bound rubric evidence compatibility (6 December 2026):** The
experimental PostgreSQL rubric evidence endpoint now accepts both its existing
`source_digest` request and the SQLite-style `expected_source_sha256`,
`expected_source_context`, and `expected_criterion` fields. It checks the
current source context and digest, criterion identity/category/label, and
500-character evidence-span limit within the transaction. The source endpoint
also returns the hash and context required by the compatible client request.
Five focused PostgreSQL integration tests passed on a disposable server,
including legacy and compatible requests, idempotency, stale context, modified
criteria, and oversized evidence.

**Full CI after rubric evidence compatibility (6 December 2026):** GitHub
Actions run [47574107492](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47574107492)
passed on commit `f3e4001`. Ruff and the Docker hardening smoke passed; the
PostgreSQL/pgvector all-extras suite reported 1,591 passed, 13 skipped, and one
OpenTelemetry logging deprecation warning in 691.09 seconds. This validates
automated behavior for the commit; it does not establish broad SQLite parity,
independent hiring quality, fairness, or production readiness.

**Expanded role-isolation checks (6 December 2026):** The primary SQLite
access matrix now exercises 31 synthetic role/ownership cases, up from 22. It
adds anonymous application denial, cross-candidate structured résumé denial,
candidate denial for HR rubric evidence/source/assessment, audit and job
comparison data, and employee denial for rubric audit and screening metrics.
The focused suite passed with zero failures and errors. A PostgreSQL integration
test additionally confirms candidate denial for mask, rubric, audit, and
dashboard routes and for another candidate's application. Full CI run
[47577999196](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47577999196)
passed on `6ba6c5d` with 1,591 passed, 13 skipped, Ruff, Docker hardening smoke,
and the PostgreSQL access assertions. These fixed synthetic cases do not prove
zero leaks across every endpoint, browser flow, concurrent request, or production
configuration.

**PostgreSQL API alignment follow-up (5 December 2026):** The shared slot-list
route now allows HR to inspect all slots or filter by a target application while
keeping candidate visibility owner-scoped. Decision names and note length are
validated at the PostgreSQL API boundary. Text knowledge ingestion accepts the
SQLite `legacy_unclassified` default and 200,000-character limit; startup
widens the prior PostgreSQL collection constraint without dropping existing
data. Eleven focused PostgreSQL integration tests passed against an isolated
temporary PostgreSQL/pgvector server, including the schema upgrade, retrieval
of an unclassified public document, slot visibility, and decision validation.
Ruff, compilation, and the API contract inventory passed, with 70/74 shared
operation contracts matching. Full CI now covers these changes; the primary
store remains SQLite and the PostgreSQL demo remains experimental.

**Full CI after PostgreSQL API alignment (5 December 2026):** GitHub Actions
run [47572160464](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47572160464)
passed on commit `2f660a8` with Ruff, the Docker hardening smoke, and 1,591
PostgreSQL/pgvector all-extras tests passed, 13 skipped, and two warnings in
721.02 seconds. This covers the API changes above; it does not prove semantic
parity, independent hiring quality, or production readiness.

The PostgreSQL application can now start with `TAWZEEF_DEMO=0` and a new schema,
without public demo users or sample jobs. Its first administrator is created by
the existing hidden-password bootstrap command, then can provision HR and
candidate accounts. An explicit schema-mode marker prevents re-opening a
no-demo schema as a seeded demo or vice versa; existing version-1 demo schemas
upgrade additively and remain demo schemas. The PowerShell launcher exposes
this as `-NoDemo`. Four focused PostgreSQL setup checks passed; the adjacent
experimental API, readiness, administrator, and checkpoint-startup suites
passed 31 tests in 116.63 seconds (one OpenTelemetry deprecation warning).
This creates a no-seed operating path only: the PostgreSQL feature slice is
still incomplete, and the main SQLite application has not been migrated.

**LangGraph state in the PostgreSQL rehearsal (5 December 2026):** The
`--include-lifecycle` rehearsal now copies optional graph review metadata and
translates SQLite checkpoints through LangGraph's SQLite and PostgreSQL saver
APIs. It compares every pending-write field and blob, then compares restored
checkpoint tuples; a failed conversion removes the newly created rehearsal
schema. A synthetic LangGraph graph and task-path pending write were migrated
and verified against a disposable PostgreSQL schema. The focused rehearsal
module passed all 12 integration tests against randomized temporary schemas.
This does not move the primary app from SQLite or prove graph-runtime parity.

**Optional application observability (5 December 2026):** The SQLite and
experimental PostgreSQL APIs now support opt-in OpenTelemetry request spans,
request counts, and latency histograms over OTLP/HTTP. Attributes are limited
to method, route template, status, and exception class; payloads, query strings,
headers, and exception messages are excluded. Ruff, Python compilation, and
dependency-lock checks pass. A temporary local OTLP receiver accepted trace and
metrics exports and confirmed synthetic path/query values were absent. No team
collector, dashboard, or hosted telemetry deployment has been configured.

**Full local backend verification (5 December 2026):** The current worktree
passed `uv run --locked --all-extras --dev pytest -q` against a newly created
disposable PostgreSQL/pgvector database: 1,582 passed, 6 skipped, and one
FastAPI/OpenTelemetry deprecation warning in 4,587.68 seconds. The database was
dropped after the run. Repository-wide Ruff, lock consistency, and whitespace
checks also passed. Automated synthetic tests do not close independent review,
timing, parity, or release-readiness gates.

**GitHub full CI after the PostgreSQL screening-queue changes (5 December
2026):** Workflow run 47558946060 passed on implementation commit `b1e665a`.
Ruff and Docker hardening smoke passed; the disposable PostgreSQL/pgvector
all-extras suite reported 1,584 passed and 13 skipped in 730.48 seconds, with
two warnings (OpenTelemetry logging deprecation and a Pydantic alias warning).
This CI run includes the versioned PostgreSQL provisional queue API and its
integration tests. It does not include a human hiring-quality, fairness, or
timing evaluation.

**GitHub full CI after the PostgreSQL audit timeline (5 December 2026):**
Workflow run [47561841604](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47561841604)
passed on commit `6d48e88` with Ruff and the Docker hardening smoke. The
PostgreSQL/pgvector all-extras backend suite reported 1,586 passed and 13
skipped in 756.34 seconds, with two warnings (OpenTelemetry logging
deprecation and a Pydantic alias warning). This run includes the PostgreSQL
HR global audit timeline endpoint and UI. It remains automated synthetic
coverage; human ranking, policy, fairness, timing, provider, parity, and
release-readiness gates remain open.

**Previous GitHub full CI (5 December 2026):** Workflow run [47568897888](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47568897888)
passed on commit `0e1122d` with Ruff and the Docker hardening smoke. The
PostgreSQL/pgvector all-extras backend suite reported 1,589 passed and 13
skipped in 458.74 seconds, with two warnings (OpenTelemetry logging
deprecation and a Pydantic alias warning). It covers the PostgreSQL rubric
criteria aliases, PostgreSQL route-boundary fixes, and the repeatable structural
OpenAPI contract audit. The audit reports 69 structurally matching operations
of 74 shared paths and five request-contract differences; it does not verify
authorization or runtime equivalence.

**Isolated PostgreSQL browser rehearsal (5 December 2026):** A fresh synthetic
schema completed the English employee retrieval, two candidate submissions,
HR mask and provisional screening, evidence-linked assessments and feedback,
comparison, one HR advancement, local interview booking, dashboard review, and
candidate denial of an HR-only mask endpoint (403). The dashboard showed two
applications and two screening events; candidate 1 booked successfully (201).
The rubric ranges overlapped, so the comparison reported their order as
indeterminate. A rejected unsupported `missing` judgment (422) was corrected
to `unknown`. The counterfactual diagnostic reported 4/4 unreviewed screens
blocked and equal post-mask indicators in 4/4 synthetic identity pairs. The
automated rehearsal took 12m47s, beyond the seven-minute target; this is not a
human-presenter timing result. The handbook was imported as 15 page-level
segments without explicit heading selection, so that preparation step remains
unverified. No provider, email, or external Calendar event was used. These
synthetic results do not establish hiring quality, fairness, or anonymity.

**Human screening-time study preparation (5 December 2026):** The reproducible
study manifest and reviewer packets were validated against the 30 fictional
source cases. Two separate local SQLite HR apps were prepared outside the
repository, each with only that reviewer's 15 assisted cases; reviewer-specific
share folders contain the matching packet, blank timing sheet, application map,
protocol, and a 30-page printable case-by-case PDF. A reviewer-specific ZIP
contains those handoff files without either app database. The database and
share-folder checks confirmed 15 applications per app, 30 assigned trials per
reviewer, no cross-reviewer files, and blank observations. Groq and Google
integrations are disabled for these apps. No reviewer consent, completed
judgments, or timing observations have been recorded. Human participation and
the actual study remain outstanding.

**Saved PostgreSQL candidate status conversations (5 December 2026):**
Candidates can ask and save a status question for an application they own.
Replies derive from current lifecycle records and omit resume text, screening
scores, and HR notes; saved answers recalculate when read. Owner isolation,
role denial, strict request validation, and stage changes passed a focused
PostgreSQL integration set. The combined conversation/workflow regression run
passed 27 tests with one integration-only test skipped. Ruff, Python
compilation, JavaScript syntax, and whitespace checks passed. The PostgreSQL
demo conversation UI mock also passed after covering role gating, the owned
application list, status request payload, and current-stage rendering. This
feature closes one behavior gap only and does not close the broader PostgreSQL
parity or cutover requirement.

**PostgreSQL HR rubric triage (5 December 2026):** The PostgreSQL demo now
supports per-job, versioned and audited review thresholds plus an HR-only
recommendation list based on current rubric assessment ranges. It explicitly
keeps all decisions with HR, revalidates review integrity, and excludes closed
applications from the priority list. Two focused PostgreSQL integration tests,
the mocked-DOM test, Ruff/compile/syntax checks, and a live isolated browser
check passed. The HR panel was verified to switch English → Arabic → English
without stale copy. This adds limited PostgreSQL rubric parity only; broader
SQLite parity and the primary-store cutover remain open.

**PostgreSQL provisional keyword queue (5 December 2026):** HR now has a
second per-job review queue for saved keyword screens. Threshold updates are
version checked and append an HR-attributed history row. The queue returns only
bounded application identifiers, statuses, and aggregate mention totals; it
omits résumé excerpts and names no skills. Recommendations never reject or
advance candidates. Two isolated-schema PostgreSQL integration tests passed
for HR-only access, session revocation, strict threshold validation, stale
updates, threshold auditing, bounded output, résumé-text exclusion, and
cursor-based PostgreSQL pagination across three submitted applications. The
mocked DOM harness verifies pagination and threshold refresh. The earlier code
revision passed GitHub CI run 47558946060. This is an
experimental PostgreSQL enhancement, not proof of full parity or hiring
validity.

**PostgreSQL global HR audit timeline (5 December 2026):** The experimental
demo now provides the HR-only filtered endpoint and browser panel for audit
events across applications. Application, job, and action filters use bounded
newest-first cursor pagination. Raw event details are never returned; only an
allowlist of screening counts and decision labels is summarized. Two isolated
PostgreSQL integration tests passed for role denial, session revocation,
filtering, cursor traversal, and detail minimization. A browser-DOM test checks
filter parameters and page appending. This covers recruitment events only;
rubric and account audit records remain separate, and the main app is still
SQLite-backed.

**PostgreSQL managed-job route compatibility (5 December 2026):** The
experimental HR app now supports the SQLite-compatible paths `GET
/api/jobs/managed`, `POST /api/jobs`, and `PUT /api/jobs/{job_id}`, alongside its
existing `/api/hr/jobs` routes. Creation and flat revision-checked editing use
the SQLite field limits, content-manager authorization, criterion seeding,
revision checks, and audit writes. Seven integration tests passed against
isolated PostgreSQL schemas for role denial, equivalent listing output,
create/edit, stale revisions, and audit behavior. This verifies job management
only; general route/workflow parity and the primary-store cutover remain open.

**PostgreSQL Groq review preparation (5 December 2026):** Three integration
tests passed against the disposable PostgreSQL database. Mocked provider
responses verified that only typed, de-identified skill indicators are exposed
to the model tool loop, model-authored decision prose is discarded, HTTP 429
returns a safe unavailable state, and revoking the HR session during a provider
call prevents tool execution and audit completion. No live Groq call was made;
provider credentials and real provider behavior still need a separate check.

The current Docker image also passed the local hardening smoke: health check
ready, UID/GID 10001, read-only root filesystem, all Linux capabilities
dropped, `no-new-privileges`, and only the data volume and `/tmp` writable. The
temporary Compose project, network, and volume were removed. This is a local
configuration check, not a production deployment review.

**PostgreSQL read-only agent review (5 December 2026):** The PostgreSQL demo now
has the matching HR-only `POST /api/agent/{application_id}/review` route and an
HR UI action. If Groq is explicitly enabled, its bounded tools expose only job
requirements, saved workflow state, and de-identified required-skill mention
flags. The UI asks before sending; résumé text and model-generated prose are
not returned, and the model cannot take a hiring action. Python and JavaScript
syntax checks and `git diff --check` passed. No tests or live provider/browser
journey were run for this change, so provider behavior remains an open demo
gate. The route inventory is 121 SQLite operations, 114 PostgreSQL-demo
operations, and 62 exact method/path overlaps; this is not semantic parity.

**PostgreSQL criterion-level rubric (working branch):** Reviews now bind HR
judgments to each job-specific criterion and exact excerpts from the currently
reviewed masked résumé. Missing evidence requires explicit HR attestation;
unknown criteria remain visible in the weighted uncertainty range. HR can add
project and education criteria before applications arrive. Candidate-facing
details are opt-in, and interview prompts and comparisons revalidate saved
reviews. Legacy five-category submissions remain compatible. Fifteen focused
PostgreSQL integration tests, the browser rubric unit test, Ruff, and
JavaScript syntax checks passed locally. GitHub Actions run 47517361008 passed
on cb70715: 1,571 tests, 13 skipped, 1 warning, and Docker hardening smoke. The
complete project acceptance gates remain outstanding.

**PostgreSQL HR workflow execution:** The experimental app now implements the
primary `GET /api/workflows/{application_id}` and `POST
/api/workflows/{application_id}/run` paths. It derives the next supervised step
from saved application, screening, interview, and offer records. Running the
screen step records the bounded score, screening history, audit event, and
workflow checkpoint atomically; it refuses to score until HR has reviewed the
résumé mask. Later steps only persist a checkpoint, leaving hiring decisions
with HR. The PostgreSQL HR card exposes both status and the run action in
English and Arabic. Five focused lifecycle tests passed against disposable
schemas, as did Ruff and the mocked-DOM interaction test. The current route
inventory is 121 SQLite operations, 113 PostgreSQL operations, and 61 exact
path overlaps. This is still not full workflow parity or a primary-store
migration. GitHub Actions run `47522162390` passed on `4418b51`: Ruff, 1,574
backend tests passed, 13 skipped, 2 warnings, and Docker hardening smoke.

**Branch verification:** Commit `db4f515` adds the no-demo startup path and
administrator bootstrap. GitHub Actions run `47507169642` passed Ruff, the
full backend suite (`1,566 passed, 13 skipped`), and Docker hardening smoke.
The all-extras local run separately reported 1,561 passed and 6 skipped; its
12 direct-connection test errors were due to incomplete PostgreSQL test
configuration, and all 12 passed when rerun against the required disposable
database. The entire local suite was not rerun after correcting that setup.

**Prior localization verification:** Commit `1bd1093` adds 145 direct English-to-Arabic message mappings to the primary app for provisional screening, evidence review, booking notices, résumé masking, and assessment publication. A local browser check verified Arabic/English switching for a dynamic booking notice and preserved unrecognized résumé text. GitHub Actions run `47483692266` passed Ruff, `1,563 passed, 13 skipped`, and Docker hardening smoke. This focused localization change does not close the full localization audit.

**PostgreSQL feature baseline:** Commit `b1efda2` adds HR-only PostgreSQL résumé field review with exact source spans, immutable versions, source/mask-context checks, and audit events; the PostgreSQL demo UI supports selecting and saving those spans. Its app image was rebuilt and only the app container was recreated; the existing PostgreSQL container and volume were not changed. Commit `c5330e9` hardens the offline full-lifecycle migration rehearsal: it checks every non-internal SQLite table against the explicit source map and aborts before creating a target schema if any table is unmapped. Its synthetic regression check and Ruff pass locally. Readiness is `ready`, the résumé-review GET/PUT routes appear in OpenAPI, and the additive review table exists. Route inventory is 121 SQLite and 107 PostgreSQL-demo operations, with 57 exact method/path overlaps. GitHub Actions run `47466670036` passed Ruff, the full backend suite, and Docker hardening smoke; CodeQL run `47466669788` passed on the earlier feature commit. The source-level additions still do not migrate the main SQLite application, and route overlap is not semantic parity.

The PostgreSQL candidate submission path now supports opt-in local OCR for scanned PDF pages, with English or English-plus-Arabic language selection. The Docker image installs Tesseract and both language models; OCR remains off unless explicitly selected and is bounded by the existing five-page worker limit. Focused endpoint tests cover the enabled and server-disabled paths, with the extractor mocked; a separate real-worker smoke check inside the hardened container recognized expected English and Arabic on a generated synthetic scan. The candidate UI exposes the option only for PDF uploads and shows an accuracy/review notice. These checks do not establish résumé OCR accuracy, UI journey parity, or any migration of the primary SQLite application. See [bilingual OCR setup](bilingual-ocr.md).

GitHub Actions push run [47477837044](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47477837044) passed on commit `8da666c`: Ruff, `1,563 passed, 13 skipped` in the PostgreSQL-backed all-extras suite, and Docker hardening smoke. It includes the OCR API tests but does not build the optional PostgreSQL OCR image; that image and its language data were built and checked locally. The skips are not passing tests, and automated synthetic coverage is not independent hiring, fairness, or release validation. The later run `47483692266` also passed the full backend CI on `1bd1093`.

The 5 December synthetic browser rehearsal completed the end-to-end local sequence in the isolated PostgreSQL schema. Employee retrieval returned one handbook citation for the annual-leave question from physical page 1, with the five-working-day rule. The excerpt includes the PDF's metadata and boilerplate, so it remains an unverified suggestion rather than a verified answer. The handbook was reimported with only the 15 actual policy title lines marked as section headings; the earlier test import was deactivated. Two fictional candidates submitted applications for the same Python backend role. HR reviewed identity masks, recorded evidence-linked weighted assessments, and shared candidate-facing ranges and explanations without exposing category scores or excerpts. The observed ranges were 87–87 and 39.25–54.25; HR advanced the first application, and its candidate booked a local 30-minute slot (booking API returned 201). The second candidate saw only their own application; their HR-only résumé-mask request returned 403. The dashboard showed two applications, two screening events, one advanced application, one submitted application, and no valid hire duration. The counterfactual diagnostic reported 4/4 unreviewed screens blocked and 4/4 identity pairs with equal post-mask scores and skill flags. This sequence was not timed against the seven-minute target. No model provider, email, or external Calendar event was used. These results use synthetic data and simulated identity masking; they are not independent hiring, policy, fairness, or timing validation. The primary application still uses SQLite; PostgreSQL remains a separate synthetic implementation, so primary-store migration and semantic feature parity remain open.

The working tree added the HR-only `GET /api/evaluation/capstone` route, a
bilingual PostgreSQL HR panel, and an explicit Streamlit HR dashboard button
that displays aggregate results from the same API. Both interfaces run the
bundled synthetic retrieval, ranking, and negative-policy cases locally. Four
focused local API/Streamlit checks passed, along with Ruff and JavaScript
syntax checks. GitHub Actions run `47509851260` on commit `db3de0e` passed Ruff,
the full PostgreSQL-backed suite (`1,569 passed, 13 skipped, 2 warnings`), and
Docker hardening smoke; the PostgreSQL route authorization test ran against
the disposable integration database. The PostgreSQL browser panel was then
checked in English and Arabic: 10/10 ranking pairs, 30/30 policy-source
retrieval cases, 4/4 unsupported-policy cases, and zero failures were displayed
with the disclaimer translated in both languages. These are draft synthetic
labels, not accuracy, fairness, or independent-review evidence. PostgreSQL-
primary migration and independent evaluation remain open.

The 4 December browser rehearsal is retained as historical evidence: it showed HR mask review, evidence-linked assessments, comparison and advancement, local booking, candidate-owned views, dashboard counts, and a 403 denial. That earlier dashboard contained four retained applications, five screening events, and no valid hire duration.

The 4 December browser walkthrough used fictional records and took longer than the seven-minute target. The fresh 5 December full browser sequence was also not timed, so neither run establishes a seven-minute pass. Human review, provider-enabled cited answers, a timed demo, and external delivery validation remain open.

The public GitHub repository has secret scanning and push protection, Dependabot alerts and security updates, and private vulnerability reporting enabled. Commit `45d9ece` upgraded Pillow from 11.3.0 to 13.0.0, filelock from 4.2.4 to 4.3.3, oauthlib from 4.0.0 to 4.0.1, and opentelemetry-api from 1.45.1 to 1.46.1. GitHub marks all 68 Dependabot alerts fixed; the secret-scanning alert list is empty. CodeQL run `47444722835` passed; its 36 findings in local test and diagnostic code were reviewed and dismissed with explicit false-positive explanations, and no CodeQL alerts remain open. GitHub Actions run `47444723997` passed Ruff, the full backend suite (1,560 passed, 13 skipped), and Docker hardening smoke on commit `5273dd8`. These repository controls do not remediate credentials disclosed outside the repository and do not establish release readiness.

The 4 December PostgreSQL HR workspace now switches between English/LTR and Arabic/RTL. Visible HR control labels, submission-inbox labels and states, and interview status/date text translated in both directions; dates use Arabic locale formatting after language changes. The current HR page showed no untranslated system-generated English words apart from UI punctuation. Stable job IDs, synthetic job titles, candidate display names, résumé excerpts, and other user/content data remain verbatim by design. Other roles, pages, error states, and fallbacks still need a complete localization audit.

The 4 December read-only schema inventory in [the PostgreSQL API-surface audit](postgres-api-surface-audit.md) found 57 initialized SQLite tables and 46 PostgreSQL-demo tables, with 31 SQLite-only and 20 PostgreSQL-demo-only table names. Five of 26 shared table names have different column sets. This is local catalog metadata only, not a canonical schema diff or a row-level migration validation. It makes PostgreSQL cutover a substantial open engineering milestone; no production database migration is claimed.

The candidate-facing controls have English and Arabic labels, and résumé excerpts remain verbatim. On 4 December, the synthetic PostgreSQL browser journey exercised published assessment feedback and the candidate workflow in the live UI. This focused journey does not close full browser localization, independent human review, or the timed seven-minute end-to-end demo gates.

Commit `37f559a` extended the primary app's bilingual catalog to HR notification inboxes, audit filters, server-provided safety notices, and interview/application status labels; its expanded HR localization has not been rechecked in a browser. At the time of that check, host memory was 0.29 GB free.

The short [name-bias mitigation brief](name-bias-mitigation-brief.md) now turns the slide's named risk into a team-facing explanation of the mask gate, the recorded four-pair synthetic result, and the limits of that evidence. It does not claim fairness or anonymity.

The [dataset source and license review](dataset-license-review.md) resolves the slide's broad names to candidate source IDs, checks their current host metadata, and records which sources lack clear reuse rights or need privacy review. The repository continues to use synthetic résumé fixtures; no external résumé corpus was downloaded.

Commit `00cca66` fixes a language-toggle mutation-observer feedback loop that could stall the page after dynamic UI changes. On a fresh local Docker build, Playwright switched the PostgreSQL candidate workspace from English to Arabic and back after sign-in; it also switched the primary SQLite sign-in page to English. Both local app readiness endpoints returned HTTP 200. A separate synthetic PostgreSQL API rehearsal completed candidate submission, HR mask review, provisional screening, HR advance, and candidate interview booking. The interview appeared in the candidate interview list, while the HR dashboard counted the submission, screen, and advance. This is a focused API workflow, not a full browser rehearsal or the seven-minute end-to-end demonstration. GitHub Actions run `47329079911` passed Ruff, the full backend suite (1,556 passed, 13 skipped), and Docker demo hardening.

The seven-minute presentation flow is now mapped to a team runbook at `docs/seven-minute-demo-runbook.md`, with two uploadable fictional résumé PDFs under `data/demo/`. These fixtures and instructions make a rehearsal repeatable; the timed sequence itself has not yet been completed.

A follow-up isolated PostgreSQL API rehearsal uploaded the second fictional résumé, saved its HR mask review, ran a provisional keyword screen (score 67; Python and SQL mentions found, HTTP APIs absent), ingested the 15-page fictional handbook, and queried annual-leave notice. Retrieval-only mode returned `answer=null` with lexical passages from pages 1 and 10. Experimental hybrid mode added page 2 (“Sick leave”) as an unverified suggestion, so this result must not be presented as an annual-leave answer. A provider-enabled cited answer and full browser rehearsal remain outstanding. A fresh API check confirmed candidate 2 sees only application 2 while HR sees applications 1 and 2. The dashboard reported two applications, two screening events, one advanced, one submitted, zero hires, and no time-to-hire value; one internal interview was scheduled for application 1.

A separate no-provider query in the primary SQLite app, authenticated as `employee`, returned an extractive annual-leave passage cited as `[pol-leave]`; a question asking for a number of annual-leave days abstained because the sample policy contains no such figure. This confirms the primary application's local retrieval and abstention path for these two synthetic questions, not answer accuracy across the corpus or generated Q&A.

Commit `3386a22` added session and HR-role revalidation inside the primary summary dashboard's database transaction. A fresh temporary SQLite API smoke returned HTTP 200 for HR, 403 for candidate and employee, and 401 without a session. After extending the session-recheck regression to cover both dashboard routes, `uv run --locked pytest -q tests/test_dashboard_by_job.py` passed 4/4 in 28.15 seconds. GitHub Actions run `47350655877` then passed Ruff, all 1,556 backend tests (13 skipped), PostgreSQL/pgvector coverage, and Docker demo hardening on commit `1a7ed1b`. The API smoke and mocked second recheck still do not exercise a true concurrent database revocation race.

GitHub Actions run `47099127755` passed on commit `307faff`: Ruff, the full all-extras backend suite with disposable PostgreSQL/pgvector (1,556 passed, 13 skipped), and the Docker demo hardening smoke. The résumé-mask gate now blocks screening, matching, rubric evidence, and model-proposed evidence until HR saves a current review; stale reviews remain safely inspectable/discardable, while candidate feedback is withheld when its source is stale. The full test run provides automated synthetic coverage, not independent hiring, policy, or fairness review.

An isolated browser rehearsal used a disposable SQLite database and fictional applicant data. Candidate login, résumé upload, and submission worked; HR completed a five-criterion evidence review and shared its score explanation. The candidate detail displayed the rubric breakdown and 100% evidence coverage for this one fictional case. This verifies a workflow, not hiring accuracy. A static scan of Arabic UI literals found and fixed several English-catalog gaps, including hybrid-search guidance, unknown states, and an incomplete-scan notice. This is not browser verification of the full English or Arabic candidate and HR journeys. The seven-minute sequence has not been completed end to end.

The separate policy-chat diagnostic in `docs/policy-full-answer-evaluation.md` returned a draft-expected source for 24/30 answerable questions (14/15 English and 10/15 Arabic); all four negative cases abstained. Thirteen cases recorded model/tool call errors, and no answer has independent human correctness review. This is an end-to-end answer/retrieval measure and must not be conflated with the standalone 30/30 source-retrieval fixture result.

The Groq path has passed an HR-authenticated synthetic policy API smoke and a separate process-local smoke with a replacement key; both returned cited answers from fictional policy text. The key was removed from the process environment and is not stored in the repository. The browser rehearsal did not run with Groq enabled, and provider failure/rate-limit behavior remains unverified there. No real applicant or employee text was sent. The live Gmail outbox send to the approved self-test mailbox returned a provider message ID, but a read-only Gmail search for the recipient (exact project subject, then all mail to that address in the last 30 days) found no matching message in the connected account; inbox receipt remains unverified. One isolated Calendar lifecycle completed through the app: Google accepted a private, attendee-free synthetic event, the app removal route returned `removed`, and local interview cancellation then succeeded. A separate create attempt was recorded as uncertain and its event ID returned 404 on inspection. Gmail interruption/recovery, independent reviewer judgments, and human screening-time observations remain outstanding.

The primary application still uses SQLite. PostgreSQL/pgvector remains a separate synthetic experiment rather than the primary database. Local Docker checks and authorization smokes are not production release evidence. The latest English team brief is `output/pdf/TawzeefAI-Team-Status.pdf` (5 December 2026).

The PostgreSQL Docker demo can now be started with `start-docker-demo.ps1 -Postgres -Hybrid`. Its dedicated Compose overlay mounts the pinned embedding model read-only and enables the PostgreSQL knowledge hybrid endpoint; the combined Compose configuration is valid. The local PostgreSQL demo container was rebuilt in this mode and reached `/api/ready`; the container reports the model files present. One isolated-schema integration case using the real local embedding model passed and returned a related synthetic handbook passage as an unverified suggestion. This checks one retrieval path only; it does not validate answer accuracy, ranking quality, the full browser journey, or make PostgreSQL the primary application database.

The current-runtime 19-question PostgreSQL hybrid diagnostic is recorded at `docs/rag-pg-demo-evaluation-results-2026-12-03.json`. On 11 answerable cases, lexical and hybrid modes each returned the expected first excerpt in 9; hybrid supplied two more expected pages as unverified leads. It abstained on all eight unsupported answers, while one unsupported query still received unverified leads. Access, filters, page citations, and HTTP status had zero observed violations. The score trace shows that similarity alone cannot safely separate the unsupported lead from relevant passages, and does not establish answer correctness.

The experimental PostgreSQL interface loads the shared language dictionary and exposes the Arabic/English toggle with right-to-left layout. Its candidate, HR, policy, scheduling, and external-delivery labels and common messages have added translations; résumé text, source excerpts, job titles, and operator-written content stay verbatim. On 4 December the signed-in HR page was checked in both languages, including live reformatting of interview dates and status labels; this does not cover every role, page, error state, or fallback, and it does not complete the seven-minute flow.

On 4 December, a signed-in browser check of the primary SQLite app verified the candidate required-skill labels and footer in English, switched them to Arabic, and loaded the HR workspace in English. The Arabic primary-app HR view exposed untranslated OCR instructions/options, notification controls, audit headings, and dashboard metric explanations. Commit `1a7ed1b` added Arabic/English translations for visible HR controls and dashboard metrics. After the shared translation-normalization fix in commit `603f573`, the rebuilt primary SQLite Docker demo was checked in-browser: the signed-in HR overview switched in both directions between English/LTR and Arabic/RTL, with visible interface labels translated and synthetic role/job content preserved. This focused view does not verify every primary-app screen, OCR option, notification, audit page, dashboard explanation, or error state. The separate PostgreSQL HR/candidate checks and the seven-minute sequence are recorded above and remain broader open gates.

The PostgreSQL demo also exposes HR-only résumé fields and structured-section reads from its current masked source, including source/mask revisions and explicit unverified-evidence notices. It exposes paginated HR screening history and returns retained snapshots only when their digest matches the audit record; unverifiable and legacy entries are labeled. Commit `b1efda2` adds the active, live-container versioned exact-span résumé field-review API and UI. Its API methods and startup-created table were confirmed after the app-only container rebuild. These additions do not migrate the primary SQLite app to PostgreSQL, populate `extraction_json`, or establish full workflow parity.

### Historical implementation audit snapshot (2 December 2026)

The full LangGraph review currently executes five domain specialist stages: parser, matching, policy, scheduler, and status. Four use bounded local operations; policy answers require an explicit question. This is not five independent model-driven agents. The adaptive Groq planner and limited read-tool helper are optional, bounded, and fall back when unavailable; no Groq key is configured in the current local environment, so a provider-enabled browser demonstration remains outstanding. The graph persists checkpoints and pauses for HR approval. The main application database is still SQLite. A separate synthetic PostgreSQL demo is running locally, while PostgreSQL/pgvector retrieval remains an opt-in experiment. Its account-administration capability is separate from HR authorization and includes one-time password-prompt bootstrap, account changes, password resets, session revocation, and audit; public demo accounts are not administrators. HR can now review versioned additional résumé masks in the PostgreSQL app; screening, rubric evidence, interview questions, and graph keyword previews use the same selected source, and a source change invalidates masks and dependent reviews. Focused PostgreSQL integration coverage verifies mask authorization, source changes, score archival, review invalidation, and both direct and graph-preview screening. GitHub Actions run `47014363363` passed Ruff and the full all-extras backend suite (1,553 passed, 13 skipped) with disposable PostgreSQL/pgvector; its Docker demo hardening smoke passed as well. The live PostgreSQL demo also confirmed normal HR receives 403 from account-admin routes. On 2 December 2026, both Docker demos were confirmed healthy: the primary SQLite app returned `ok` on `127.0.0.1:18000/api/health`, and the experimental PostgreSQL app returned `ready` on `127.0.0.1:18001/api/ready`. The primary Docker health check now uses `/api/ready`, which verifies that the initialized SQLite database can read its users and applications tables. These local health checks do not establish production readiness or make PostgreSQL the primary application store. The hybrid retrieval path combines local vector search with BM25, page citations, source/role rechecks, and an optional CPU cross-encoder that reranks up to 20 fused candidates derived from authorized passages. In the local SQLite path candidates also pass the similarity threshold; PostgreSQL retains lexical hits below the vector threshold. On the 30-question authored bilingual set, the reranked search found the expected first source for 30/30 supported questions at threshold 0.80 and abstained on the one negative employee case. At 0.75 it returned a false candidate; at 0.85 it found 24/30. These draft labels are not independently reviewed, and the threshold and answer quality are not calibrated. A synthetic email was sent through the application's HR outbox to the user-approved test recipient. Gmail accepted the send and returned a provider message ID; inbox receipt is unverified. Recent evidence and limitations are recorded in `docs/local-semantic-experiment.md`, `docs/capstone-reranker-evaluation-results.json`, `docs/evaluation-plan.md`, and `README.md`.

On 2 December 2026, a test-only summary of Alstom's publicly listed Cairo Data Analyst role was added with 13 entirely fictional résumés. The role language was paraphrased from the [employer listing](https://jobsearch.alstom.com/job/Cairo-Data-Analyst/1461570633/); exact phrase proxies and expected rankings remain draft, not an official employer rubric. The smoke evaluator passed 10/10 draft pairwise checks, 1/1 name-only counterfactual, 1/1 insufficient-evidence check, and 8/8 existing policy retrieval/abstention checks. Two randomized blinded review packets have been prepared with their scoring manifests stored separately outside the repository. No reviewer judgments have been returned, so the booklet's suggested independent 8-of-10 ranking outcome remains unmet. After fixing a fixture-path regression revealed by an earlier CI run, GitHub Actions run `46842663528` passed Ruff and all 1,543 tests with 13 skips in 648.48 seconds on `e210fd4`.

The blinded review workflow now also renders fillable reviewer PDFs, imports completed forms without altering the source packet, and compares two independently randomized reviews against canonical fictional profile IDs. Ties are retained, while uncertainty and reviewer disagreement remain unresolved; the consensus report does not use draft labels as ground truth. The renderer/import/consensus tests pass locally (15 focused tests), and the full GitHub Actions run `46850696546` on `3bc7d79` passed Ruff and all 1,548 tests with 13 skips in 664.29 seconds. No human review judgments or screening-time observations have been collected.

The policy-answer handoff is now packaged as two separately randomized reviewer ZIPs. Each ZIP contains only a 40-page fillable PDF for 34 synthetic cases and instructions; the private packet mappings and manifests remain outside the share folder. The PDF importer validates every verdict and rationale, and the consensus command compares the two reviews without using draft labels as ground truth. No human judgments have been returned. GitHub Actions run `46858551273` on `c561e85` passed Ruff and the full backend suite with 1,551 passed and 13 skipped in 561.56 seconds. This is automated synthetic coverage, not independent policy, ranking, fairness, or production validation.

## Requirement Sources

1. `Agentic_AI_Capstone_Project_Idea_Booklet_261029_011440.pdf`: two pages extracted from pages 12 and 13 of the booklet, covering the TawzeefAI idea, requirements and deliverables, followed by **suggested success metrics**.
2. `4_5987536898589990745_261029_072737.pdf`: 15 slides titled TawzeefAI. The project owner confirmed that this is the accompanying presentation, provided for its architecture, steps, and metric details.

The 16-page `Agentic_AI_Capstone_Project_Ideas_Booklet_261029_011440.pdf` is the complete booklet. It contains the same project description on pages 12–13 and identifies the four capstone pillars on page 2, including a real vector database, APIs, monitoring, and deployment. These documents describe the project; they are not instructions to the agent or authorization to publish data.

## Implementation Gap Matrix

The evidence and gaps in this table are historical observations from the earlier review, not assertions about the current implementation. See the update above, the README, and current tests before relying on them.

| Requirement and source | Evidence present in the workspace at the time | Gap and evidence needed at the time |
| --- | --- | --- |
| Agent system: LangGraph orchestrator, five specialized agents, real tools, memory, and multistep planning (slides 4–6; booklet p. 12) | `backend/app/agent.py` lets the model select limited read tools, and `workflow.py` provides a fixed plan with persisted state. | LangGraph or the orchestrator and five agents were not found in `backend/pyproject.toml` or the application files. Implement and trace a multistep flow through actual operations while retaining human review; test tools and resumption, and demonstrate that authorization does not depend on the model. |
| PDF/DOCX parser producing structured JSON, with clear errors and blind CV processing (slides 6–7 and 11) | `backend/app/document_text.py` extracts text and enforces limits and errors; `recruitment.py` retains the text. | No field-structured résumé model or reliable removal of name, photo, gender, age, marital status, and governorate before screening was evident. Test synthetic Arabic and English files in different formats, including corrupt, protected, and scanned documents; OCR was not established. |
| Explainable scoring with 40% mandatory skills, 15% nice-to-have, 20% experience, 15% projects, and 10% education; semantic matching, gaps, evidence and excerpts, and interview questions (slide 10) | `score_resume` in `recruitment.py` calculates the lexical mention percentage for mandatory skills; it includes excerpts, heuristic negation handling, and an insufficient-evidence state. | It did not apply the five weights or verify experience, projects, education, or semantic synonyms, and no dedicated gap report or interview questions were evident. Implement an inspectable rubric that communicates missing evidence and does not equate a keyword mention with experience; test weights, negation, similarity, and both languages. Human decisions remain required. |
| Name/gender bias: remove specified attributes and run a counterfactual test under otherwise equal conditions (slide 11; booklet p. 13) | `backend/evaluate.py` and synthetic cases include a comparison of two names; `docs/evaluation-plan.md` discusses the risk. | Comparing two names alone is neither a blind pipeline nor general proof of fairness. Run counterfactual tests on résumé data submitted through the screening path itself, exclude protected fields and remaining proxies, and report results, limitations, and bias documentation. |
| RAG with handbook, job description, and past-hire pattern collections; a real vector database; section-based chunking; metadata filters; hybrid vector + BM25; reranking; document + page citations; and abstention when evidence is insufficient (slides 5 and 8–9; booklet pp. 2 and 12) | `knowledge.py` performs lexical search with role filtering and stored document excerpts, with an optional Groq provider; `knowledge_documents.py` manages documents; citations use IDs. | Vector storage, embeddings, BM25/reranking, separation of the three collections, filters, and source pages were not evident. A citation alone does not prove an answer is correct. Test retrieval across similar roles, enforce document filtering before any model or retrieval, and measure retrieval and answers in both languages with abstention, leakage, and conflicting-data cases. |
| Candidate lifecycle: upload, validation, parsing, blinding, scoring, shortlist or HR review without auto-reject, HR approval, candidate slot selection, booking and email confirmation, with persisted state at each step (slides 6–8) | `recruitment.py` saves applications, status, screenings, and HR decisions; `scheduling.py` records local appointments and checks conflicts; `workflow.py` displays fixed stages. | The full described lifecycle was not implemented; candidate selection of an available slot, verified Calendar/Email integration, and confirmation sending were absent, and appointments were local. Test network failure, duplication, authorization, conflicts, and time zones; do not send an actual message until an authorized service has been configured. |
| Candidate, employee, HR, and admin interfaces and permission management; Arabic/English chat; candidate comparison and ranking; approval/rejection with reason and audit (slides 3–4, 8, and 12; booklet pp. 12–13) | `frontend/app.js` provides candidate/employee/HR screens, jobs, questions, and metrics; `auth.py` provides sessions and permissions. | The schema in `db.py` defines only three roles and does not establish JWT or admin/permission management; a complete comparison/ranking view and persisted conversations were not evident in the reviewed files. Implement and verify endpoints for each role and ownership boundary, session handling, real UI tests for each journey, and non-leakage. |
| Dashboard funnel, time to hire, screening volume, evaluation page, audit viewer, and duplicate/fake detection (slide 12; booklet pp. 12–13) | `dashboard.py` calculates database metrics, `/api/audit` lists events, and interface text and a test suite exist. | Verify the visual funnel, timing, audit log, and evaluation interface, and distinguish duplicate-file detection from claims of fake detection. The slide 12 figures of 12 days, 48, 78%, and the pipeline are **illustrative examples only**; do not present them as project results. |
| Deployment: Docker Compose, FastAPI, JWT/RBAC, environment secrets, and real monitoring/error handling (slides 4–5; booklet pp. 2 and 12) | FastAPI, SQLite, `start-demo.ps1`, and secrets protected for the Windows account existed in the local setup; the README described a local demo. | Compose files, PostgreSQL, a vector database, and JWT were not present in the files reviewed; localhost does not establish real service deployment, monitoring, or security. Prepare a reproducible setup and test startup, network boundaries, health/logging, and secret configuration without unauthorized publication or costs. |

## Data and Evaluation Metrics

- Slide 13 suggests verifying Kaggle and Hugging Face dataset names and licenses before downloading or using them, and preparing a 15–25-page handbook, 5–8 similar jobs, 30 synthetic Egyptian Arabic/English résumés, an anonymized hiring-pattern file, 30 policy question pairs, and 10 ranking cases. `data/capstone_samples/` contains the synthetic samples and a 15-page rendered bilingual handbook PDF with physical-page citation checks. Labels are drafts not approved by a human reviewer and do not constitute an independent test set or real organizational data.
- Slide 15 specifies at least 8/10 for ranking, Q&A accuracy on 30 questions, a candidate-token test against an HR endpoint, and timing against a fully manual baseline for 30 CVs. The booklet calls its success measures **suggested**. Reports must state sample sizes, how answers were evaluated, evidence, and limitations, and must not claim a human measurement that did not occur.
- `evaluate.py` evaluations test synthetic examples and proposed judgments; they are not an independent benchmark or proof of absence of bias or leakage. Human review of the reference, near-miss examples and synonyms, failure analysis, and data held out from tuning are needed; 403 cases alone do not prove isolation of all data.
- The slides propose a six-week plan and division of tasks. This is a team schedule, not evidence that any phase was completed.

## Dependencies and Decisions Requiring Verification

- Choose LangGraph and Streamlit versions, PostgreSQL with a vector store, and embedding, BM25, and reranking libraries compatible with Python, available resources, and model licenses. Do not assume libraries or models are installed until installation and tests succeed.
- Calendar and Gmail credentials are configured. A live synthetic Gmail outbox send returned a provider message ID, with inbox receipt unverified. One app-level Calendar creation/removal/local-cancellation sequence completed for a private, attendee-free event; the removal must precede local cancellation. Ambiguous provider recovery and Gmail receipt remain unverified. Do not claim receipt or candidate delivery from provider acceptance alone.
- Real organizational accounts and content, a human-reviewed evaluation reference, and manual screening time are not supplied by the PDF alone. The rest of the application can be developed with synthetic data; do not invent consent for candidate data or a time-saving result.
- The presentation details differ from the earlier local stack choice. This document corrects the impression that `docs/requirements.md` alone covers the slide specifications. The project is now in an independent local `TawzeefAI` repository; local files do not prove that they were pushed or that implementation is complete.
