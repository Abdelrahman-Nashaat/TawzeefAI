# Experimental PostgreSQL core-data rehearsal

This offline rehearsal copies and verifies five core tables by default: `users`,
`sessions`, `jobs`, `applications`, and `audit_events`. Active session token
hashes and expiry values are copied with their user foreign keys and expiry
index. The optional `--include-lifecycle` flag also copies interview, offer,
notification, candidate booking/cancellation, slot-batch, and Google delivery
and recovery state, including per-generation Gmail attempts; screening history, provisional screening snapshots and
their job/application revisions; and screening thresholds with their history.
It also copies résumé mask
revisions, prior scores, and field reviews. It copies rubric criteria, evidence,
assessments, publication state,
audit records, and triage thresholds. It installs résumé-source,
publication-invalidation, Google context-revision, and HR review status
revision triggers. It copies persisted conversation threads and turns,
knowledge documents and settings, job audit events, recruitment workflow state,
automatic-screening backfill and worker-lease state, HR review references, and
admin audit/grant records, then resets copied identity sequences before
enabling triggers.
With `--include-lifecycle`, the rehearsal also recognizes the optional
LangGraph review-state tables and the SQLite `checkpoints`/`writes` tables.
Checkpoint records are translated with LangGraph's SQLite and PostgreSQL saver
APIs, all pending-write fields and blobs are compared after import, and
checkpoint tuples are compared through the saver API. The PostgreSQL saver migrations run in the new
schema; if checkpoint migration fails after the relational copy, the entire
new schema is dropped. A synthetic LangGraph checkpoint and pending-write
fixture has been migrated against disposable PostgreSQL and compared through
both saver APIs. The complete rehearsal integration module passes 13 tests
against randomized temporary schemas. This does not establish graph runtime
parity or production migration readiness.

The application continues to use SQLite; neither option produces a complete
migration or operational database. Admin authorization behavior, graph runtime
parity, and other application behavior remain excluded. Do not use the
resulting schema as an operational database or run this experiment on real
candidate or employee data.

The offer recipient column is copied as stored, including nulls for legacy
offers whose original recipient has not been established. See
[offer recipient migration](offer-recipient-migration.md).

The source must be a current-format synthetic SQLite database. The code opens it
read-only, starts one consistent read snapshot, checks the exact expected table
columns and SQLite foreign keys, and copies into a **new** PostgreSQL schema.
An existing schema is never replaced. The destination transaction creates the
selected tables and their indexes, enforces their defined foreign keys, then
compares every copied value with the source snapshot before committing. Unsupported schema,
types, nulls, embedded NULs, foreign-key errors, or verification failures abort
the transaction. The process may hold a SQLite read transaction for the duration
of the copy; run offline with a disposable database. Timestamps and JSON fields
remain text to preserve the source values rather than guess conversions.

The tables include password hashes, résumé text, review excerpts, knowledge
documents, source context, and conversation content if present in the source.
The command prints only counts and a partial-rehearsal marker, but PostgreSQL
stores copied values in full. Use synthetic data and a private disposable test
database, restrict access, and never place a database connection string in the
repository or terminal history. Database connection credentials belong in a
temporary process environment variable.

## Verify with a disposable PostgreSQL database

Prepare a separate disposable PostgreSQL database and install the repository's
locked `postgres` extra in an isolated environment. Set
`TAWZEEF_TEST_POSTGRES_DSN` privately to its connection string, then run from
`backend`:

```powershell
uv run --locked --extra postgres pytest -q tests/test_postgres_core_rehearsal.py
```

The tests create randomized schemas with a `tawzeef_rehearsal_test_` prefix,
populate them only from freshly created synthetic SQLite databases, and drop only
those generated schemas at completion. They verify value equality, foreign keys,
rollback, source changes during copying, rejection of unknown source columns,
and non-overwrite of an existing schema. Without the DSN or optional dependency,
the real PostgreSQL tests are skipped and must not be reported as passing.

## Create a schema for the experimental PostgreSQL demo

The explicit `--application-demo-schema` option copies the full mapped
lifecycle into a new schema named `tawzeef_exp_<8-32 lowercase letters or
digits>` and adds the demo-mode metadata marker. The experimental PostgreSQL
app can then run its additive startup migrations and use the copied data. Use
this only with a synthetic SQLite source and a disposable PostgreSQL database;
the source may contain passwords, résumé text, evidence excerpts, and employee
conversation content. For booked interviews, this mode maps SQLite's
`interview_slots.interview_id` relation to the PostgreSQL app's nullable
`interviews.slot_id` relation, converts interview and slot timestamps to
`timestamptz`, converts the SQLite slot withdrawal flag to a PostgreSQL boolean,
preserves completed-interview state, converts offer timestamps, and adds the
scheduling defaults expected by the application. A disposable end-to-end
regression starts the migrated app, reads a completed interview, creates a slot
as HR, books then cancels it, presents an offer, records candidate acceptance,
and records the HR hire decision. These are explicit compatibility steps for
this demo schema; they do not switch the main SQLite app, establish full runtime
parity, or make the PostgreSQL app suitable for real recruitment data or
production.

Set `TAWZEEF_POSTGRES_REHEARSAL_DSN` privately to a disposable PostgreSQL
database, choose a new `tawzeef_exp_` schema, and include the complete lifecycle
map:

```powershell
uv run --locked --extra postgres python -m app.postgres_core_rehearsal `
  --source path-to-synthetic.sqlite3 `
  --schema tawzeef_exp_a1b2c3d4 `
  --include-lifecycle `
  --application-demo-schema
```

After the copy succeeds, start the separate experimental app against that
schema with the same disposable database connection and `seed_demo` mode:

```powershell
$env:TAWZEEF_POSTGRES_DSN = $env:TAWZEEF_POSTGRES_REHEARSAL_DSN
$env:TAWZEEF_POSTGRES_SCHEMA = 'tawzeef_exp_a1b2c3d4'
& .\start-postgres-demo.ps1
```

The source database supplies the accounts and sample data. The existing-schema
startup path does not insert the launcher's public demo accounts or sample jobs.
The schema marker remains in demo mode because this migration path is
synthetic-only. Do not run the experimental app against a migrated schema
containing real candidate or employee data.

## Run an offline synthetic rehearsal

Set `TAWZEEF_POSTGRES_REHEARSAL_DSN` privately to a disposable PostgreSQL
database. Then use a new schema with the required prefix and a separate
synthetic source:

```powershell
uv run --locked --extra postgres python -m app.postgres_core_rehearsal --source path-to-synthetic.sqlite3 --schema tawzeef_rehearsal_example
```

To include the selected lifecycle, screening, mask, rubric, and graph state, add
`--include-lifecycle` to the command. This option requires the expected current
schema for selected application tables and a fresh PostgreSQL schema. If source
checkpoints exist, the PostgreSQL connection must use autocommit for LangGraph's
index migrations. It still leaves application query, transaction, authorization,
and runtime behavior out.

The caller owns and must later remove the schema using their normal PostgreSQL
administration process. This command never deletes or overwrites one. Do not use
the printed counts as evidence of complete migration: full schema and data
coverage, application query and transaction changes, authorization boundaries,
graph runtime parity, external integration locking, consistency at cutover,
recovery, and end-to-end PostgreSQL verification remain required.
