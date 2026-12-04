# Name-associated bias mitigation brief

## Named risk

A résumé name or a name-associated gender cue can affect screening even when two applicants provide the same job-related evidence. TawzeefAI is designed to reduce this risk by withholding HR screening, ranking, assessment, and score publication until HR reviews and saves a résumé mask. The scoring paths use the reviewed masked source; the mask is version-bound so a résumé or mask change makes dependent results stale. HR retains responsibility for the mask and every hiring decision.

## Synthetic evidence

The recorded counterfactual diagnostic used four fictional résumé pairs whose identity lines changed while the job-related text stayed fixed. All four unreviewed screening requests were blocked with HTTP 409. After the runner simulated HR selection of the known identity spans, the keyword scores and required-skill mention flags matched across all four pairs. Candidate requests to HR-only screening and mask routes returned HTTP 403. The result is summarized in the [team status brief](../output/pdf/TawzeefAI-Team-Status.pdf) and the procedure is documented in the [counterfactual diagnostic](counterfactual-screening-diagnostic.md).

## Limits and next evidence

The runner selects fixture-known spans; this is not an independent human masking exercise. Four synthetic pairs do not represent applicants or demographic groups. The check compares keyword scores and required-skill mention flags only; it does not establish equal ranking, evidence selection, model behavior, hiring outcomes, or fairness. Masking can miss identity cues, remove useful evidence, and leave proxies such as education or location. A reviewer should inspect both the displayed source and job evidence. The team still needs independent review of broader counterfactual cases and must document any failures before making fairness claims.
