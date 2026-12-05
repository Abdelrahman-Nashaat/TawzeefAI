# Local hybrid-search experiment

This is an opt-in experiment. A separate endpoint and UI button use PostgreSQL
and pgvector when explicitly enabled; the normal answer and chat paths remain
lexical unless separately opted in as described below. The experiment retrieves
candidate excerpts from HR-uploaded knowledge documents,
not verified answers, jobs, or the bundled policy fixtures. Similarity is not
proof of relevance or factual support; the threshold is not production calibrated.

`backend/app/semantic_experiment.py` uses a pinned local multilingual E5 ONNX
model, tokenizes and embeds on CPU, and compares only currently authorized
passages using sqlite-vec in an in-memory database. It combines vector and
existing BM25 ranks and rechecks each source after inference. It does not
send documents or questions over a network or persist vectors. A caller must
derive the role from the authenticated server session, not user input.
The separate optional Groq integration can send selected excerpts externally;
this experiment does not invoke it.

The PostgreSQL path (`app/postgres_retrieval.py`) computes local embeddings,
stores vectors and opaque source identifiers in pgvector, ranks only IDs and
content revisions authorized by the current SQLite state, combines vector and
BM25 ranks, and rechecks active sources before returning their text. It rebuilds
the role-, optional collection-, job- and section-specific index on each search.
Up to 500 authorized and filtered passages may be searched. The top 100 vector
and top 100 lexical candidates are fused, so a lexical hit outside the vector
window can still be returned. All selected passages are embedded again on each
query: larger collections can be slow and this is not a scalable index. Embeddings
can persist in PostgreSQL until the corresponding index is refreshed, even after a document
is disabled; database storage still needs protection. Account revocation is
checked again before the endpoint returns. This is a local demo, not a general
guarantee against every concurrent access or leakage scenario.

## Setup

From `backend`, install the pinned optional dependencies:

```powershell
uv sync --extra semantic
```

Place these two official files under `TawzeefAI/.tooling/multilingual-e5-small/`:

- `model.onnx`: [quantized multilingual-e5-small ONNX](https://huggingface.co/intfloat/multilingual-e5-small/resolve/6a0d452/onnx/model_qint8_avx512_vnni.onnx)
- `tokenizer.json`: [tokenizer](https://huggingface.co/intfloat/multilingual-e5-small/resolve/6a0d452/tokenizer.json)

The component checks both SHA-256 hashes against the pinned upstream files
before loading. The model is an AVX512-VNNI quantized export; it ran using CPU
ONNX Runtime on this development machine, but compatibility and performance
must be tested on each target CPU. Model files are ignored by Git.

To use the PostgreSQL experiment entirely in Docker, run
`start-docker-demo.ps1 -Hybrid` from the project root and open
`http://127.0.0.1:18000/`. Alternatively, start Docker with
`start-docker-demo.ps1`, run `start-hybrid-demo.ps1` and open
`http://127.0.0.1:8000/` for the host version. Have HR add a synthetic policy
document, then use the experimental button on the knowledge panel. The optional
collection selector limits this experimental endpoint to uploaded documents of
the selected type; omitted selection searches all currently authorized uploaded
documents. An optional job filter returns only uploaded documents explicitly
linked to that job; it excludes unlinked documents. An optional section filter
matches the exact heading of newly uploaded DOCX files with Word heading styles;
documents without known sections are excluded when it is set. Past-hire patterns remain
HR-only regardless of these selectors. The
The same collection, job, and section filters apply to the primary authenticated
knowledge-answer endpoint and its regular answer form. They do not filter saved
conversations, published jobs, or bundled fixtures. These logical vector
namespaces are not independent physical databases. The host
and container have separate SQLite databases. The host's regular answer button
can use Groq if the local key is present; the Docker demo does not enable Groq.
Do not use real data in either demo. If the database or model is unavailable,
the experimental endpoint reports an error and normal search remains available.

To additionally test hybrid candidates in the ordinary knowledge answer and
saved-conversation flows, run the host demo with
`$env:TAWZEEF_USE_HYBRID_ANSWERS='1'; .\start-hybrid-demo.ps1` from the project
root. This independent opt-in also requires `TAWZEEF_ENABLE_HYBRID=1`, the
local model, and PostgreSQL configured by that script. Unset the variable after
the test with `Remove-Item Env:TAWZEEF_USE_HYBRID_ANSWERS`. Ordinary answers
then interleave the experimental document candidates with lexical results,
including job and sample sources, and recheck each candidate against current
authorized source content. Session and source permissions are rechecked before
source excerpts are sent to the provider and again before returning or
storing it. A failed or busy hybrid search falls back to lexical search with a
notice. There remains a race after the last check and before a provider call;
these controls do not eliminate all disclosure risk. The hybrid index still
covers uploaded documents only, not all three capstone collections, and it does
not have a separate reranking model. Do not infer answer accuracy from citations
or from similarity scores.

An optional, pinned multilingual cross-encoder can rerank only the top 20
vector/BM25-fused candidates drawn from passages authorized for the current
role and filters. In the local SQLite path the fused candidates also pass the
similarity threshold; the PostgreSQL path retains lexical matches even below
that vector threshold. The model runs locally on CPU and does not send text to
a service. Enable it for the host demo with
`start-hybrid-demo.ps1 -Reranker`; without that switch it stays disabled. The
model and tokenizer must be present in `.tooling/multilingual-reranker/` and
are checked against pinned SHA-256 hashes before use. Its logits only order
passages: they are not relevance probabilities, evidence, or confidence scores.
The candidate permissions and source revisions are still checked again after
reranking. The model is `Horizon-Labs/multilingual-reranker-small`, pinned to
revision `ab6e3ce89956cd33d919807137848b90a5cce77d`; its model card identifies
Apache-2.0 licensing and fine-tuning from MIT-licensed mmBERT-small. Its
multilingual test claims should not be treated as an independent evaluation of
this hiring-policy corpus.

## Evaluation

```powershell
cd backend
uv run --extra semantic python -m app.semantic_evaluation ..\.tooling\multilingual-e5-small
uv run --extra semantic pytest tests/test_semantic_experiment.py -q
```

The SQLite benchmark uses nine synthetic development questions, including three
unanswerable questions, and reports three diagnostic thresholds. It is far too
small to choose a threshold or prove accuracy. Before relying on this integration, use a
separate labeled Arabic/English set, test false returns and missing evidence,
validate page citations, audit authorization and revocation, measure resource
use at realistic corpus sizes, and review the results independently.

For a reproducible retrieval-only comparison on the capstone's synthetic
handbook, 30 supported questions, and four negative cases, run from `backend`
with the pinned model available at `../.tooling/multilingual-e5-small`:

```powershell
uv run --locked --extra semantic python -m app.evaluate_capstone_hybrid
```

To compare the same synthetic cases with the optional cross-encoder, add
`--reranker-dir ..\.tooling\multilingual-reranker`. The evaluator records
ranking outcomes, negative returns, and language slices for the same authored
cases. This is a development comparison only; labels are not independently
reviewed and must not be used to claim policy accuracy or hiring validity.
The recorded output is in
[`capstone-reranker-evaluation-results.json`](capstone-reranker-evaluation-results.json)
with source dataset SHA-256 `d3a4f1e7204799709390c4977d93659b6bc7250bc31e438294dedafa1089e724`.

The evaluator uses the local `search_hybrid()` function and a temporary SQLite
database, caches only the fixed passage vectors in memory, preserves each
section's audience, and checks thresholds 0.75, 0.80, and 0.85. It reports
supported source hits, one employee no-support question, and three candidate
queries whose expected result is denial or abstention. The latter check is role
filtering inside the retrieval function, not authenticated endpoint security.
No answer is generated and the results do not establish that a returned passage
supports the question.

On 2026-12-01, the evaluator returned the expected source first and within the
top three for 30/30 supported questions at 0.75 and 0.80; at 0.85 it did so for
24/30. The employee no-support question returned an unverified candidate at
0.75 and none at 0.80 or 0.85. No forbidden source was returned for the three
candidate-role queries at any threshold. The clean run used Git revision
`c8dbb3004ac3af06d046be4e63c7f25eca6ecffe`, dataset SHA-256
`fb1a38f4aba4628bd88b254d51f2ca4e44f444b1f9e6af53a206ff438dd19e5e`, and
expected model/tokenizer hashes verified by `LocalE5`; mean query time was
0.030 seconds with passage-vector caching on this machine. These are draft-labeled
development results on one small synthetic set. They do not justify changing
the default threshold or the normal lexical answer path; independent human
labels and a larger held-out set are still needed.

On the same nine development questions, the PostgreSQL hybrid path returned
the expected source first for 5/6 answerable questions and within the top three
for 5/6 at similarity 0.85; it returned no source for 3/3 unanswerable examples.
At 0.80 it found 6/6 within the top three but returned a source for 1/3
unanswerable examples. These are diagnostic results from a tiny synthetic set,
not an independent test or an estimate of real-world answer accuracy.

### Capstone PostgreSQL API diagnostic (2026-12-01)

Run the authenticated PostgreSQL endpoint evaluator from `backend` only against
a disposable database named `tawzeef_test_<32 lowercase hex digits>` with
pgvector installed and the pinned local model present:

```powershell
uv run --locked --extra semantic --extra postgres python -m app.evaluate_capstone_postgres_hybrid
```

Set `TAWZEEF_TEST_POSTGRES=1` and `TAWZEEF_TEST_POSTGRES_DSN` in the process
environment for that invocation. The evaluator rejects other database names,
creates and drops only its randomly named schema, and uses the authenticated
demo API. The recorded run used a fresh PostgreSQL 17/pgvector container with a
temporary filesystem, a random loopback-only port, and no persistent volume;
the container was removed after the run. It loaded only the 15-page synthetic
staff handbook, 30 bilingual supported questions, and four unsupported
questions. No candidate data, Groq request, email, or calendar action was used.

The evaluator made 68 API requests (34 cases in each mode). Lexical mode
returned the expected page as a source excerpt for 25/30 questions (English
13/15, Arabic 12/15). Hybrid mode also returned 25/30 as source excerpts. For
the five lexical misses (`cap-qa-13`, `cap-qa-18`, `cap-qa-20`, `cap-qa-25`,
`cap-qa-26`), it exposed the expected page only in the separate, unverified
semantic-suggestion list. Suggestions are leads for human review; they are not
answer sources and must not be counted as policy-answer success. Both modes
abstained on all four unsupported questions and returned no unsupported
suggestions. The harness recorded zero HTTP errors, authorization violations,
filter violations, citation violations, or restricted-source embedding leaks.

The adapter was tested from base revision `540df02` with SHA-256
`94cb17abc33abffd01d32551a531b727b98cd6d11daf0c44c31c97836b7d5370`.
The normalized fixture SHA-256 was
`6109778b08a1764e4fdf158b46df9114271f82728289f1bd91887c7dafa123db`; the
runtime hashes and pinned model/tokenizer hashes are included by the evaluator
output. These results are retrieval diagnostics on unreviewed synthetic labels,
not answer correctness, independent validation, fairness evidence, or a
production security guarantee. The suggestions improve candidate discovery in
these cases, but the hybrid endpoint still does not promote semantic-only hits
to cited answer sources.

### Capstone tokenizer normalization retest (2026-12-01)

After the initial PostgreSQL run, the lexical tokenizer received limited
English word-form mapping and light Arabic orthographic/clitic normalization.
The change was evaluated on the same synthetic development set that exposed the
misses; this is a development retest, not a held-out result. The capstone
evaluator then returned the expected source first for 30/30 questions in the
local app (15/15 English and 15/15 Arabic), with all four negative cases
abstaining. The same adapter was run again through the authenticated
PostgreSQL/pgvector API: both lexical and hybrid modes returned expected source
excerpts for 30/30 questions, abstained on 4/4 unsupported questions, and
returned no unsupported suggestions. The harness found zero HTTP, authorization,
filter, citation, or restricted-passage embedding violations across 68 requests.
The test used a disposable PostgreSQL 17 container with a temporary filesystem
and loopback-only port; the container was removed afterward.

The normalized tokenizer used in this run had SHA-256
`5c3887903d9614f94b63757b7dbc313c39e49a649d1274096088693286b345c8`; the
adapter and fixture hashes are recorded above. The change adds no third-party
stemming dependency.

This 30/30 is source-retrieval recall on these authored questions, not policy
answer accuracy or independent validation. On the separate 14-case
single-passage diagnostic, the revised lexical gate still returned 0/6 labeled
supported paraphrase passages and 0/8 unsupported passages; the existing E5
candidate gate returned 1/6 and 0/8 respectively at 0.85. This small diagnostic
shows that the capstone result does not demonstrate broad synonym coverage.
The source labels remain unreviewed, and no retrieval threshold or hiring rule
should be considered calibrated from these examples.

### Local SQLite semantic diagnostic rerun (2026-12-01)

The documented command `uv run --locked --extra semantic python -m app.semantic_evaluation ..\\.tooling\\multilingual-e5-small` was rerun on clean repository revision `f8d11f5c70b7b6af37cfb9af92f255aa44a2c5b8` with the pinned model and tokenizer hashes. On the same nine synthetic development questions, the local SQLite/`sqlite-vec` path returned expected sources within top three for 6/6 supported questions and returned candidates for 3/3 unsupported questions at threshold 0.75; at 0.80 it retained 6/6 support recall@3 with 1/3 unsupported false returns; at 0.85 it retained 3/6 support recall@3 and 0/3 unsupported false returns. Initialization took about 3.0 seconds, mean query time was 0.126 seconds, and peak working set was 552.4 MB on this machine. This result is distinct from the PostgreSQL endpoint run above. It demonstrates a small-set recall/abstention tradeoff, not a justified production threshold; keep the experiment opt-in and collect a larger independent labeled set before changing defaults.
