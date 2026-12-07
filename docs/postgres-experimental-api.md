# Experimental PostgreSQL API

## Account administration

The PostgreSQL app keeps account administration as a capability separate from
recruitment roles. Public synthetic demo accounts are not administrators. A
local instance can also start without sample users or jobs:

```powershell
.\start-postgres-demo.ps1 -NoDemo -Port 18080
```

Use a new, disposable PostgreSQL database and schema for this experimental
slice. `TAWZEEF_POSTGRES_DSN` and `TAWZEEF_POSTGRES_SCHEMA` must be configured in
the process environment before running the script. The no-demo schema does not
contain the public `candidate`, `candidate2`, `employee`, or `hr` accounts or
the bundled sample jobs. Its schema marker prevents switching an initialized
schema between demo and no-demo modes. Existing version-1 demo schemas are
migrated additively and remain marked as demo schemas.

After the no-demo server has initialized its schema, bootstrap the first
administrator from another PowerShell terminal in the repository's `backend`
directory. Set the same private DSN and schema in that process, then run:

```powershell
uv run --locked --extra postgres python -m app.postgres_admin_users --username localadmin --display-name "Local Admin"
```

The interactive command securely prompts twice for a new password, creates an
employee account, grants account-admin capability once, and records the
bootstrap in the account audit log. It refuses to create another administrator
if one already exists. An administrator can create accounts, change roles and
active/admin status, reset passwords, and review account-management audit
events in the PostgreSQL browser interface. Create an HR account first; HR can
then create jobs and import authorized knowledge documents.
Changes revoke the affected account's sessions; the last active administrator
cannot be disabled or demoted. Account administration does not grant HR access
to candidate records. This is local experimental functionality and is not a
production identity or access-management service. No-demo startup removes
demo seeding only; this API remains an incomplete experimental PostgreSQL slice
and does not replace the SQLite primary application.

The HR browser includes a recorded retrieval evaluation panel. It reads only the
aggregate counts from the bundled, dated synthetic development diagnostic and
labels that run as historical: it predates this application revision. These
counts measure source retrieval and abstention on those cases, not generated
answer accuracy, a held-out benchmark, or current production performance.
Candidates and employees cannot access the evaluation endpoint. If the report
is missing or invalid, the panel reports an error rather than inventing results.

HR can request local skill-evidence suggestions from the rubric view, or with
`POST /api/applications/{id}/semantic-skill-suggestions` and
`{"confirmed":true}`. Set `TAWZEEF_ENABLE_SEMANTIC_SCREENING=1` and
`TAWZEEF_EMBEDDING_MODEL_DIR` to the pinned model directory to enable it; see
`local-semantic-experiment.md` for model setup. The
endpoint releases the database while inference runs and rejects the result if
the source, job, account, or session changes. It does not persist scores or
make decisions. Similarity is an unverified lead, and incomplete masking may
leave identifying information in excerpts; use synthetic data only. A missing
suggestion does not prove a skill is absent.
When a completed adaptive review includes the matching stage, HR can separately
request those same local suggestions within the review. The browser reopens the
review after inference and discards the suggestions if it has become stale or
closed. The suggestions are ephemeral: they are not a LangGraph stage, are not
saved with the review or checkpoint, and are not used to approve a decision.

An HR user can create an adaptive, resumable review with
`POST /api/applications/{id}/adaptive-review-preparations`. This uses the same
payload and HR approval actions as resumable review, with optional
`"model_plan": true`. A validated plan chooses a bounded sequence of existing
read-only parser, rubric-status, application-status, and availability stages;
an explicitly supplied policy question adds the policy stage. The plan, source
and completed stages are returned and persisted; each stage has its own
transaction. Reopening uses the existing draft endpoint, and approval and
discard use the existing resume endpoint. The model is opt-in, requires the
PostgreSQL Groq configuration, and sees only bounded status facts; invalid
or unavailable model plans use a labeled deterministic fallback. Decisions,
slot creation and offers remain behind the existing explicit HR approval.
The last selected stage combines the completed stages' bounded status facts
into a lifecycle-specific next review suggestion. The suggestion is persisted,
shown when reopened, and rechecked against the current review at approval; it
does not itself execute an action or establish that a candidate qualifies.

This API is an incremental synthetic-data experiment, not full autonomous
multi-agent behavior. Planning first reads matching and status; after selection,
the safety snapshot recomputes the selected specialist outputs before each
stage and approval. The matching specialist reads the current human rubric
rather than generating a new score. The HR browser offers deterministic and
optional model-planned adaptive reviews. The model option asks for confirmation
before sending bounded status facts, and the displayed plan identifies whether
it came from the model or a deterministic fallback.
HR can optionally include a local keyword-matching preview in an adaptive review.
The matching specialist applies the same conservative keyword tool used by the
separate screening endpoint to the masked synthetic résumé and returns evidence
leads for HR. This is not a verified qualification, a weighted rubric, or an
assessment; it does not save a screen or make a decision. Masking is incomplete
and excerpts may still identify the person. The preview is recomputed for source
checks and no résumé excerpts are placed in the checkpoint. Existing reviews
retain their earlier behavior; a current human rubric remains required for an
advance proposal. The same feature is available using `"keyword_preview": true`
in the adaptive-review request.
When the preview is requested, the server adds parsing and matching to the
validated plan if the planner omitted them; the displayed source names the
planner used before these required additions.
One synthetic counterfactual test changes two labeled name and gender fields
while holding a résumé's evidence constant. The two keyword previews matched,
and the test did not find its exact synthetic identity or evidence strings in
the three LangGraph checkpoint storage tables. This narrow test does not cover
unlabeled identifiers, proxies, all document formats, or other protected fields;
it does not establish fairness or complete privacy. Checkpoint digests may be
guessable, and the HR preview itself can still contain identifying information.
Output is a review aid and the existing warnings about unverified matching,
external model reliability, and sensitive data remain applicable.

HR can check `GET /api/applications/{id}/duplicates` for up to 50 other
applications with exactly identical, nonblank extracted résumé text across
jobs. `truncated` signals additional matches. This compares extracted text,
not original files or approximate content; it is not evidence of fraud and
does not make hiring decisions. The scan is intended only for the small
synthetic demo and is not optimized for production-scale data.

HR can also start a **resumable review** or advancement proposal from the
browser. This variant commits each of five specialist stages separately. The
review can be reopened after interruption and continued from the next stage;
approval is available only after all stages complete and HR inspects the
review. The API supports a private-slot proposal at
`POST /api/applications/{id}/graph-review-preparations`; subsequent calls to
`POST /api/graph-review-drafts/{id}/prepare` run one stage each. The browser
also supports advancement with a candidate-specific private slot in this flow.
For an already advanced application, HR can instead start a resumable private
slot proposal. Approval creates the candidate-specific slot without advancing
the application again; the candidate must choose and book it. Existing review
and advancement drafts remain compatible.
HR may select **Complete remaining preparation** or call
`POST /api/graph-review-drafts/{id}/prepare-all` to run remaining stages in
order. Each stage commits separately and rechecks the session, authorization,
and source snapshot. If a stage fails, reopen the review to inspect its saved
progress. Preparation does not make a recruitment decision or send a message;
HR must still inspect and explicitly approve the completed review.
A resumable review with a knowledge question searches the handbook plus job
descriptions and past-hire patterns labeled for that exact job. Handbook items
may be global or specific to the job; past-hire patterns must also be HR-only.
The three collections are ranked together by lexical matching, so a review may
return fewer than three collections. Source labels, physical pages and sections
are shown for HR review. Job IDs are manually supplied metadata, not verified
links, and past-hire patterns are leads rather than qualification criteria.
Changed returned sources invalidate a pending review. Reviews created before
this behavior retain their previous handbook-only retrieval.
When a review includes a knowledge question, supported document imports and
review approval are serialized so an import cannot appear between the final
retrieval check and approval commit. Direct SQL writes that bypass application
locking are not covered.
A changed source or
availability invalidates the draft, which can still be discarded. Concurrent
requests serialize on the draft and scheduling locks.

Each step recomputes the full source snapshot for safety and compares it with
the saved fingerprint; the specialist graph resumes from its persisted stage.
Only digests and bounded status flags enter checkpoint state, not résumé text
or policy excerpts. Digests of low-entropy inputs may still be guessable. The
final specialist combines prior matching, application-status and slot flags
into a deterministic suggested next step; it is not a decision or a model-led
agent. New reviews also account for recorded booked or completed interviews and
offer and terminal application status. The recommendation prompts HR to review
the next action; it does not establish interview attendance, accept an offer,
or create a decision. Existing version-3 reviews preserve their earlier planner.
HR approval revalidates current state and atomically records an advance
and optional slot. A discarded in-progress review leaves its paused checkpoint
in the synthetic demo database, but the closed draft cannot be continued.

For an advanced application with an HR-confirmed completed interview and no
active interview, HR can start a resumable offer review. The exact proposed
terms are stored in the HR-only draft and shown again before approval; the
checkpoint stores a fingerprint rather than the terms. Approval rechecks
eligibility and presents the offer locally in the same transaction as the
review and audit. The candidate must separately accept or decline. No email is
sent; discarded drafts and their terms remain in the synthetic demo database.

HR can optionally ask Groq for a next review action after preparation completes.
The request sends only four bounded status fields and a server-defined list of
review actions, not names, CVs, job descriptions, notes or policy excerpts.
It requires explicit confirmation, `TAWZEEF_POSTGRES_ENABLE_GROQ=1`, and the
provider key. The server accepts only an allowed action and rechecks the review
after the provider responds. It is a suggestion, not a decision or tool call;
no booking, message, approval or recruitment change is made. A network or model
failure returns an error. This experimental synthetic-data feature does not
establish that the model's suggestion is correct or useful.

The original supervised-review path can also save a review and reopen it after restart. The
database retains the policy question, reviewer, status and a fingerprint;
it does not retain the graph output or source excerpts. Reopening recomputes
the review, and acknowledgment requires the source, results and availability
to remain unchanged. A stale review can be discarded. An advance proposal is
available for a submitted application with a current HR rubric assessment; it
advances only after explicit HR approval and records the decision atomically.
An ordinary review acknowledgment makes no recruitment decision. This is an
LangGraph approval interrupt persisted with the PostgreSQL checkpointer. The
checkpoint stores the draft ID, intent, fingerprint and individual specialist
output digests, but not graph output, source passages or the question. The five
specialist nodes run before the approval interrupt and their outputs are checked
against the review snapshot; the latest outputs are independently recomputed
and checked again before approval. Approval resumes the checkpoint in the same
database transaction as the HR action and audit, after rechecking current
sources and authorization. Reviews made before checkpoint support retain their
earlier application-level behavior. Individual checkpoints contain output
digests rather than plaintext, but low-entropy outputs may be guessed from
their hashes. In this original path the specialist nodes do not exchange intermediate results
or provide autonomous planning. Their checkpoints are committed together
when draft creation succeeds; a failure during creation restarts all stages. The
resumable variant described above persists stages separately.
Use synthetic information
only; questions and checkpoint records remain until the demo database is removed.

The advance draft API may additionally receive a `slot` object with `start_at`,
`end_at`, and `interviewer`. The proposal is saved with the draft and returned
when HR reopens it. Approving the unchanged draft rechecks candidate eligibility
and time conflicts, then advances the application and creates a private slot
in the same transaction. The candidate must still book that slot. Discarding a
draft makes neither change. HR can create and review this proposal in the
experimental browser interface. No email or calendar action is performed. Slot proposal details persist in the
demo database, so use synthetic information.

The demo also supports saved, role-scoped knowledge conversations.
Each account may create up to 100 conversations with up to 100 questions each.
Questions and source identifiers with fingerprints are stored in PostgreSQL;
source passages are reconstructed only while the documents remain active,
unchanged, and accessible to the account's current role. Changed or revoked
sources make that saved turn unavailable. Conversations are not portable across
role changes. Owners can delete conversations for their current role and their
saved questions through the browser or API. Use only
synthetic questions and documents. By default saved conversations use extractive
search only. An optional per-turn button asks for consent to send the current
question, previous question and currently authorized lexical excerpts to Groq.
It requires the same PostgreSQL Groq configuration as one-off search. The
generated answer is stored with the turn only when its citation format passes
validation; source access and fingerprints are rechecked after the provider
call and whenever the saved turn is reopened. If a source changes or becomes
unavailable, the saved answer is hidden. The conversation and saved generated
answers are deleted together. Provider errors or invalid citations fall back to
excerpts; title-only matches are never sent. Valid citations do not prove factual
support, and the previous question is untrusted context rather than evidence.
The database transaction is released before the external request, so a source
revoked after the initial check may already be sent; if it changes before the
response is committed, the answer is rejected. This local demo is for synthetic
data only. Saved conversations may optionally use the same local E5 and pgvector
hybrid retrieval as one-off searches. Lexically eligible excerpts are reranked;
semantic-only matches remain clearly marked unverified suggestions and are not
used for generated answers. Suggested source references and fingerprints are
saved with the turn and rechecked when it is reopened. If any suggested source
changes or is no longer accessible, saved suggestions are hidden. Hybrid mode
uses the same configuration, passage limit and process-local concurrency limit
as one-off search; it fails closed when unavailable. It has not been evaluated
for answer quality and is suitable only for synthetic content.
On 13 November 2026, a single fictional candidate question was sent through
the PostgreSQL conversation API to the live provider; the cited answer was
saved and reopened with its page reference. This confirms one integration path,
not answer accuracy or reliability across questions.

This opt-in development slice is for synthetic data only. It is not the full
application or a migration. It stores demo users, jobs, sessions, applications,
notices, audit events, screening records, slots, and interviews in one PostgreSQL schema.
Candidates may explicitly withdraw a submitted, advanced or offered application.
The operation records the change and an HR notice, cancels future local interviews,
withdraws unanswered offers and private slots in one transaction. An accepted
offer or an interview in progress requires contacting HR. HR can view and mark
withdrawal notices read independently. The operation sends no email and does
not change any external calendar; saved calendar files do not update automatically.
Interview start times are rechecked near the end of the transaction; time can
still advance between that final check and the database commit.
SQLite data is not read or migrated. Health, login, logout, session identity,
jobs, application submission and listing, HR keyword screening and advancement,
local candidate interview booking, cancellation, explicit HR completion, local
cancellation notices, and offers with candidate response and explicit HR hire
are implemented. A dedicated browser interface supports these actions and saved
knowledge conversations. The separate Calendar API flow described below is
available only in an explicitly enabled Windows process. A separate, explicitly
reviewed Gmail confirmation API is also available as described below.

### Explicit experimental Google Calendar delivery

Synthetic-only use: set `TAWZEEF_ENABLE_GOOGLE=1` in a Windows process with
Calendar authorization stored as described in [Google integration](google-integration.md).
It is disabled by default and is unavailable in the Linux container. Booking
does not contact Google. HR can prepare and inspect an event in the interview
card, review its event ID and exact times, and explicitly confirm creation or
removal. The browser displays unresolved outcomes and requires a status check
after a failed request. HR may also call these endpoints after booking a future interview:

1. `POST /api/google/interviews/{id}/calendar` with `{"confirmed":true}`
   prepares a durable local draft and returns its event ID and exact times.
2. `POST /api/google/interviews/{id}/calendar/send` with
   `{"confirmed":true,"event_id":"<reviewed event ID>"}` makes one attempt
   to create a private event without attendees, using the existing Google adapter.
3. `POST /api/google/interviews/{id}/calendar/remove` with the same reviewed
   event ID makes one conditional removal attempt. It checks the original
   credential binding and recorded event version before provider removal.
   Removing the event does not cancel the local interview.

HR can inspect status with `GET /api/google/interviews/{id}/calendar`. A claim
is persisted before contacting the provider. HR may use `POST
/api/google/interviews/{id}/calendar/reconcile` with the reviewed event ID and
`confirmed: true` to inspect a terminal `uncertain` or `removal_uncertain`
result. The read-only check can restore `confirmed` only if the original
credential sees the exact matching private event. For an ambiguous removal the
event version must also be unchanged. HR can then separately request removal.
The HR browser offers this inspection for terminal uncertain outcomes after
showing the event ID and times; it does not itself remove an event.
A missing, changed, or inaccessible event remains uncertain; it does not prove
absence. An in-flight or crash-stranded `sending` or `removing` state cannot be
reconciled through this endpoint because a worker might still act. These cases
need manual investigation, and cannot be retried through these endpoints.
Confirmed or unresolved events block candidate and HR cancellation, withdrawal,
and rejection until removal succeeds. No automatic provider retry occurs.
An observed context change during the call is flagged, although changes that are
reversed during the call may escape this snapshot check. An access revocation
after the final pre-call check cannot stop an already-started request. This is
not a production-ready synchronization or recovery system. Gmail and invitations
are not sent by this flow.

On 14 November 2026, a single synthetic booking was tested with the PostgreSQL
Calendar endpoints and an authorized Google account. HR prepared and confirmed a
private event with no attendees; Google returned a confirmed creation. The
application then verified the event and removed it using the bound credential and
conditional event version. Removal returned `removed`, and the isolated test
schema was deleted. No email was sent. This one successful path does not verify
Gmail, ambiguous-outcome recovery, or production readiness.

### Explicit experimental Gmail confirmation

For a cancelled interview with a confirmed matching confirmation email, HR can
review a cancellation message addressed to that original recipient. The HR
browser's **Review cancellation email** control shows the recipient, times,
subject, body, and limitations. Sending requires a separate confirmation and a
durable attempt record; it is never automatic. The recipient was entered by HR
and is not verified by the application, and the sending Gmail account is not
bound to the original sender. If a send result is uncertain or the process is
interrupted, HR must check the authorized Gmail account independently and record
whether it was sent. This is an HR attestation, not provider proof. A verified
sent attempt remains closed; a verified not-sent attempt permits a new attempt
while preserving the full attempt history. An active provider operation cannot
be resolved concurrently. No live cancellation-email delivery has been tested.

This synthetic-only API requires both the Windows-only `TAWZEEF_ENABLE_GOOGLE=1`
and the separate `TAWZEEF_POSTGRES_ENABLE_GMAIL=1` opt-ins. Both are disabled by
default; enabling Calendar alone does not enable Gmail. Booking does not send
email. HR may prepare a draft with
`POST /api/google/interviews/{id}/email` and JSON
`{"confirmed":true,"recipient":"candidate@example.com"}`. The address is
entered by HR and **is not verified against the candidate's account**; HR must
verify it independently. The response contains the exact recipient, subject,
body and times for review. HR can reopen this with `GET` on the same endpoint.
The sender account is not shown or bound to the draft. HR must separately verify
which account is authorized before enabling Gmail; reauthorization could change it.
To make one send attempt, HR calls `POST` on the endpoint with `/send` appended
and supplies `{"confirmed":true,"delivery_id":<reviewed id>,"recipient":"<reviewed address>","generation":<reviewed generation>}`.
The HR browser provides separate preparation, review, status and send controls;
the confirmation displays the recipient, subject, body and times. Gmail
authorization must be configured separately from Calendar. No real Gmail
delivery has been tested.

On 14 November 2026, a real-browser test used a synthetic booking, an isolated
PostgreSQL schema, and a fake Gmail dispatcher. HR reviewed the recipient,
subject, message and times before confirming the simulated send; the UI then
showed the confirmed state. The test manually set its synthetic record to
`uncertain` and observed the unresolved warning with no send action. The
candidate view showed the interview without HR Gmail controls. The test browser
tab, server, temporary harness and isolated schema were cleaned up. No Google
service was contacted and no email was sent; this does not verify live delivery.

The service durably claims the request before the provider call. It never
automatically retries. `sending` or `uncertain` blocks cancellation, withdrawal,
and rejection because the confirmation may have been delivered. HR can open
an investigation in the browser or use `GET` and `POST` on
`/api/google/interviews/{id}/email/investigation` to record bounded, timestamped
operator reports of investigation, a reported message found or not found, and
escalation. Each report identifies the delivery generation, observed state and
HR actor; it is not independent evidence and does not change delivery state,
unblock cancellation, or permit another send. The API requires an explicitly
confirmed report with the delivery ID and expected generation and state, and
returns at most 100 events. An investigation report never resolves an attempt.
HR has a separate explicit-resolution path for an uncertain or interrupted
attempt: after independently checking the authorized Gmail account, use
`POST /api/google/email-attempts/{attempt_id}/resolve` with
`{"confirmed":true,"outcome":"sent"}` or
`{"confirmed":true,"outcome":"not_sent"}`. Only the latest attempt for the
current draft generation can be resolved. This records an HR attestation, not
provider proof. The route shares a PostgreSQL session advisory lock with the
send operation, so active sends cannot be resolved concurrently. A verified
sent result closes the delivery; a verified not-sent result marks it rejected,
after which HR must revise and re-review the draft before another send. Each
new send attempt is retained and shown in the HR response. Existing schemas are
upgraded additively and can backfill only the current delivery state; earlier
attempts not represented in the old schema cannot be reconstructed. The
send-only Gmail permission cannot verify a message, and a worker in `sending`
might still act until it exits. A confirmed message does not block local cancellation, and that
cancellation **does not send an update**: HR must separately notify the recipient.
Cancellation responses report whether a prior confirmation was sent and always
report that no cancellation email was sent; they do not disclose the recipient.
No cancellation email is implemented for this path. HR may explicitly revise a
pending or definitively rejected draft at `/email/revise` with the reviewed
delivery ID, expected generation, independently verified recipient, and
`confirmed: true`. This archives the previous draft and creates a new pending
generation without sending; HR must review its returned text and separately
confirm the send. Old or missing generation values cannot send a revised draft.
The browser offers the same action. Sending, uncertain, and confirmed deliveries
cannot be revised, and an interview changed since draft creation still requires
manual investigation. Draft history contains recipients and message content;
use synthetic data only. A source change observed during a provider
call is flagged; a change reversed during the call might be missed. The feature
does not provide production-grade delivery, automatic provider reconciliation,
recipient verification, or guaranteed recovery.

`GET /api/health` reports that the web process is responding. `GET /api/ready`
also checks PostgreSQL connectivity and the expected schema-version marker; it
returns HTTP 503 without database details if either check fails. The PostgreSQL
Docker demo uses readiness for its container health check. This is not a full
end-to-end test of every feature or external provider.

HR can run a read-only LangGraph review from an application. Five deterministic
specialists summarize parsed sections, the current audited rubric range, status,
available slots and optional lexical policy sources. This immediate review does
not save graph state or call a provider, and cannot advance, reject, book or send mail.
Availability is a preview; refresh and recheck before a separate booking. This
partial path does not implement the full multi-agent workflow in the slides.

The HR application card also offers **Prepare read-only AI review**. HR must
confirm before the request. When `TAWZEEF_POSTGRES_ENABLE_GROQ=1` and
`GROQ_API_KEY` are configured, the bounded tool-calling flow can read only job
requirements, current workflow status, and de-identified required-skill
mention flags. It never sends résumé text, returns model-written prose, or
performs a hiring or scheduling action. The application records only the final
status and tool names in its audit log. If Groq is not enabled, it reports that
no external request was made. This is an experimental AI-assisted preparation,
not an independent evaluation or a full multi-agent workflow.

HR can create synthetic jobs and edit a job while it has no applications using
the browser or `/api/hr/jobs`. Once any application is submitted, that job is
immutable: create a new job ID for revised requirements. This preserves the
meaning of earlier screenings and decisions. Concurrent HR edits require a
fresh revision. Job create and edit operations are recorded in `job_audit`.

Candidate, employee and HR accounts can search authorized synthetic knowledge
documents. HR can add text documents with a title, audience, collection and
optional page; past-hire patterns are restricted to HR. Search filters documents
by role before lexical ranking, returning excerpts and citations or an abstention.
The default is lexical and extractive; it is not a generative answer or the
full vector RAG flow.
An optional **Generate answer using Groq** button asks for confirmation before
sending the question and role-authorized, lexical-matched source excerpts to
Groq. It requires `TAWZEEF_POSTGRES_ENABLE_GROQ=1` and a `GROQ_API_KEY` in the
server environment; it is disabled by default. Do not use real candidate or
organizational data in this synthetic demo. The answer is displayed only when
each substantive sentence or line includes a retrieved citation ID; invalid or
missing citations or provider failure fall back to excerpts. Full-width citation
brackets are normalized before checking IDs. This conservative format check can
reject valid answers. No provider call is made when retrieval abstains.
A valid citation does not prove factual correctness or protect against prompt
injection; compare the answer with the source. Generated answers are not stored
in saved conversations. Provider access is limited to one request per process;
authorized source rows remain locked through the call, which can delay document
changes for the provider timeout. Other server processes have separate limits.
On 13 November 2026, one synthetic candidate query through the PostgreSQL API
returned a generated answer with a permitted page-2 citation using the live
provider. This single development check is not an answer-quality evaluation or
evidence of reliability across policies, languages, or access scenarios.
Document changes are audited without storing document text in the audit row.
The text endpoint accepts up to 200,000 characters per request; the manual text
form is limited to 4,000 characters. Extracted file imports create bounded
4,000-character segments, and the store limits the total to 500 active
segments. The local interface accepts synthetic material only.
HR can list active document metadata in the browser or through
`GET /api/knowledge/documents`, and deactivate documents from the browser or via
`POST /api/knowledge/documents/{id}/deactivate`. The list excludes document bodies;
deactivated documents no longer appear in search or the active document list.
An optional **Experimental hybrid search** button also computes local E5
embeddings over role-authorized passages and searches them using pgvector. It
combines semantic and BM25 ranks with reciprocal rank fusion, reordering only
passages that meet the lexical match gate. An optional pinned local multilingual
cross-encoder can then rerank the first 20 fused lexical candidates before the
API returns its three excerpts. Enable it by setting
`TAWZEEF_ENABLE_HYBRID_RERANKER=1` and pointing
`TAWZEEF_RERANKER_MODEL_DIR` at the directory containing the verified local
model files. The model loads on CPU and sends no content outside the process.
The PostgreSQL path has not yet been evaluated with held-out questions or a
latency/memory study; reranking does not establish answer quality. The lexical
excerpts remain distinct from semantic-only suggestions: suggestions
are unverified leads, not answers or proof of support. This path requires the
`postgres` and `semantic` extras, the pinned local model, an operator-provisioned
pgvector extension, `TAWZEEF_POSTGRES_KNOWLEDGE_HYBRID=1`, and
`TAWZEEF_EMBEDDING_MODEL_DIR`. See `local-semantic-experiment.md` for the model.
The application never installs the database extension. It limits each query to
200 authorized passages, reuses vectors when their passage text and embedding
version are unchanged, uses an uncalibrated
0.80 similarity cutoff, and returns 503 if the
optional path is unavailable; the standard lexical search remains available.
Embeddings are retained in `knowledge_vectors` in the experimental schema,
including vectors of later-deactivated documents, until the schema is removed.
Search always restricts vector IDs to current authorized active documents. Use
only synthetic data. No external model or network service is called.
Cache revisions include the pinned model and tokenizer hashes. Changes to
pooling, normalization, truncation or the passage prefix require bumping the
passage pipeline version in the server code to re-embed cached passages.
New experimental schemas include an `employee` demo account using the same
demo-password convention as other accounts. Existing schemas are not reseeded;
create a new disposable schema to use that account if it is absent.

The HR-only dashboard reports current application statuses, recorded screening
events, and time to hire by job. The average is the number of days from
submission to the latest recorded hire decision for currently hired applications;
missing, invalid or negative durations are excluded. It is not a comparison
with manual screening or evidence of time saved. No applicants yields no average.
The browser visualizes current status counts relative to each job's retained
applications. It also reports distinct applications with recorded screening,
advance, completed-interview, presented-offer, hiring and rejection events.
Milestones can overlap and are not conversion rates; repeated events are counted
once per application. A rubric review alone does not count as keyword screening.
Applications removed from the database are excluded from the snapshot.

HR can request suggested interview questions in the application view after a
current, intact rubric review. Questions use job-skill labels and generic
category prompts, with references to reviewed offsets in the masked résumé;
they do not copy résumé excerpts or make hiring decisions. The direct-attribute
filter is incomplete and HR must check every question for relevance and fairness.
Changes to the CV or job invalidate the review and require a new assessment.

HR can inspect a paginated audit timeline on an application. It shows event
timestamps, actor IDs, action names and recognized decision types; it omits
raw event details, notes and assessments. The timeline is HR-only and includes
only audit events retained for that application. It does not reconstruct events
that were never recorded.

HR may reject a submitted, advanced, or offered application with a nonempty
reason through the browser or API. The decision atomically withdraws a presented offer and cancels future
interviews, creating candidate notices and audit entries. An accepted offer
blocks rejection because this experimental mode has no accepted-offer
resolution workflow. No email or external calendar action is sent.

Each new submission also creates a local HR notice in the same transaction.
HR can open the paginated inbox in the demo or via `GET /api/hr/submission-notices`
and mark a notice read for their own account. It does not change the application
or send an external message. Notices contain IDs rather than résumé contents;
existing applications without a recorded notice are not backfilled.

HR can call `POST /api/applications/{id}/screen` for a submitted application.
The score, screening history, and audit record are saved together. This applies
automatic identity masking, which is incomplete and has not been reviewed by a
human in this mode. It is not a blind-screening guarantee or a hiring decision.
Candidates cannot run screening or see its score. Use synthetic data only.

HR can explicitly advance a submitted application with a recorded current score
using `POST /api/applications/{id}/decision` and `{"decision":"advance"}`; the
score does not itself decide advancement. HR can create future slots with
`POST /api/slots`. An advanced candidate can list available slots with
`GET /api/slots?application_id=...` and book one with
`POST /api/slots/{id}/book`. `GET /api/interviews` lets a candidate retrieve
their own bookings and HR retrieve all bookings, including after restart.
Candidate bookings create local HR notices in the same transaction. HR can
read the bounded inbox at `GET /api/hr/interview-bookings` and acknowledge a
notice with `POST /api/hr/interview-bookings/{id}/read`; read state is private
to each HR account. These notices do not send email or create calendar events.
For an advanced application, HR can reserve a future slot specifically for
its current candidate with `POST /api/applications/{id}/private-slots` and
list its upcoming reservations with `GET` on the same path. The candidate can
see and book it only for that application. HR can withdraw an unbooked private
slot with `POST /api/slots/{slot_id}/withdraw`; cancel an existing booking first.
Rejection or hiring withdraws the application's private slots. The browser
interface supports reservation and withdrawal in the HR application card. HR
can also release up to 20 application-specific slots as a batch. Submit the
proposed items to `POST /api/slots/batches/preview`, inspect the returned
application, candidate, time, and interviewer details, then explicitly commit
with the proposal ID and fingerprint at
`POST /api/slots/batches/{proposal_id}/commit`. Eligibility, candidate
ownership, conflicts, authorization, and the fingerprint are rechecked within
the serialized commit transaction. The PostgreSQL demo's HR slot panel exposes
this preview-and-approve flow. Batch release only makes slots available for
candidate booking; it does not send email or create Google Calendar events.
An application whose owner changes cannot use the former owner's reservation.
On startup the experimental schema adds reservation columns; stop older server
versions before upgrading. No invitations or external messages are sent.
Booking is recorded locally; no email or calendar invitation is delivered.
The candidate or HR can download a local iCalendar file for a scheduled booking
and import it manually. The file is not synchronized; a previously saved file
does not update after cancellation. Fractional-second interview times cannot be
represented in the export and are rejected rather than rounded.
Candidates may view their current persisted stage in the browser or via
`GET /api/workflows/{id}/progress`. The stage excludes HR notes and scores;
an interview becomes interviewed only after HR confirms completion.
For future interviews, HR may call `POST /api/interviews/{id}/cancel`, or the
owning candidate may call `POST /api/interviews/{id}/candidate-cancel`. The
cancellation, audit event, and local notice to the other role are committed in
one transaction. Candidates may then choose another available slot. The local
inboxes are `GET /api/candidate/interview-cancellations` and
`GET /api/hr/interview-cancellations`; each notice can be marked read through
its corresponding `POST .../{id}/read` endpoint. HR read state is per account.
No message or external calendar action is sent. Once an interview's end time has
passed, HR can explicitly confirm it took place with
`POST /api/interviews/{id}/complete`. The confirmation and audit record are
atomic; the candidate sees `completed` in interview listings and can book a
later slot. Time passing alone does not record attendance. On startup this mode
adds a completion flag and replaces the application booking index in its own
experimental schema; stop all older server versions before upgrading.
After at least one completed interview, and when no interview is active or
upcoming, HR can present a local offer with `POST /api/applications/{id}/offers`
and `{"details":"..."}`. The owner and HR can list offers with
`GET /api/applications/{id}/offers`. Only the intended candidate may accept or
decline via `POST /api/offers/{id}/respond`; HR may withdraw an unanswered
offer through `POST /api/offers/{id}/withdraw`. After acceptance, HR can record
hiring with `POST /api/applications/{id}/decision` and `{"decision":"hire"}`.
These transitions are stored and audited atomically, and they never send email.
Offer contents are not copied to the audit record. This is a synthetic local
workflow, not a complete production offer process.
HR can create jobs with `POST /api/hr/jobs` and edit them with
`PUT /api/hr/jobs/{job_id}` while no applications refer to the job. The edit
requires the current revision and records an audit event; after an application
exists, HR must create a new job ID so existing reviews retain their original
job requirements. This mode has no candidate résumé-editing endpoint. Direct
database edits to tracked job requirements advance the provisional screening
revision and stale earlier snapshots, but bypass application-level audit and
job-edit checks; do not modify demo tables outside the API while the server
is running.

Use a disposable database and a PostgreSQL user allowed to create schemas.
Configure the DSN privately in the process environment; never commit credentials.
Choose a new schema named `tawzeef_exp_` followed by 8–32 lowercase letters or
digits. The application creates and seeds it on first start, retains its data
across restarts, and rejects existing schemas without its version marker. The
schema owner remains responsible for removing the test schema later.

From `backend`, after installing the optional PostgreSQL dependencies:

```powershell
$env:TAWZEEF_DATABASE_ENGINE = 'postgres-experimental'
$env:TAWZEEF_DEMO = '1'
$env:TAWZEEF_POSTGRES_SCHEMA = 'tawzeef_exp_example01'
# Set TAWZEEF_POSTGRES_DSN privately for the disposable database.
uv run --locked --extra postgres uvicorn app.main:app --host 127.0.0.1 --port 18080 --no-proxy-headers
```

The server uses public demo passwords and must run only on loopback. Do not put
it behind a proxy or use real candidate data. The application rejects remote
peers and untrusted Host headers, but network and proxy configuration still
matter. Open `http://127.0.0.1:18080/` for the dedicated demo interface. It
uses only the PostgreSQL API, not the main SQLite interface, and supports the
candidate and HR demo accounts. Screening remains provisional: HR must inspect
the CV and explicitly advance an application. Slot times use the browser's
local time zone. Unsupported endpoints return 404. Run the real PostgreSQL tests with
`TAWZEEF_TEST_POSTGRES_DSN` set privately to a disposable test database and
`pytest -q tests/test_postgres_experimental_api.py tests/test_postgres_scheduling.py tests/test_postgres_cancellation_lifecycle.py tests/test_postgres_interview_completion.py tests/test_postgres_offers.py`. The tests create and remove
randomly named test schemas. No success claim extends beyond the implemented
routes and tested scenarios.

On Windows, after setting the DSN and schema as above, the equivalent
`& .\start-postgres-demo.ps1` command starts the demo on port 18080. Add
`-Groq` to use a newly rotated `GROQ_API_KEY` already set in the current
PowerShell process for explicitly requested external answers and suggestions,
or `-Hybrid` to use the pinned local embedding model and an operator-provisioned
pgvector extension. Groq is off by default; revoke any key previously shared in
chat and do not save keys in `.tooling`, code, or tracked files.
The switches may be combined; neither sends data or enables hybrid search until
the user requests it in the interface. `-Port` selects another loopback port.
The script restores the process environment when the server exits.

## HR recruitment audit timeline

HR can inspect the cross-application recruitment audit through `GET
/api/audit/timeline`. Optional filters are `application_id`, `job_id`, and
`action`; pages use `before` and `limit` (1–100) for newest-first keyset
pagination. The PostgreSQL demo exposes the same view in its HR audit panel.
The response contains event identifiers, application/job identifiers, actor,
action, timestamp, and a bounded allowlist of summary fields for screening and
decisions. It never returns the raw audit `details`, free-text notes, or résumé
excerpts. Rubric, account-administration, and knowledge-document audit data
remain separate. Candidate and employee access is denied, and the active HR
session is rechecked while reading the timeline.

## Experimental HR rubric API

HR can explicitly share the current reviewed score range and an HR-written
candidate-facing explanation using the browser or
`POST /api/applications/{id}/candidate-feedback`. The candidate sees only that
range and explanation via the browser or `GET` on the same path; private rubric
judgments and CV excerpts are not included automatically. HR must review the
exact text before sharing and can retract it with `DELETE` on that path. A new
assessment or changed CV or job makes a prior publication unavailable while
the saved source is no longer current. Feedback is only returned while the
stored recipient owns the application. Publishing and retraction write audit events
without copying the explanation to the audit log. Previously seen information
cannot be recalled from the candidate. Replacing or retracting feedback removes
the previous explanation; the audit log records the action but cannot reconstruct
that text. This remains a synthetic local demo.

HR can compare two to twenty applications for the same job using
`POST /api/hr/rubric-comparison` with `{"application_ids": [1, 2]}`. Each must
have a current, intact, source-bound human assessment with at least one scored
category. The response includes reviewed ranges and reports one range as higher
only when the ranges do not overlap. Overlap is indeterminate, not a tie or
qualification verdict. Reviews are subjective; this endpoint does not change
any decision or status. The HR demo browser provides checkboxes and a comparison
button for this workflow. Synthetic data only.

The assessment source fingerprint now includes the job identifier. Reviews
created before this change are marked stale and require a fresh HR assessment;
their history remains available. Stop older server versions before upgrading.

In the PostgreSQL demo browser, HR can open the weighted rubric for a submitted
application, select evidence from the partially masked CV and enter scores, or
leave categories unknown. Selections are source-bound and become stale if the
CV or job changes. This is a subjective HR review, not verified qualification
or an automatic hiring decision; masking is incomplete.

HR can queue up to 30 reviewed passages and save them together using
`GET /api/applications/{id}/rubric/evidence-bundle/context` and
`POST /api/applications/{id}/rubric/evidence-bundle`. The save binds all
selections to one current source snapshot, verifies each criterion and exact
masked-source span, and commits all new excerpts and audit metadata atomically.
The browser requires this explicit bundle save before attaching queued evidence
to an assessment. Existing excerpts remain individually selectable. A mention
in a résumé does not establish a qualification; HR remains responsible for the
assessment.

HR can use `GET /api/applications/{id}/rubric-source` to obtain the partially
masked résumé, job requirements and a source digest. `POST
/api/applications/{id}/rubric-assessment` saves exactly five human judgments:
`mandatory_skills`, `preferred_skills`, `experience`, `projects`, and
`education`, weighted 40/15/20/15/10. Each judgment contains an integer score
from 0 to 100 and nonempty `start`/`end` offsets into the returned masked text,
or `null` for an unknown category without offsets. Unknown categories contribute
a range of possible scores, not an assumption of missing qualifications. The
reviewer submits the source digest and must review again if the résumé or job
changes. HR may retrieve a current assessment with GET on the same endpoint.

These generic category scores are subjective HR judgments. Source offsets merely
identify text; they do not verify qualifications, accuracy, or fairness. Masking
is incomplete, and the original requires human review. The latest assessment is available separately; each new review is also retained
in append-only HR-only history at `GET /api/applications/{id}/rubric-history`,
with a cursor, stale-source flag, and audit-integrity check. Historical offsets
cannot reconstruct the original source after it changes; source text is not
retained in history. Audit records contain hashes rather than résumé excerpts.
Existing pre-history assessments are not backfilled. HR may explicitly advance
using either the recorded keyword screen or a current rubric review. For the latter,
send `{"decision":"advance","rubric_event_id": N}` to the decision endpoint,
where `N` is the `audit_event_id` returned by saving the review. The review must
be the latest, source-current and integrity-checked, with at least one scored
category. The decision records this event ID, not résumé text. A later review or
source change invalidates the proposed action. This is an API-only synthetic-data
experiment: saving an assessment itself does not advance, reject, or schedule.

### HR-reviewed additional résumé masking

Before relying on the partially redacted source, HR can use **Review résumé
identity mask** in the application card. `GET
/api/applications/{id}/resume/mask` returns the automatically redacted source,
current source and mask revisions, and any saved selections. HR can select
additional Unicode code-point spans in that preview and save them with
`PUT /api/applications/{id}/resume/mask`, including the displayed source digest
and expected revisions. Stale submissions are rejected. A database trigger
increments the source revision when résumé text changes, so a change and revert
does not revive an older mask or review.

The selected source is now shared by PostgreSQL keyword screening, rubric
evidence, semantic suggestions, interview questions, and graph keyword previews.
Saving a mask archives any current provisional score, clears it, advances its
screening revision, and makes source-bound HR assessments stale; historical
screening and audit entries remain. HR can inspect archived scores at
`GET /api/applications/{id}/resume/mask/prior-scores`. The candidate and employee
roles receive 403 from these routes. Rule-based and HR-selected masking can still
miss identifying information and is not anonymization or proof of fairness.

### Provisional screening queue

The HR job-management panel exposes a per-job provisional keyword-screening
queue. `GET /api/jobs/{job_id}/provisional-queue` returns a bounded page of
application identifiers, current application statuses, score totals, aggregate
required-skill mention counts, and a human-review priority label. It never
returns résumé excerpts or skill names. Pages use the `after` identifier and a
`limit` from 1 through 50. The score is only a count of text mentions; it does
not establish skill or experience and does not make a hiring decision. All
applications remain subject to HR review, and no application is rejected by
this queue.

HR can inspect a threshold with `GET
/api/jobs/{job_id}/provisional-threshold` and set it with `PUT` using
`{"threshold": 50, "expected_version": 0}`. Values must be integers from 0 to
100. Each update increments the version and appends an HR-attributed record to
`provisional_threshold_history`; stale concurrent updates receive HTTP 409.
Only HR sessions can access these routes, and active-session authorization is
rechecked during the database transaction. Queue items report the current
snapshot ID, source-mask review status, whether a verified score still matches
the current source, and an explicit stale or review-needed state. Automatic
screening is opt-in: set `TAWZEEF_POSTGRES_AUTO_PROVISIONAL=1` before starting
the server. It runs local keyword matching only after HR has saved a current
résumé mask review. Worker scores are stored separately from HR snapshots and
remain provisional; source, job, assignment, mask, latest-snapshot, and lease
checks are repeated before saving. Unset the variable to disable the worker.
See [automatic provisional screening](automatic-provisional-screening.md) for
lease, retry, size, and failure behavior. A focused local smoke verified the
mask gate, requeue, score visibility, heartbeat, and HR-only queue. CI run
`47648288592` passed; the suite does not yet include a dedicated worker-path
regression.
HR can refresh a submitted or advanced application with
`POST /api/applications/{id}/provisional-screening` and the current
`expected_snapshot_id`. Refresh requires a reviewed mask, appends an
audit-linked score snapshot, and rejects stale snapshot IDs with HTTP 409.
`GET /api/applications/{id}/provisional-history` returns up to 100 snapshot
metadata records without résumé text. Changes to the résumé mask, source,
job requirements, or job assignment make older snapshots stale. These routes
operate in the experimental PostgreSQL mode and do not alter the main SQLite
app.

## Knowledge metadata filters

HR can import a synthetic PDF or DOCX through `POST /api/knowledge/documents`.
Uploads are capped at 5 MiB and 100 text segments, with a 500-active-segment
capacity enforced atomically. DOCX imports preserve Word heading sections, but
do not claim physical page numbers. PDFs retain physical page numbers; optional
OCR is available only when enabled and configured on the server. PDF heading
selection is tied to a preview fingerprint, and literal Markdown headings can
be marked explicitly. The original file is not retained; filename and source
SHA-256 are stored with each segment, and each created segment receives an
audit event. Failed or blank extraction is rejected. Review extracted content
against the source because OCR and text extraction can omit or misread content.

The separate `POST /api/knowledge/documents/pdf` flow remains available for
reviewed text-based PDFs and does not use OCR. Its preview and import workers
allow at most two concurrent PDF jobs per application process; busy requests
receive HTTP 503. The browser content manager exposes the reviewed PDF flow and
DOCX import. These import paths are experimental, synthetic-data features and
do not establish full SQLite parity or answer quality.

HR can optionally record a job ID and section for each synthetic text document.
Users can filter extractive, experimental hybrid, and saved-conversation searches
by exact job ID and section. Only currently authorized documents are considered;
returned sources include the supplied metadata. The job ID is a label, not a
verified foreign-key link, and section names are entered by HR rather than
automatically detected. Existing documents retain empty metadata. Saved excerpts
become unavailable when their source metadata changes; previously saved excerpts
from documents with no metadata remain compatible. This does not provide a
complete section-based ingestion pipeline or establish answer accuracy.

## Knowledge collection selection

One-off searches and saved conversation turns can optionally restrict retrieval
to handbook, job descriptions, or past-hire patterns. The filter is applied
before lexical ranking, embeddings, or any provider call. Past-hire patterns
remain accessible only to HR. A saved turn records its selected collection;
reopening it still requires each source to be active, unchanged, and currently
authorized. Existing turns without a selection remain accessible under their
existing source checks. This filter does not establish answer correctness.
