# Seven-Minute Demo Runbook

This runbook follows the seven demo beats on slide 15 of the capstone presentation. The seven-minute target is a rehearsal budget, not a measured result. Use only the fictional materials and public local demo accounts below.

## Before the timed run

1. Choose one local PostgreSQL demo configuration and use it for the whole run. For retrieval-only policy suggestions, start `& .\start-docker-demo.ps1 -Postgres -Hybrid` and open `http://127.0.0.1:18001/`; this Docker launcher keeps Groq disabled. For a generated policy answer, start the direct experimental app with `start-postgres-demo.ps1 -Groq -Hybrid -Port 18082` (or another unused localhost port), with `TAWZEEF_POSTGRES_DSN` and a new `TAWZEEF_POSTGRES_SCHEMA` configured for a disposable database/schema. If `GROQ_API_KEY` is not already set in the current process, the script prompts for a newly rotated key using hidden input and restores the prior process environment when it exits. Never paste a key into chat, put it in command arguments, or commit it. Keep either configuration local; demo passwords are public.
2. Confirm `/api/ready` returns `ready` at the selected port. This experimental app is separate from the primary SQLite app and its database.
3. Have HR ingest `data/capstone_samples/fictional_employee_handbook.pdf` into the knowledge collection with employee access. In the PDF preview, select only the actual policy title lines as section headings; do not mark policy sentences, approval phrases, or footer/disclaimer text as headings. Use the synthetic source only.
4. Use the seeded accounts `candidate` / `candidate-demo-only` and `candidate2` / `candidate2-demo-only` with the fixture résumés at `data/demo/candidate-a.pdf` and `data/demo/candidate-b.pdf`. Both files are fictional, unverified, and intended only for this local demo.
5. For retrieval-only mode, show the retrieved citations as suggestions and label the step accordingly. Never describe that fallback as a generated answer.
6. Keep external Google delivery disabled for this rehearsal. Local interview booking is sufficient; do not send email or create Calendar events during the timed run.

### Retrieval-only behavior observed in rehearsal

On the synthetic handbook query “How far in advance should an employee request annual leave?”, the PostgreSQL API returned `mode=extractive`, `answer=null`, and lexical source excerpts from pages 1 and 10. With experimental hybrid retrieval enabled, it also returned page 2 (“Sick leave”) as an unverified semantic suggestion. That extra suggestion is not evidence for the annual-leave question. For this query, keep hybrid retrieval off or explicitly label every returned passage as an unverified suggestion; do not present the extra passage as an answer. A generated, cited response requires the separate provider-enabled configuration above.

## Timed sequence

| Time | Presenter action | Evidence to show |
| --- | --- | --- |
| 0:00-0:50 | Sign in as `employee` and ask a question grounded in the fictional handbook. | State whether the app generated an answer or returned retrieval suggestions. Show the source title, excerpt, and page citation. |
| 0:50-1:40 | Sign in as `candidate`, upload `candidate-a.pdf` for the Python Backend Developer role. Repeat with `candidate2` and `candidate-b.pdf`. | Each account sees only its own application. Show that the résumé was accepted and the HR review is still pending. |
| 1:40-3:20 | Sign in as `hr`. Review the identity mask for each application, save the review, run the provisional screen, then record evidence-based rubric assessments. Share a short explanation with each candidate. | Mask status and provisional evidence are visible to HR. The candidate sees only the published score range and explanation after HR shares them; the private rubric and résumé excerpts are not released. |
| 3:20-4:05 | Compare the two applications for the same job. Decide whether to advance based on the evidence shown. | Show the comparison and the explicit HR decision. Treat unknown evidence as unknown; do not infer ability or protected traits. |
| 4:05-4:55 | HR creates an available interview window for the advanced candidate. Sign in as that candidate and book it. | The candidate sees the booked interview and the application stage updates. This is an internal appointment only. |
| 4:55-5:30 | Return to the HR dashboard. | Show application volume, screening events, and current pipeline counts from the synthetic actions just performed. Do not present an empty or preloaded dashboard as observed live activity. |
| 5:30-6:00 | Sign in as a candidate and request the HR-only mask endpoint for that candidate's application. | The response must be HTTP 403. A safe check can be made with a separate PowerShell session using the route `/api/applications/<application-id>/resume/mask`. |
| 6:00-7:00 | Run the counterfactual screening diagnostic from `backend`: `uv run --locked python evaluate_counterfactual.py`. | Show the equality result for the fictional identity pairs and the blocked unreviewed-screening results. The script simulates mask review; it is not independent human masking or a fairness certification. |

The order places candidate feedback after HR review because the candidate-facing score is a deliberately published HR-reviewed range, not an automatic qualification judgment. The comparison, advance, and booking remain human-controlled actions.

For the 403 check, use the selected demo port and an application ID owned by `candidate`. In PowerShell 7:

```powershell
$base = 'http://127.0.0.1:18001' # Use the selected demo port.
$applicationId = 1 # Replace with the candidate's application ID.
$session = [Microsoft.PowerShell.Commands.WebRequestSession]::new()
Invoke-RestMethod -Method Post -Uri "$base/api/auth/login" -WebSession $session `
  -ContentType 'application/json' `
  -Body '{"username":"candidate","password":"candidate-demo-only"}' | Out-Null
$response = Invoke-WebRequest -Uri "$base/api/applications/$applicationId/resume/mask" `
  -WebSession $session -SkipHttpErrorCheck
"HTTP $($response.StatusCode)" # Expected: HTTP 403
```

## Completion record

After rehearsal, record whether each beat completed, the observed HTTP status for the access-control check, the counterfactual output, the answer mode, and any provider error. Do not report a seven-minute pass unless the entire sequence was completed within seven minutes. A successful synthetic rehearsal does not establish independent ranking quality, policy correctness, fairness, time savings, or production readiness.

### Recorded local rehearsal — 4 December 2026

- Completed locally with fictional data: retrieval-only handbook lookup; two candidate résumé submissions; HR-reviewed masks; provisional screening; evidence-linked weighted assessments; candidate-visible score ranges and explanations; application comparison; HR advancement; private local interview-slot creation and candidate booking; candidate-owned application views; and HR dashboard review.
- The dashboard reported 4 retained applications, 5 screening events, and no valid time-to-hire value because there were no retained hires. The candidate's request to the HR-only mask route returned HTTP 403.
- The rehearsal exceeded the seven-minute budget and is not a timed pass. No model provider, outgoing email, or external Google Calendar event was used. The earlier four-pair counterfactual result is a synthetic diagnostic, not an independent fairness review.

### Recorded local rehearsal — 5 December 2026

- Completed the full browser sequence in the isolated synthetic PostgreSQL schema: employee retrieval-only handbook lookup; two candidate submissions to the same job; HR identity-mask review and provisional screening; evidence-linked weighted assessments; candidate-facing feedback; comparison; HR advancement; local slot creation and candidate booking; dashboard review; candidate-owned views; and a candidate request to the HR-only mask route.
- The annual-leave retrieval returned one citation to physical page 1 with the five-working-day rule. The section excerpt also contains the PDF's metadata and boilerplate; it was shown as an unverified excerpt rather than a generated answer. The handbook was reimported with only the 15 policy title lines marked as section headings, and the earlier test import was deactivated.
- The reviewed synthetic assessment ranges were 87–87 and 39.25–54.25. HR advanced application 1; its candidate booked a local 30-minute slot (HTTP 201). Application 2 remained submitted. The candidate account saw one application, and its HR-only mask request returned HTTP 403.
- The dashboard showed 2 applications, 2 screening events, 1 advanced application, 1 submitted application, and no valid hire duration. The counterfactual script reported 4/4 unreviewed screens blocked and 4/4 pairs with equal post-mask scores and required-skill flags.
- This browser rehearsal was not timed against seven minutes and is not a timed pass. No provider, email, or external Calendar event was used. Evidence is synthetic; the simulated mask and counterfactual equality do not certify fairness, anonymity, or hiring quality.

### Recorded isolated automated rehearsal — 5 December 2026

- A fresh PostgreSQL schema and separate local application port were used; the persistent demo was not changed. The English UI completed employee handbook retrieval, two candidate submissions to the same Python backend job, HR mask review and provisional screening for both, evidence-linked rubric reviews, candidate-facing feedback, an HR comparison, advancement of application 1, local slot creation and candidate booking, dashboard review, and the candidate-to-HR-mask denial check.
- Retrieval returned the annual-leave excerpt on physical page 1, stating five working days, plus a page 10 cancellation excerpt. This was retrieval-only: no provider call was made. The PDF import produced 15 page-level segments with no selected heading lines, so this run did not verify the recommended heading-selection preparation.
- The saved HR ranges were 75–100 for application 1 and 26.67–100 for application 2. They overlapped, so the comparison correctly reported that their order was indeterminate. HR then advanced application 1 after reviewing its cited synthetic evidence; the system did not rank the applicants automatically. Candidate 1 booked the 30-minute local slot (HTTP 201). The dashboard showed 2 applications, 2 screening events, 1 advanced, 1 submitted, and no valid hire duration. The candidate's HR-only mask request returned HTTP 403.
- The counterfactual diagnostic reported 4/4 unreviewed screens blocked and 4/4 identity pairs with equal post-mask scores and required-skill mention flags. This simulates selected masks and is not an independent review or fairness result.
- The automated browser rehearsal ran from 18:52:46.954 to 19:05:34.131 local time (12m47s). It exceeded the seven-minute target and is not a human-presenter timing result. A missing-evidence rubric submission was rejected with HTTP 422 and corrected to keep unsupported criteria unknown; one deliberate invalid-credential attempt returned HTTP 401. No model provider, email, or external Calendar event was used. All data was synthetic.
