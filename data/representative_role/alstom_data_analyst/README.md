# Public-role evaluation fixture: Alstom Data Analyst, Cairo

This directory contains a short paraphrased summary of a real employer-posted
role and wholly fictional résumés for development evaluation. The employer's
public listing identifies a Cairo Data Analyst role, dated 29 November 2026,
with requisition ID 534396. It describes operational-data analysis, SQL,
Excel, Power BI, dashboards, reports, KPIs, data quality, and collaboration.

Source: <https://jobsearch.alstom.com/job/Cairo-Data-Analyst/1461570633/>.
The employer page was retrieved on 7 December 2026 and confirms the Cairo
Data Analyst (ROS-PI) role, requisition 534396, and a publication date of
29 November 2026. The page was retrievable, but whether it currently accepts
applications was not independently verified. The source is a role reference,
not an employer-approved screening rubric.

`role.json` is a concise paraphrase, not the complete job advertisement or an
official rubric. Its six exact-phrase screening terms are proxy fields for
repeatable development checks, not calibrated weights or proof of qualification.
Degree, communication, and problem-solving context is retained separately and
is deliberately excluded from the lexical score. Human HR review remains
necessary.

`cases.json` contains thirteen invented profiles, ten proposed pairwise
orderings, one name counterfactual, and one insufficient-evidence case. Every
profile and expected ordering is draft material written for the evaluator; it
has not been independently validated and does not establish hiring accuracy,
absence of bias, fairness, or a representative applicant distribution. The
Arabic example is mixed-language and includes English tool names; it does not
validate broad Arabic résumé matching.

No real applicant information is included. A fresh independent review packet
can be created with `backend/review_representative_role.py` using this directory's
role and dataset paths. Keep the separate manifest private from the reviewer.
