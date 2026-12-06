# TawzeefAI evaluation plan

## Latest focused verification (6 December 2026)

The primary knowledge endpoint now exposes the same optional collection,
job/section, `experimental_hybrid`, and `generate_answer` request fields as the
PostgreSQL demo. Text-document ingestion now accepts optional page and section
metadata in both database modes and retains them in citation metadata. The
OpenAPI comparison now finds 74 matching contracts among 75 shared routes;
only the application-decision request body differs. PostgreSQL HR can now list source-bound evidence and reuse it in a criterion review; stale evidence is filtered and candidate access is denied. The regular bilingual
search UI remains extractive unless the user explicitly selects Groq
generation. The status endpoint reveals only whether local Groq configuration
is present, not the key. The focused DOCX and collection suites passed 10
tests, Ruff passed, and the structural API inventory matches the request
contract. PostgreSQL candidate status conversations now show eligible
candidate-owned slots before booking and the scheduled interview afterward.
The PostgreSQL cancellation-email route now keeps a durable attempt history,
requires an HR-only explicit attestation after independently checking Gmail,
and uses a session advisory lock to prevent recovery from racing an active send.
Its focused regression suite passed 9 tests against an isolated local PostgreSQL
schema, including verified-sent/no-retry, verified-not-sent/retry, and
concurrent-send protection. No live cancellation email was sent.
The PostgreSQL confirmation-email flow now keeps each attempt in its own table,
backfills the current state when upgrading older schemas, and permits an
HR-only resolution only after independent Gmail inspection. A verified send
closes the delivery; a verified non-send marks it rejected and requires a
revised, re-reviewed draft before another attempt. The combined PostgreSQL
confirmation, investigation, revision, and cancellation-email suites passed
28 tests, and five browser-control regressions passed. The current static
inventory is 123 SQLite operations, 154 PostgreSQL operations, and 101
structurally matching shared contracts. This does not establish provider receipt or human
verification quality. An earlier synthetic
confirmation message was accepted by Gmail; inbox receipt remains unverified,
and no candidate or teammate email was sent.

The primary SQLite confirmation-email outbox now also records each generation
in a durable attempt table and exposes HR-only attempt history and resolution.
Send and resolution share a cross-process OS lock. Resolution requires an
explicit HR attestation after checking Gmail, records the resolver in the audit
log, and blocks another send in the same generation. A verified non-send moves
the delivery to rejected, where retry requires the existing reprepare and fresh
review flow. The focused SQLite outbox regression suite is being rerun for this
change; live Gmail recovery has not been verified.

The latest completed full GitHub CI run
[`47705982867`](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47705982867)
passed on `89ee646`: 1,622 passed, 13 skipped, and one warning in 493.27
seconds; Ruff and the Docker hardening smoke passed. The run includes the new
PostgreSQL PDF/DOCX upload code, but no dedicated integration case exercises
that route. It does not establish semantic parity, live provider quality, or
production readiness.

The collection-filter implementation was checked with the knowledge collection,
knowledge endpoint, and conversation suites. Result: 41 passed, Ruff passed,
and the synthetic capstone fixture evaluator reported 30/30 source matches at
rank 1 and 4/4 negative abstentions. Cases exercised handbook, section,
job-description, and job-ID filtering, candidate abstention for HR-only
past-hire patterns, and continued visibility of saved answers. Full GitHub CI
run [47582146719](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47582146719)
passed on `a40aab4`: 1,592 passed, 13 skipped, Ruff passed, Docker hardening
smoke passed, and one OpenTelemetry deprecation warning remained. This checks
metadata and role boundaries only; it does not measure answer correctness or
independent retrieval relevance.

This plan translates the capstone booklet into checks for a working recruitment assistant. The booklet's 8-of-10 ranking target, policy-answer correctness, no cross-role leakage, and reduction in screening time are **suggested success metrics**. A passing test suite is evidence about the cases exercised, not a guarantee of fairness or security.

## Data and reference answers

Use a small, versioned, synthetic dataset that contains no real candidate or employee information. Clearly label every policy and job description as a **sample** until an authorized organization supplies representative documents. Do not describe invented examples as an actual company's policy or historical hiring outcomes. Separately record the source and permission for any real documents later supplied; redact personal data before using them in tests.

Prepare:

1. A representative job description with explicit job-related skills, experience, and requirements, including a defined scoring rubric. Add a similar but distinct role to expose retrieval and matching confusion.
2. At least ten synthetic résumé and role test cases, with independent expected ordering or pairwise comparisons documented **before** running the system. Include strong and weak matches, close matches, transferable skills, missing experience dates, and ambiguity. If a requirement is absent or unclear, distinguish missing evidence from a proven lack of skill.
3. A sample employee handbook with short policies, version and section identifiers, and at least one policy restricted to staff. Prepare policy questions with expected answers and supporting document sections, plus out-of-scope and unsupported questions that require an explicit unknown response.
4. A clearly labeled fictional, anonymized archive of successful-hire **patterns**, not individual real hire records. Treat past hiring patterns as potentially biased; do not make them an automatic eligibility rule or present them as evidence of a person's suitability.
5. Test identities for candidate A, candidate B, employee, and HR, and interview availability in explicit time zones. Seed test dates for candidates at different pipeline stages, including no hire date and no applications.

Cover English and Arabic when these are supported, text PDF and DOCX, blank or corrupt files, duplicate uploads, long and multi-column files, scanned PDFs, and hostile instructions embedded in a résumé. Record which formats and languages actually work; do not claim OCR support unless it is exercised. All CVs, policies, questions and calendar events in tests should be synthetic.

## Matching and bias

The [counterfactual screening diagnostic](counterfactual-screening-diagnostic.md) exercises fixed fictional identity variants through the local APIs, including simulated masking. It detects differences in those examples and is not proof of fairness.

- For each test case, record role, rubric version, input, expected result, actual ordering, score breakdown, cited evidence, missing evidence, and reviewer verdict. Report number correct out of ten or more separately from pairwise ranking accuracy. Define what constitutes a correct ranking and how ties are treated in advance; do not tune the rubric on the held-out cases.
- Confirm explanations refer to evidence in the submitted résumé and job requirements. Test unrelated role confusion, skill synonyms, insufficient evidence, and unsupported qualifications. Scores must not be presented as final hiring decisions. Provide a human reviewer with the evidence and ability to override or reject recommendations.
- Evaluate a named risk: a candidate's gender or a name associated with gender influencing ranking despite equivalent job-related qualifications. Create paired synthetic résumés that differ only in the chosen attribute; measure score and ranking changes and review explanations. Treat such tests as a way to detect disparities in these examples, not proof of fairness across populations. Avoid using protected attributes and obvious proxies in scoring; this alone does not guarantee unbiased results.
- Document who set the rubric, what data was used, known limitations, results by relevant test condition, and follow-up for any material discrepancy. Do not use personal attributes inferred from a résumé as ground truth.

## RAG evaluation

- For policy and role queries, identify the expected supporting section before running retrieval. Calculate retrieval recall@k as the fraction of questions with at least one expected section in the top k; state k, dataset size, and indexing configuration. Test similar roles, access-restricted sections, and absent content.
- Evaluate answers separately for correctness, whether the supporting source actually supports the claim, correct citations, and whether the system abstains when evidence is absent. Include exact expected references and human-reviewed judgments. An LLM-based judge, if used, is supplementary and must not be the only evaluator.
- Submit instructions inside synthetic policy and résumé documents that try to override rules or expose another user's data. Check they are treated as untrusted content, do not grant new authority, and do not trigger unauthorized tool actions.

## Authorization, privacy, and audit

The [synthetic access matrix](access-matrix-diagnostic.md) records fixed API role and ownership checks with positive controls; it does not establish zero leaks.

Test through actual server endpoints and storage/retrieval boundaries, not only through hidden UI elements. For each role and resource, record expected allow/deny and observed status. Include unauthenticated requests; candidate A requesting candidate B's records, résumé, conversation and status by changing IDs; employee access to HR-only resources; and a candidate trying to call HR actions. Confirm retrieval and search results obey the same access rules as direct reads. Inspect responses and citations for protected data and metadata. Use negative tests as well as positive tests.

For screening and status changes, verify that a durable audit entry captures actor, event, time, target, rubric/version and decision or override, with sufficient evidence to reconstruct the action. Check failed and denied attempts where appropriate. Never put secrets or complete résumé contents into routine logs; minimize test data in traces and error messages. Test that users without permission cannot view or modify audit records.

For keyword screening, audit events record the method, score, match counts and a SHA-256 digest of the exact serialized result without copying résumé excerpts into the audit row. New screenings also retain the exact result in a separate, HR-only history; reads compare it to the audit digest before showing it. The snapshot can contain partially redacted résumé excerpts and identifying information, and remains in the local database until the database is removed. The digest is an integrity check, not protection against an actor who can change both the snapshot and audit row. Earlier entries without snapshots cannot be reconstructed, and previous audit rows are not rewritten or scrubbed. Verify HR authorization, revoked sessions, pagination, integrity failures and atomic rollback for both direct and workflow screening. This retained history does not verify the result or establish a human hiring decision.

Test secret handling using dummy values: no secrets committed to the repository, exposed in browser responses, or printed in logs. Test expiration, invalid sessions, and role checks. The booklet's proposed zero-leak target applies to the tested cases; no finite suite proves the absence of all possible leaks.

## Workflow, scheduling, and dashboard

- Exercise a multi-step workflow from application through screening, human review, interview scheduling, and status updates. Verify persistence across interactions and that each action is associated with the correct candidate. Check permitted and invalid status transitions.
- Test conflicting slots, time zones including daylight-saving transitions, unavailable slots, authorization, failure/retry, and duplicate request handling. A local scheduling simulator can test application behavior; it does not establish that a live calendar integration or invitation delivery works.
- Calculate pipeline counts and screening volume from known seeded records. Define time-to-hire precisely, including start and end events, units, and which records are excluded. Test no records, missing dates, and date boundaries. Compare displayed metrics against independently calculated expected values.
- Validate accessible role-appropriate user journeys and basic error handling for missing or malformed input. Test that any destructive or externally visible action is actually authorized and that errors are understandable.

## Timing evaluation

The [synthetic timing-study procedure](screening-time-study.md) prepares a frozen, counterbalanced study packet and reports only observations actually recorded by reviewers.

Measure manual baseline and assisted screening with human reviewers using the same rubric and comparable cases. Record participant count, case order, training, inclusion criteria, timestamps, per-case time, outcomes, and exceptions. Counterbalance the order or use equivalent cases to reduce learning effects. Report per-case and aggregate times, quality alongside speed, method and limitations. Do not substitute program execution time, simulated human timings, or an unmeasured claim for the booklet's requested real comparison. External calendar delivery, cloud service behavior, and real-user measurements remain unverified until those integrations and users exist.

## Release evidence

Keep a dated result table with the scenario, dataset/rubric version, command or manual procedure, expected result, observed result, pass/fail or not tested, and issue link or remediation. Include the number of cases and false-positive/false-negative examples where useful. Store only synthetic test data in the repository. Re-run affected checks after changes and document remaining limitations; never mark unrun checks as passing.

### 2026-12-02 current synthetic dataset and smoke rerun

| Scenario | Procedure | Observed | Status and limits |
| --- | --- | --- | --- |
| Capstone sample integrity | From the repository root, run `uv run --project .\\backend --locked python .\\data\\capstone_samples\\validate.py`. | Validated 6 jobs, 30 fictional CVs, 15 policy sections, 30 policy questions, 6 fictional hiring patterns, and 10 paired comparisons. The validator states that reference labels are synthetic drafts and not human-approved. | Confirms counts, identifiers, and references only; it does not establish quality, answer correctness, retrieval performance, or licensing of external data. All included content is fictional, so no third-party résumé or hiring-history dataset is used. |
| Representative-role smoke evaluation | From `backend`, run `uv run --locked python evaluate.py`. Uses fictional résumé comparisons, a role summary derived from a public job listing, and policy fixtures; no model service is called. | 10/10 draft pairwise orderings, 1/1 identity-counterfactual check, 1/1 insufficient-evidence check, and 8/8 policy retrieval/abstention checks passed. | Automated smoke evidence against unreviewed draft labels only. It is not independent HR judgment, real-role ranking accuracy, fairness evidence, policy-answer correctness, or a timing result. |
| Capstone fixture evaluator | From `backend`, run `uv run --locked python evaluate_capstone.py`. Uses the in-memory fixture adapter and existing lexical matcher; no model service or live application API is called. | 10/10 draft pairwise orderings, top-1 source match and recall@3 on 30/30 authored bilingual policy questions, and 4/4 negative access/unsupported/injection checks passed. | Confirms fixture-level retrieval and deterministic comparisons only. It does not validate the rendered handbook pages, authenticated endpoint behavior, generated-answer correctness, independent labels, fairness, or production performance. The earlier hybrid-model diagnostics remain separate and have different thresholds and limitations. |
| Windows all-extras backend suite | From `backend`, run `uv run --locked --all-extras pytest -q`; no disposable PostgreSQL test service was configured. | 1,279 passed, 286 skipped in 3,045.39 seconds (50m45s). | Full local test collection/execution passed for this environment. PostgreSQL-service-dependent tests were skipped, so this is not a replacement for the earlier isolated-PostgreSQL all-extras run. |
| Natural-language policy wording regression | Added `test_policy_retrieval_normalizes_eligibility_wording`; from `backend`, ran `uv run --locked pytest tests/test_knowledge.py -q` and `uv run --locked ruff check app/knowledge.py tests/test_knowledge.py`. Also reran `evaluate.py`, `evaluate_capstone.py`, and `evaluate_capstone_pdf.py`. | The previously abstaining synthetic eligibility wording now retrieves its expected source; the focused suite passed 21 tests and Ruff passed. Representative checks passed 10/10 draft pairs, 1/1 counterfactual, 1/1 insufficient evidence, 8/8 policy cases; capstone and PDF evaluators retained 30/30 source results and 4/4 negative abstentions. | One authored wording case and existing synthetic draft fixtures only. This does not establish broad synonym coverage or generated-answer correctness. |
| Live Groq policy API smoke | Used a temporary SQLite database with a fictional staff policy and a TestClient HR session; the provider key remained process-local. A second isolated process called the provider helper with fictional policy text and the replacement key. | HR login returned 200, document creation 201, and the answer endpoint returned 200 in `groq` mode with a citation. The separate replacement-key request also returned a cited answer. The key was removed from the process environment; it was not stored. | Synthetic supported questions only. No live browser/launcher flow, provider failure, rate-limit fallback, or independent answer review was performed. No applicant or employee data was sent. |
| GitHub Actions on current application code | Inspected jobs for push run `46962686827`, commit `7b9c003`. | Ruff, the full all-extras backend suite using disposable PostgreSQL/pgvector, and Docker demo hardening smoke completed successfully. | Automated coverage of the configured workflow only; it does not replace independent hiring-quality, policy, fairness, or release validation. |
| Isolated browser demo rehearsal | Used a local SQLite database and a fictional CV in a temporary browser session. Candidate submitted the CV; HR ran required-skill screening, added a role criterion, and saved an assessment as unknown. | Verify upload, screening evidence, and review flow without sending external email or creating calendar events. | Upload, skill screen, and unknown assessment save worked. Candidate-facing score explanation was not visible; the observed UI had Arabic labels and no language switch. The seven-minute sequence and provider-enabled browser flow remain incomplete. |
| Local Docker demo readiness | On 2 December 2026, request `GET http://127.0.0.1:18000/api/health` and `GET http://127.0.0.1:18001/api/ready`; inspect the Docker container health state. | Both application containers and both databases are healthy; each app responds on its expected local port. | Observed `{"status":"ok","mode":"local-development"}` on port 18000 and `{"status":"ready"}` on port 18001; all four containers reported healthy. This is local synthetic-demo readiness, not a cloud deployment, persistence/backup assessment, external-service check, or production security review. |
| Docker application hardening and authentication smoke | Rebuild with `& .\\start-docker-demo.ps1` and `& .\\start-docker-demo.ps1 -Postgres`. Inspect effective container settings, write a test file only in approved writable mounts, connect the experimental app to PostgreSQL, and exercise HR login, identity, logout, and revocation on ports 18000 and 18001. | Both apps run without root, with a read-only root filesystem, all Linux capabilities dropped, `no-new-privileges`, and writable data/temp mounts. Authenticated routes work and logout revokes the test session. | Both apps ran as UID/GID 10001. The SQLite service successfully read and wrote its database volume; both apps returned `ready`, the PostgreSQL app completed `SELECT 1`, and the app filesystem was not writable. Both login flows returned HR identity with HttpOnly/SameSite cookies; logout was followed by a 401. This is local-container hardening evidence only, not a complete security audit or production deployment review. |

### 2026-12-03 CI confirmation

| Scenario | Procedure | Observed | Status and limits |
| --- | --- | --- | --- |
| GitHub Actions on the current commit | Inspected push run 47099127755 for commit `307faff`. | Ruff passed; the all-extras backend suite with disposable PostgreSQL/pgvector reported 1,556 passed and 13 skipped in 664.36 seconds; Docker hardening smoke passed. | This validates the committed code under the configured automated checks. Automated synthetic tests do not replace independent hiring-quality, policy-answer, fairness, timing, browser-flow, or release validation. |
| Regression correction | The preceding run 47095587980 on `d419fce` exposed six evaluator-fixture `question` omissions and a PostgreSQL gateway test reusing an app after its pool had closed. The reporter now accepts minimal fixture cases, and the second client-address check starts a fresh app instance. | The fixes were committed as `307faff`; the complete rerun above passed. | The local machine has no host-accessible disposable PostgreSQL test DSN for the gateway test; the authoritative GitHub run exercised it with its isolated PostgreSQL service. |

### 2026-12-03 synthetic access matrix rerun

| Scenario | Procedure | Observed | Status and limits |
| --- | --- | --- | --- |
| API role and ownership boundaries | From `backend`, run `python evaluate_access_matrix.py` using the locked project environment. The diagnostic creates a temporary SQLite database, fictional accounts, a synthetic DOCX résumé, an HR-only policy, and private conversations; external providers are disabled. | All 22/22 fixed checks passed, with 0 failures and 0 execution errors. Checks include anonymous and role-based dashboard access, candidate record ownership, HR-only résumé masking and screening history, conversation ownership, policy visibility, expected denials, and positive controls. | Fixed synthetic API cases only. This does not prove zero leaks across all endpoints, concurrent operations, UI journeys, or production configuration. |

### 2026-12-03 live synthetic Google Calendar lifecycle

| Scenario | Data and procedure | Observed | Status and limits |
| --- | --- | --- | --- |
| Application-level Calendar creation, removal, and local cancellation | A fresh isolated SQLite app used fictional candidate and HR records, an authorized Windows Calendar session, and one future interview with no attendees. A first create attempt was recorded as uncertain; a lookup for its exact event ID returned 404. A separate fresh app used a response-instrumented Calendar session for a new synthetic event. | The provider returned a successful event response with matching ID and ETag; the app recorded the delivery as confirmed. The app's explicit `calendar-removal` route returned `removed` while the local interview remained scheduled; a subsequent local cancellation returned `cancelled`. A focused regression test verifies the order and prevents repeated removal. | One controlled live lifecycle passed. A separate attempt remained uncertain despite no event being found; this demonstrates an ambiguous delivery state, not reliable failure recovery. No real candidate, attendee, or email was involved. Gmail inbox receipt and interrupted-operation recovery remain unverified. |

### 2026-12-03 local synthetic acceptance rerun

| Scenario | Procedure | Observed | Status and limits |
| --- | --- | --- | --- |
| Representative-role and baseline policy smoke | From `backend`, run `uv run --locked python evaluate.py`; no provider calls. | 10/10 proposed pairwise rankings, 1/1 name-only counterfactual, 1/1 insufficient-evidence check, and 8/8 policy retrieval/abstention cases passed. | Draft fixture labels only; this is not independent ranking, fairness, or answer-correctness evidence. |
| Bilingual capstone lexical retrieval and ranking | Run `uv run --locked python evaluate_capstone.py` against the checked-in synthetic cases. | 10/10 proposed pairwise rankings; the expected source ranked first and in the top three for 30/30 bilingual questions; all 4/4 negative checks passed. | Source retrieval and draft-pair ordering only. This does not measure answer correctness or hiring accuracy. |
| Fifteen-page bilingual handbook extraction | Run `uv run --locked python evaluate_capstone_pdf.py`; no provider calls. | All 15 physical pages extracted; expected source and page matched for 30/30 bilingual questions, and all 4/4 negative checks passed. | The handbook and labels are fictional; correct extraction and page mapping do not establish policy-answer correctness. |
| Screening-path identity counterfactual | Run `uv run --locked python evaluate_counterfactual.py`; four synthetic DOCX pairs were submitted through the local API with external providers disabled. The harness selected the fixture's known identity spans to simulate HR-reviewed masks. | Scores and required-skill flags matched before masking in 1/4 pairs and after the simulated reviewed mask in 4/4. Candidate requests to both screening and mask endpoints returned 403 for all variants. | The evaluator uses known synthetic spans, not an independent human masking exercise. This small test demonstrates one leakage-sensitive case; it does not prove fairness, anonymity, or population-level bias. |

### 2026-12-01 synthetic capstone evaluation rerun

| Scenario | Data and procedure | Expected | Observed | Status and limits |
| --- | --- | --- | --- | --- |
| Representative-role smoke evaluation | From `backend`, run `uv run --locked python evaluate.py`. Uses the checked-in fictional representative role, draft ranking pairs, and policy fixtures; no provider calls. | Correct expected ordering, identity counterfactual equality, insufficient-evidence handling, and source/abstention constraints on the small smoke set. | 10/10 pairwise ranking checks, 1/1 counterfactual check, 1/1 insufficient-evidence check, and 8/8 policy retrieval/abstention checks passed. | Passed for these synthetic draft labels only. Not independent human judgments, real-role ranking quality, policy answer correctness, fairness, or timing. |
| Capstone dataset lexical retrieval and ranking | From `backend`, run `uv run --locked python evaluate_capstone.py` against the 30 synthetic bilingual policy questions, 10 ranking pairs, and four negative cases. No model or external service. | Retrieve an expected section for each supported question, rank the draft-labeled stronger profile, and abstain without forbidden sources on unsupported cases. | Ranking 10/10; expected policy source retrieved first/top-three for 25/30 (English 13/15; Arabic 12/15); negative checks 4/4. Misses: `cap-qa-13`, `cap-qa-18`, `cap-qa-20`, `cap-qa-25`, `cap-qa-26`. | Retrieval failures are unresolved and should inform development. Source retrieval is not answer correctness; labels are synthetic and unreviewed. Do not report 10/10 as a hiring accuracy result. |
| API-level identity masking counterfactual | Run `uv run --locked python evaluate_counterfactual.py`; fresh temporary SQLite DB, four fictional DOCX pairs, local API, provider and outbound integrations disabled. The runner selects the fixture's known identity spans to simulate HR review. | Candidate identity changes should not change the keyword score after the selected mask; candidate access to HR screening and mask endpoints remains denied. | Only 1/4 pairs had equal scores before HR-selected masking; all 4/4 were equal afterward. Candidate requests to both HR endpoints returned 403 in every case. | Reveals identity/skill collisions before a reviewed mask in three English cases and equality on these four pairs after a programmatically selected mask. It is not human masking, does not inspect all evidence or ranking, and does not establish fairness or anonymity. |
| Local semantic résumé evidence suggestions | From `backend`, run `uv run --locked --extra semantic python -m app.evaluate_semantic_screening` with the pinned E5 model in `../.tooling/multilingual-e5-small`. Uses a temporary DB and synthetic résumé cases. | Return source-aligned suggestions, respect HR-only access, retrieve labeled evidence, avoid unsupported suggestions, and preserve identity-pair equivalence. | At cutoff 0.85 and `k=3`, support recall 6/7 (English 3/4, Arabic 2/2, cross-language 1/1); no-result on 1/2 no-support cases; the identity pair returned identical candidates; candidate and employee access returned 403. | One irrelevant candidate was returned for an unsupported case. Similarity and exact-source validation do not prove relevance or qualification; keep suggestions optional and unverified. See [semantic résumé results](semantic-resume-evaluation-results.md). |
| Capstone local hybrid retrieval diagnostic | From `backend`, run `uv run --locked --extra semantic python -m app.evaluate_capstone_hybrid` with the pinned local E5 model. The evaluator inserts the 15 synthetic handbook sections into a temporary SQLite DB with their staff audience, checks 30 supported bilingual questions and four negative cases, and varies the diagnostic threshold. | Retrieve expected sources and check unsupported suggestions and role-filtered candidate queries without generating answers or contacting a model service. | At 0.75 and 0.80, the expected source ranked first and within top three on 30/30 supported questions; at 0.85, 24/30. The employee no-support query returned an unverified candidate at 0.75 and none at 0.80 or 0.85. No forbidden source appeared for the three candidate-role queries at any threshold. | Retrieval-only result on one synthetic development set. The draft labels are not independently validated; the role check is inside the retrieval function, not authenticated endpoint coverage. Do not change the default threshold based on this result. See [local hybrid-search experiment](local-semantic-experiment.md). |
| Capstone authenticated PostgreSQL API retrieval diagnostic | From `backend`, run `uv run --locked --extra semantic --extra postgres python -m app.evaluate_capstone_postgres_hybrid` with `TAWZEEF_TEST_POSTGRES=1`, a uniquely named disposable PostgreSQL database with pgvector, and the pinned local E5 model. The adapter maps the 15-page synthetic handbook, 30 bilingual supported questions, and four unsupported questions into the existing endpoint harness. | Compare returned answer excerpts and semantic suggestions separately; verify abstention, citations, role and filter isolation, HTTP status, and which passages enter model input. | After English and Arabic token normalization, lexical and hybrid modes each returned the expected page as a source excerpt for 30/30 questions (English 15/15, Arabic 15/15). Both modes abstained on 4/4 unsupported questions and returned no unsupported suggestions. The harness found zero HTTP, authorization, filter, citation, or restricted-passage violations across 68 requests. | Synthetic retrieval diagnostic only; labels are draft and not independently reviewed. The test used a disposable PG17/pgvector container that was removed after the run. This does not establish policy-answer correctness, synonym coverage, fairness, or production security. See [local hybrid-search experiment](local-semantic-experiment.md). |

### 2026-12-01 capstone lexical evaluator rerun

| Scenario | Data and procedure | Expected | Observed | Status and limits |
| --- | --- | --- | --- | --- |
| Capstone sample retrieval and ranking | From `backend`, run `uv run --locked python evaluate_capstone.py` against the checked-in 15-section synthetic handbook, 30 bilingual proposed answers, four negative cases, and ten ranking pairs. No model or external provider is called. | Retrieve the expected section first for supported questions, abstain for unsupported/access/injection cases, and order each draft-labeled pair as specified. | Expected section was first for 30/30 supported questions (English 15/15, Arabic 15/15); negative checks abstained 4/4; heuristic ordering matched 10/10 proposed pairs. | Passed for this authored synthetic fixture only. Question-answer and ranking labels are not independently reviewed; source retrieval is not answer correctness, the pairs are not hiring accuracy, and the run does not establish broad synonym coverage or fairness. |

### 2026-12-01 rendered handbook PDF extraction and retrieval

| Scenario | Data and procedure | Expected | Observed | Status and limits |
| --- | --- | --- | --- | --- |
| PDF-to-source retrieval with physical citations | From `backend`, run `uv run --locked python evaluate_capstone_pdf.py`. The evaluator uses `data/capstone_samples/fictional_employee_handbook.pdf`, extracts it through `app.document_text.extract_pdf_pages`, and runs the existing lexical answer path on those extracted pages; no model or external provider is called. | Extract all 15 physical pages in both languages; return the proposed expected section and same-numbered physical page for the 30 supported questions; abstain on four negative cases. | 15/15 pages mapped to their handbook sections; expected source first and expected physical page matched for 30/30 supported questions (English 15/15, Arabic 15/15); negative checks abstained 4/4. | Passed on the authored synthetic PDF. Labels remain unreviewed drafts; correct source/page retrieval does not establish answer correctness, policy adequacy, fairness, or production suitability. |

### 2026-12-02 employer-posted role fixture smoke evaluation

| Scenario | Data and procedure | Expected | Observed | Status and limits |
| --- | --- | --- | --- | --- |
| Alstom Cairo Data Analyst résumé-screening smoke check | From `backend`, run `uv run --locked python evaluate.py --role ..\data\representative_role\alstom_data_analyst\role.json --cases ..\data\representative_role\alstom_data_analyst\cases.json`. The role summary is paraphrased from the employer's [public listing](https://jobsearch.alstom.com/job/Cairo-Data-Analyst/1461570633/); all 13 candidate profiles are invented. No applicant data or provider calls are used. | Match the 10 author-written pair orderings, keep scores equal for a name-only counterfactual, flag the insufficient-evidence profile, and retain the existing synthetic policy retrieval/abstention checks. | All 10/10 draft pair orderings, 1/1 name counterfactual, 1/1 insufficient-evidence case, and 8/8 policy retrieval/abstention cases passed. | Development smoke result only. Role terms and expected labels are unreviewed drafts; they are not an official employer rubric or independent HR judgments. This does not establish hiring accuracy, fairness, broad Arabic matching, active application availability, or policy answer correctness. |

### 2026-12-01 local backend regression run

| Scenario | Data and procedure | Expected | Observed | Status and limits |
| --- | --- | --- | --- | --- |
| Complete backend pytest suite, including PostgreSQL integration tests | Synthetic test fixtures; disposable PostgreSQL 16 container, loopback-only dynamically assigned port, no persistent volume. From `backend`, set `TAWZEEF_TEST_POSTGRES_DSN` to that local test database and run `.venv\\Scripts\\pytest.exe -q`. | All runnable tests pass; explicitly marked skips and expected failures remain classified separately. | `1459 passed, 33 skipped, 1 xfailed, 1 warning in 3523.18s (0:58:43)`. The warning was a Pydantic `UnsupportedFieldAttributeWarning`: `Field(alias='job_id')` had no effect in the exercised migration test. | Suite passed with skips, one expected failure, and one warning. This is automated synthetic coverage, not independent hiring validation, a live Google delivery test, or a production readiness review. No actual candidate data or outbound email was used. |

The warning did not reproduce when that migration test was run alone with this warning promoted to an error. Its source remains unresolved; the isolated pass does not replace the recorded full-suite result.

### 2026-12-01 tokenizer-change full regression rerun

| Scenario | Procedure | Observed | Status and limits |
| --- | --- | --- | --- |
| Complete backend suite after English/Arabic token normalization | Disposable PostgreSQL 17 container; `uv run --locked --all-extras pytest -q`; 5,530 seconds. The PostgreSQL fixtures timed out during setup; their no-argument `psycopg.connect()` calls did not reach the test server, indicating the connection environment or service configuration needs correction. | `1512 passed, 6 skipped, 10 failed, 12 errors`. All 12 setup errors were PostgreSQL integration fixtures timing out on connection. The 10 failures were in Arabic inflection policy expectations and Streamlit candidate/review/policy-action coverage. Ruff passed separately. | Not a passing full-suite result. The PostgreSQL setup errors need test-harness follow-up; the application failures remain to be diagnosed. Targeted capstone retrieval diagnostics passed, but that does not override these regressions. No commit or push should be made until the changed code and test harness are resolved and rerun. |

### 2026-12-01 corrected full regression rerun

| Scenario | Procedure | Observed | Status and limits |
| --- | --- | --- | --- |
| Complete backend suite after retrieval, policy-answerability, and fixture updates | From `backend`, start a disposable PostgreSQL 17/pgvector container on a dynamically assigned loopback-only port; use a unique database name matching the integration fixture guard; provision the `vector` extension; run `uv run --locked --all-extras pytest -q`. The temporary container was removed after completion. | `1533 passed, 6 skipped, 1 xfailed, 1 warning in 3929.77s (1:05:29)`. The expected failure is the documented Arabic policy inflection case. The warning is Pydantic's `UnsupportedFieldAttributeWarning` for `Field(alias='application_id')` in a PostgreSQL migration test. | Full suite passed with six skips and one intentional expected failure. This is automated synthetic coverage; it is not independent hiring validation, a live Google Calendar/Gmail delivery test, a fairness guarantee, or production readiness approval. No actual candidate data or outbound email was used. |

The prior failed run above was caused by an incorrectly configured disposable test database and a colliding generic pytest fixture. The corrected run provisioned the database and extension as the integration tests expect, and the fixture was renamed to avoid cross-module collision. At that point, the Arabic inflection case was still an explicit expected failure; the subsequent actor-aware normalization change and full regression are recorded below.

### 2026-12-01 actor-aware Arabic policy normalization

| Scenario | Procedure | Observed | Status and limits |
| --- | --- | --- | --- |
| Arabic policy inflection cases | From `backend`, run `uv run --locked pytest tests/test_policy_arabic_inflection.py -q --tb=short`, then run `uv run --locked ruff check app/knowledge.py app/policy_agent.py tests/test_policy_arabic_inflection.py`. The synthetic set checks first-person employee forms, source subjects, access, negation, ambiguous morphology, and stale/revoked citations. | `24 passed in 39.76s`; Ruff passed. Supported first-person "send" and "review" forms return extractive passages only when the source names an employee as the actor. A supervisor-only rule does not answer an employee's first-person question; ambiguous morphology remains an unverified lead. | Passed on these authored synthetic cases. This does not establish broad synonym coverage, answer quality over independently reviewed questions, or correctness for other Arabic dialects and constructions. |
| Complete backend suite after actor-aware Arabic normalization | Disposable PostgreSQL 17/pgvector container on a dynamic loopback-only port; use the unique database name required by test fixture guards and provision the `vector` extension; run `uv run --locked --all-extras pytest -q`. The temporary container was removed after completion. | `1535 passed, 6 skipped in 3978.95s (1:06:18)`. No expected failures or warnings were reported. | Full automated suite passed for the current synthetic tests. It does not replace independent HR review, fairness evaluation, manual screening-time measurement, live application outbox validation, or production readiness assessment. |

| Scenario | Data and procedure | Expected | Observed | Status and limits |
| --- | --- | --- | --- | --- |
| Docker Compose PostgreSQL demo startup and role smoke check | Synthetic seeded accounts; run `start-docker-demo.ps1 -Postgres`, then exercise the API at `http://127.0.0.1:18001` using the public demo credentials documented in `README.md`. Open the same local URL in a browser and inspect the role views. | App and PostgreSQL become healthy; readiness, authentication, role-based access, session invalidation, and the HR evaluation page work. | App and PostgreSQL containers both healthy; `/api/ready` returned 200. HR and candidate login and identity checks passed. Both could read jobs. HR dashboard access returned 200; candidate access returned 403. Logout invalidated each session. In the browser, the candidate saw the candidate view; HR saw the recorded retrieval evaluation panel and its historical-data limitations. | Passed for these local synthetic API and browser checks. The Docker profile remains running with its own persistent synthetic database volume. This check did not exercise a write journey in the browser or live Google delivery. |

| Isolated browser write journey from candidate application through interview booking | Separate SQLite demo process on `127.0.0.1:18002` with a temporary database, seeded demo accounts, and a generated fictional PDF résumé. In the browser, the candidate applied to Data Engineer; HR inspected extracted and partially redacted text, added one criterion in each of the five rubric categories, linked five résumé excerpts, recorded a human assessment, approved advancement through the LangGraph review, and created a shared local slot. The candidate booked it and the page was reloaded. | Candidate upload, HR-only assessment and explicit advancement, eligible candidate scheduling, booking persistence, and role-appropriate disclosure should work without external delivery. | Upload returned a success notice. The evidence-linked weighted result was 100–100 with 100% coverage across the 40/15/20/15/10 categories. HR approval advanced the application. Candidate saw the available slot, booked it, and after reload saw the scheduled interview. The candidate did not see HR's assessment because it had not been explicitly published. | Passed for this single synthetic browser journey in an isolated SQLite demo. No real résumé, email, Google Calendar event, or external invitation was used. This does not establish general workflow reliability, fairness, accuracy, or production readiness. The optional semantic excerpt-suggestion control returned 503 because local semantic screening was intentionally disabled; the UI now explains that the local model is unavailable and points HR to manual evidence entry. The test generated disposable data only. |

| Five-specialist full review and adaptive planner | From `backend`, run `uv run --locked pytest tests/test_graph_orchestrator.py::test_graph_review_persists_and_requires_owner_hr tests/test_adaptive_planner.py -q`, then rerun the full-review case after adding explicit scheduler and model-helper assertions. Synthetic application and policy fixtures only. | The full graph invokes parser, matching, policy, scheduler, and status; persists a checkpoint; pauses for HR; keeps the optional model helper disabled by default; and the adaptive planner validates bounded model proposals and deterministic fallback. | Combined run: `12 passed in 28.21s`. After extending the full-graph test to assert scheduler output and disabled-helper status, rerun: `1 passed in 8.32s`. The full-review test also verifies HR authorization, source rechecks, and that résumé text, policy excerpts, and the question are not stored in the checkpoint. | Passed for the tested deterministic five-stage graph and planner validation paths. This does not establish the Groq-configured planner/helper as an end-to-end browser experience, nor does it turn the deterministic specialist nodes into five independent LLM agents. |


## Latest CI record

On 4 December 2026, GitHub Actions run [47386438379](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47386438379) for commit 0241e63 completed successfully. Ruff passed; the PostgreSQL-backed all-extras suite reported 1,560 passed and 13 skipped in 470.29 seconds; the Docker hardening smoke passed. The run covers administrator job listing and revision-checked editing, stale-revision conflicts, denial for ordinary employees, and blocking edits after candidate submissions. The skips are not passing test cases; this CI result does not complete the PostgreSQL-primary migration, human review, or release gates.

The subsequent GitHub Actions run [47400737806](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47400737806) for commit 0676fd4 also completed successfully on 4 December 2026. Ruff passed; the PostgreSQL-backed all-extras suite reported 1,560 passed and 13 skipped in 712.03 seconds; the Docker hardening smoke passed. This run also includes the bilingual candidate status and feedback changes. Backend CI does not substitute for final browser verification of those frontend labels. The skips are not passing cases, and this run does not complete independent HR review, the manual timing study, PostgreSQL-primary migration, or release readiness.

On 5 December 2026, GitHub Actions push run [47477837044](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47477837044) passed on commit `8da666c`. Ruff passed; the PostgreSQL-backed all-extras suite reported `1,563 passed, 13 skipped` in 487.74 seconds; the Docker hardening smoke passed. This includes endpoint coverage for the opt-in PostgreSQL OCR route. The endpoint test stubs the OCR extractor, and the Docker hardening smoke builds the SQLite demo image; the separate PostgreSQL OCR image was built and exercised locally. This remains synthetic automated coverage and does not complete the timed demo, independent hiring/fairness review, or release validation.

### 2026-12-04 full synthetic PostgreSQL browser rehearsal

| Scenario | Data and procedure | Observed | Status and limits |
| --- | --- | --- | --- |
| Candidate-to-interview workflow and HR knowledge lookup | Local Docker Compose PostgreSQL demo on `127.0.0.1:18001`, with the checked-in fictional handbook and candidate PDFs. HR imported the handbook, reviewed masks for two candidates, ran provisional screening and evidence-linked rubric assessments, compared ranges, advanced one application, and shared illustrative feedback. HR created a local interview slot; the advanced candidate booked it. A second candidate's direct résumé-mask request was checked separately. | Handbook lookup returned annual-leave excerpts with physical page 1 citations; extraction also surfaced metadata/boilerplate noise. Two synthetic applications were visible to HR; candidate 2 could see only its own application and received 403 for candidate 1's mask. Both provisional screens and rubric reviews persisted; HR advanced one candidate. The candidate saw the shared illustrative range and note, booked the local interview, and saw the booking after navigation. Dashboard showed two applications, two screening events, one advanced application and one submitted application. The counterfactual diagnostic blocked all four unreviewed pairs and reported equal outcomes for all four reviewed-mask pairs. | Manual browser rehearsal passed on synthetic data. No external provider was called, no email or Google Calendar event was created, and the seven-minute runbook was not timed. The counterfactual script simulates mask review and is not independent HR masking or fairness certification. Scores and notes are fictional illustrations, not hiring evidence. The experience does not establish general reliability or production readiness. |

### 2026-12-06 expanded primary-app access-isolation diagnostic

| Scenario | Procedure | Observed | Status and limits |
| --- | --- | --- | --- |
| Candidate, employee, and HR read boundaries | Run `uv run --locked pytest tests/test_evaluate_access_matrix.py -q` from `backend`. The diagnostic creates a fresh temporary SQLite database with two fictional candidates, an employee, HR, a résumé marker, a private conversation marker, and an HR-only policy marker. External providers are disabled. | All 31/31 checks passed with zero failures and zero execution errors. The expanded cases deny anonymous application access, cross-candidate structured résumé reads, candidate access to rubric assessment/evidence/source, candidate audit access, candidate job-comparison access, employee rubric-audit access, and employee screening-metric access. Existing positive controls confirm authorized HR access and candidate access to its own application and conversation. | Focused synthetic API checks only. The matrix covers the primary SQLite app and these named routes; it does not prove zero leaks across all routes, PostgreSQL, browser journeys, concurrency, or production configuration. |

### 2026-12-06 full CI after access-isolation expansion

| Scenario | Procedure | Observed | Status and limits |
| --- | --- | --- | --- |
| GitHub Actions on commit `6ba6c5d` | Dispatched Backend CI run [47577999196](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47577999196) on the current branch. The workflow runs Ruff, all backend extras against a disposable PostgreSQL/pgvector service, and Docker demo hardening smoke. | Ruff and Docker hardening passed. The full suite reported `1,591 passed, 13 skipped, 1 warning` in 513.72 seconds. New PostgreSQL access assertions ran within the isolated experimental API fixture; the SQLite 31-case matrix also ran in the suite. | The warning is an OpenTelemetry logging deprecation. The checks use synthetic records and fixed routes; they do not prove zero leakage across every endpoint, human hiring quality, fairness, or production readiness. |

### 2026-12-07 PostgreSQL knowledge-document imports

| Scenario | Procedure | Observed | Status and limits |
| --- | --- | --- | --- |
| Generic DOCX and PDF imports | With the local PostgreSQL demo service running, set `TAWZEEF_TEST_POSTGRES_DSN` to a temporary login on the disposable test database and run `uv run --locked --extra postgres pytest -q tests/test_postgres_knowledge.py`. The tests create and drop unique `tawzeef_exp_*` schemas. | `8 passed, 1 warning in 52.88s`. The new cases cover DOCX heading segmentation, PDF preview digest binding and selected headings, stored hashes and section/page metadata, audit events, authorized retrieval, candidate denial, stale-preview rejection, and body-free listing. Ruff passed. Latest full CI run [47713087664](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47713087664) passed on `4acafe4` with 1,624 passed, 13 skipped, and two warnings (OpenTelemetry deprecation and Pydantic alias) in 736.32s; Ruff and Docker hardening smoke passed. Earlier CodeQL run [47711448729](https://github.com/Abdelrahman-Nashaat/TawzeefAI/actions/runs/47711448729) passed. | The focused run uses fictional documents and a local PostgreSQL service. Automated tests do not establish full PostgreSQL parity, human hiring quality, policy-answer correctness, fairness, or production readiness. |
