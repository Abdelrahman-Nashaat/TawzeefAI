# TawzeefAI setup

TawzeefAI is a local recruitment-assistant capstone prototype based on the project booklet and presentation. It uses synthetic data and is not ready for real applicant data or public deployment. See the [README](README.md) for current capabilities and the [requirements review](docs/pdf-requirements-gap.md) for the initial gap snapshot and current audit notes.

## Run locally on Windows

Install Python 3.12 or 3.13 and `uv`. From PowerShell in the repository root:

```powershell
cd backend
uv sync --locked
cd ..
& .\start-demo.ps1
```

Open <http://127.0.0.1:8000/> and press `Ctrl+C` to stop the server. The script enables publicly documented demo accounts and binds to localhost. Use synthetic data only. The local SQLite database persists between runs; demo credentials are listed in the [README](README.md).

For optional local semantic résumé screening, prepare the pinned model as described in [local semantic experiment](docs/local-semantic-experiment.md) and run `& .\start-demo.ps1 -SemanticScreening`. For the separately configured Windows Google integration, run `& .\start-demo.ps1 -Google`. The switches can be combined. Semantic suggestions are unverified and require HR review.

For optional local OCR on Windows, install Tesseract OCR and the selected language data, then run `& .\start-demo.ps1 -Ocr`. See [bilingual OCR setup](docs/bilingual-ocr.md) for the optional English and Arabic models. The startup script installs the locked optional Python dependencies through `uv`; Tesseract itself is a separate executable. It is found on `PATH` or at the standard Windows installation location. Choose OCR on each scanned PDF upload. OCR processes up to five pages without extracted text per upload, can misread content, and cannot detect image text on a page that already has extracted text. Review original documents and OCR-derived citations; the application stores extracted text, not the original PDF, so retain the original separately. OCR is disabled by default and unavailable through the Docker startup script.

## Run the local Docker demo

Start Docker Desktop and wait for its engine, then run:

```powershell
& .\start-docker-demo.ps1
```

Open <http://127.0.0.1:18000/>. The app's `/api/health` route reports process liveness; `/api/ready` checks that its initialized SQLite database can read the core users and applications tables. Docker uses the readiness route for its app health check. The app container runs as an unprivileged user, drops Linux capabilities, uses a read-only root filesystem, and writes application data only to its mounted database volume and temporary memory filesystem. The startup script prepares ownership of an existing SQLite volume before replacing the container. It creates a local random PostgreSQL password in `.tooling/docker-postgres.env`, which is excluded from Git. Keep this file with the Docker data: changing the file does not change the password of an existing database. Containers bind to localhost and use known demo credentials; this is not a production setup.

To enable experimental hybrid retrieval in Docker, prepare the model described in [local semantic experiment](docs/local-semantic-experiment.md) and run `& .\start-docker-demo.ps1 -Hybrid`. The app stores primary data in SQLite; PostgreSQL/pgvector is used by the optional retrieval index. Docker data is separate from direct-run SQLite data. To stop containers while retaining volumes:

```powershell
docker compose --env-file .tooling/docker-postgres.env --project-name tawzeefai-local down
```

Deleting volumes deletes their data. Windows Credential Manager credentials are not available in the Linux container.

To run the separate experimental PostgreSQL application instead, use
`& .\start-docker-demo.ps1 -Postgres` and open <http://127.0.0.1:18001/>.
It uses a separate `tawzeefai-postgres-local` Compose project and persistent
PostgreSQL volume; it does not migrate either SQLite database. Its database is
accessible only to the Compose network, and the app port binds to localhost.
The demo trusts its configured Docker bridge gateway as a local peer. Do not
attach untrusted containers to its network or publish the app on another interface.
It uses the same local password file and synthetic demo credentials. It uses
lexical knowledge search by default. To enable its experimental pgvector hybrid
retrieval, prepare the local model as described in
[local semantic experiment](docs/local-semantic-experiment.md), then run
`& .\start-docker-demo.ps1 -Postgres -Hybrid`. The model is mounted read-only;
hybrid ranking is an unverified aid, so inspect cited sources and use synthetic
data. To stop it while keeping its data:

```powershell
docker compose --env-file .tooling/docker-postgres.env --project-name tawzeefai-postgres-local -f docker/compose.postgres-demo.yaml down
```

The PostgreSQL demo does not grant account-administration capability to its
public synthetic demo accounts. Start it first, then create the first employee
administrator once inside its app container:

```powershell
docker compose --env-file .tooling/docker-postgres.env --project-name tawzeefai-postgres-local -f docker/compose.postgres-demo.yaml exec app uv run --locked --extra postgres python -m app.postgres_admin_users --username localadmin --display-name "Local Admin"
```

The command prompts for a new password twice and refuses if an administrator
already exists. Account administration is separate from HR access and includes
account creation, role/active/admin capability changes, password resets,
session revocation, and an audit view. It is available in the PostgreSQL
interface; this remains local experimental functionality, not a production
identity system. If launching the PostgreSQL demo directly on the host instead
of with Docker, run the same Python module from `backend` while
`TAWZEEF_POSTGRES_DSN` and `TAWZEEF_POSTGRES_SCHEMA` are set in that process.

For a host-run PostgreSQL instance without public demo accounts or seeded jobs,
configure a **new** disposable schema and run
`& .\start-postgres-demo.ps1 -NoDemo -Port 18080`. In another PowerShell
terminal, set the same private DSN and schema and run the administrator
bootstrap command from `backend` in [the PostgreSQL guide](docs/postgres-experimental-api.md).
The schema is marked as no-demo and cannot later be reopened in demo mode.
This only removes demo seeding; the PostgreSQL application is still an
incomplete experimental slice and the primary application remains SQLite.

## Checks

From `backend`, run the relevant checks after changes:

```powershell
uv run --locked pytest -q
uv run --locked ruff check .
uv run --locked python evaluate.py
uv run --locked python evaluate_capstone.py
uv run --locked python evaluate_capstone_pdf.py
```

These commands are instructions, not claims that checks passed. Evaluation examples are synthetic and their draft labels have not been independently approved.

## Model, secrets, and Google integration

Groq is off by default. To enable it, set `GROQ_API_KEY` to a newly rotated key in the current PowerShell process and pass `-Groq` to the launcher. Revoke any key previously shared in chat; do not store keys in `.tooling`, code, or tracked files. The [README](README.md) shows a masked PowerShell prompt that avoids putting the key in command history. `.tooling/`, `.env` files, local databases, and virtual environments are excluded from Git. Never commit credentials or real applicant data.

With Groq enabled, questions and authorized policy passages may be sent to the provider; use synthetic data and review the source. A citation or exact quotation does not establish that an answer is relevant or complete. See the [README](README.md) for experimental settings and limits.

See [Google integration](docs/google-integration.md) for OAuth setup and permissions. One controlled synthetic Calendar lifecycle completed through the app: Google accepted a private, attendee-free event, the app removal route returned `removed`, and a separate local cancellation then succeeded. The Calendar removal route must be used before locally cancelling the scheduled interview. A separate creation attempt was recorded as `uncertain` and its event ID returned 404 on reconciliation. The synthetic Gmail outbox send was accepted by Google and returned a provider message ID, but inbox receipt remains unverified. External actions require separate HR review and confirmation; enabling the integration does not send anything by itself.

## Create a local administrator

The demo does not create an administrator with a default password. Stop the server and run from `backend`:

```powershell
uv run --locked python -m app.admin_users --database tawzeefai.sqlite3 --username localadmin --display-name "Local Admin"
```

The command prompts interactively for a new password twice and works only before an administrator exists. The administrator has the employee role plus a separate account-management capability; this does not grant HR access to candidate records. Account changes revoke sessions for subsequent requests, although operations already in progress may finish.

## Remaining work

The application includes a five-stage, resumable LangGraph review workflow with parser, matching, policy, scheduler, and status specialists. Four stages use bounded local operations; policy retrieval and answers require an explicit HR question. This is not five independent model-driven agents, and reliable policy-answer quality still needs independent review. SQLite stores primary application data; PostgreSQL/pgvector is used by separate experimental demos and optional retrieval. The synthetic Gmail outbox send was accepted by Google and returned a provider message ID; inbox receipt remains unverified. One synthetic Calendar creation, app-level removal, and local-cancellation sequence succeeded; ambiguous-operation recovery remains unverified. Independent human ranking and policy review, a manual screening-time study, broader security and file-format review, and production deployment remain incomplete or unverified. Review the [README](README.md) and [team status report](output/pdf/TawzeefAI-Team-Status.pdf) for current evidence; setup instructions or installed tools alone do not prove project completion.
