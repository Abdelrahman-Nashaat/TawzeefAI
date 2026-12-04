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
exact `(method, path)` overlap and differences. Route aliases, different
request/response models, access-control behavior, side effects, transactions,
and user-interface coverage require manual review. An overlap is not evidence
that the two implementations behave the same.

## Current inventory observed 4 December 2026

The current source returned 121 SQLite operations and 100 PostgreSQL-demo
operations. Forty-eight operation pairs had the same method and path; 73
SQLite operations and 52 PostgreSQL-demo operations did not overlap exactly.
The SQLite inventory has increased by two operations since the earlier
119-operation snapshot. Some differences are intentional renames: for example,
SQLite job creation is `POST /api/jobs`, while the PostgreSQL demo creates
jobs at `POST /api/hr/jobs`.

These numbers are a raw inventory, not a finding that 73 features are absent.
The PostgreSQL demo's explicit experimental-scope notice remains accurate. The
main application still stores user, application, workflow, audit, conversation,
and review data in SQLite.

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
