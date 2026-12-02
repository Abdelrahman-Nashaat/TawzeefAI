# Representative-role human review

This procedure prepares a human review of ten synthetic résumé comparisons for
a selected representative role. By default it uses the original test fixture
in `data/representative_role/`; for a current Cairo employer-posted role, use
the Alstom Data Analyst summary and fictional profiles in
`data/representative_role/alstom_data_analyst/`. It freezes the actual
`score_resume` keyword-mention outputs as a **baseline**, not the human-reviewed
weighted rubric or an automated hiring decision. The profiles and role summary
are fictional or paraphrased test data. This procedure does not create a human
judgment: a real independent reviewer must supply and attest to one.

From `backend`, choose two new output paths outside the repository:

```powershell
uv run --locked python review_representative_role.py prepare --packet C:\temp\review-packet.json --manifest C:\temp\review-manifest.json
```

For the Alstom role, pass the same explicit role and dataset paths to both
`prepare` and `report`:

```powershell
uv run --locked python review_representative_role.py prepare `
  --role ..\data\representative_role\alstom_data_analyst\role.json `
  --dataset ..\data\representative_role\alstom_data_analyst\cases.json `
  --packet C:\temp\alstom-review-packet.json `
  --manifest C:\temp\alstom-review-manifest.json
```

The role summary was paraphrased from the employer's public Cairo job listing
at <https://jobsearch.alstom.com/job/Cairo-Data-Analyst/1461570633/>. Its exact
screening phrases and synthetic expected orderings remain draft and are not an
official employer rubric.

To give a reviewer a fillable PDF instead of the JSON form, install the locked
development tools and render the same blinded packet:

```powershell
uv sync --locked --group dev
uv run --locked --group dev python ..\scripts\render_representative_review_packet.py `
  --packet C:\temp\alstom-review-packet.json `
  --output C:\temp\alstom-review-packet.pdf
```

The PDF preserves the shuffled pairs and opaque pair IDs, includes fillable
choice and rationale fields, and contains no system scores, hidden labels or
profile IDs. It also includes a reviewer-name field and a required
independence-attestation checkbox. The renderer rejects packet files that
contain unexpected pair keys.

After an independent reviewer completes the packet, use the same paths and
role-data arguments to produce the agreement report:

```powershell
uv run --locked python review_representative_role.py report `
  --role ..\data\representative_role\alstom_data_analyst\role.json `
  --dataset ..\data\representative_role\alstom_data_analyst\cases.json `
  --packet C:\temp\alstom-review-packet.json `
  --manifest C:\temp\alstom-review-manifest.json
```

If the reviewer returns the completed fillable PDF, first import it into a new
JSON packet. Keep the original blank packet and manifest private:

```powershell
uv run --locked python review_representative_role.py import-pdf `
  --packet C:\temp\alstom-review-packet.json `
  --completed-pdf C:\temp\alstom-review-completed.pdf `
  --output C:\temp\alstom-review-completed.json
```

Then use `alstom-review-completed.json` as `--packet` in the `report` command.
The importer requires the reviewer name, checked independence attestation, one
valid choice and a rationale for each pair, and writes a new file without
overwriting the source packet.

When two reviewers have returned separately prepared packets, compare them
with the private manifests using the same role and dataset:

```powershell
uv run --locked python review_representative_role.py consensus-report `
  --role ..\data\representative_role\alstom_data_analyst\role.json `
  --dataset ..\data\representative_role\alstom_data_analyst\cases.json `
  --packet-a C:\private\R1-completed.json `
  --manifest-a C:\private\R1\review-manifest.json `
  --packet-b C:\private\R2-completed.json `
  --manifest-b C:\private\R2\review-manifest.json
```

The consensus report maps each shuffled A/B choice back to its fictional
candidate before comparing reviewers. Ties are preserved; uncertain choices
and reviewer disagreements remain unresolved instead of being counted as
correct. It reports system agreement only on resolved reviewer consensus, and
marks the suggested 8-of-10 outcome as met only when all ten cases have
consensus and at least eight match. It does not use the fixture's draft labels
to establish ground truth.

Create the output directory first. Neither file may exist, and the two paths
must differ. The packet contains a job summary and shuffled, pseudonymized
pairs, without draft expected rankings, system scores, or the case mapping. The
manifest contains the mappings and frozen full outputs; keep it away from the
reviewer until review is complete. Names are not sent in the packet, but the
synthetic source profiles are public: this is practical blinding for a reviewer
who has not examined the source dataset, not a guarantee of anonymity or
independence. Do not use the optional random seed in a real review if it has
been shared with the reviewer.

The reviewer fills in their name and independence attestation, then chooses `A`,
`B`, `tie`, or `uncertain` and supplies a rationale for every pair. Review
requires human judgment of job-related evidence; a choice is not a hiring
decision. The reviewer should not inspect the manifest, source labels, or system
results during review. Do not edit the role, profiles, pair IDs, or instructions.

After review, use the same source files and code version:

```powershell
uv run --locked python review_representative_role.py report --packet C:\temp\review-packet.json --manifest C:\temp\review-manifest.json
```

The report compares the reviewer's pairwise choices with the frozen keyword
scores. Ties are counted explicitly; uncertain judgments are excluded from the
agreement denominator and reported separately. The report does not use the
dataset's draft expected rankings. It records reviewer identity, the counts and
the frozen manifest fingerprint, but does not independently verify reviewer
identity or independence. The fingerprints detect accidental changes rather
than malicious forgery. The script rejects changed packets, datasets, scorer,
blinding code, evaluator or PDF renderer; use a new study for changed inputs.

Multiple reviewers, an independently curated held-out set, inter-reviewer
agreement and a manual time study are still needed for stronger conclusions.
Do not describe a generated packet, a test fixture, or agreement with one
reviewer as validated hiring accuracy, fairness, or time savings.
