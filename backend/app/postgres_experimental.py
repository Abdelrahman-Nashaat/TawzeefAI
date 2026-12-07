"""PostgreSQL-only, synthetic recruitment slice of the local API.

This mode is deliberately incomplete and must not be used for real data. It
mounts only the routes implemented here; SQLite routers are never mounted.
"""

import hashlib
import ipaddress
import json
import os
import re
import secrets
import time
from contextlib import asynccontextmanager, contextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path, PurePath
from threading import BoundedSemaphore
from typing import Annotated, Literal
from urllib.parse import urlsplit

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg import sql
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field

from app.application_store import submit_application
from app.auth import (
    COOKIE_NAME,
    SESSION_SECONDS,
    User,
    hash_password,
    require_owner_or_hr,
    token_digest,
    verify_password,
)
from app.auth_store import InvalidAccount, issue_session, session_user
from app.candidate_screening import (
    MAX_PREVIEW_BYTES,
    MAX_PREVIEW_CHARS,
    MAX_PREVIEW_SKILL_CHARS,
    MAX_PREVIEW_SKILL_JSON_CHARS,
    MAX_PREVIEW_SKILLS,
)
from app.document_text import (
    MAX_FILE_BYTES,
    OCR_NOTICE,
    DocumentTextError,
    extract_document_text,
    extract_pdf_pages_with_ocr,
    require_ocr_enabled,
)
from app.observability import configure_observability
from app.postgres_admin_users import DDL as ADMIN_USER_DDL
from app.postgres_admin_users import install_routes as install_admin_user_routes
from app.postgres_agent import install_routes as install_agent_routes
from app.postgres_audit import install_routes as install_audit_routes
from app.postgres_candidate_status import candidate_stage
from app.postgres_conversations import DDL as CONVERSATION_DDL
from app.postgres_conversations import install_routes as install_conversation_routes
from app.postgres_duplicates import install_routes as install_duplicate_routes
from app.postgres_evaluation import install_routes as install_evaluation_routes
from app.postgres_feedback import DDL as FEEDBACK_DDL
from app.postgres_feedback import install_routes as install_feedback_routes
from app.postgres_graph_review import DDL as GRAPH_DRAFT_DDL
from app.postgres_graph_review import install_routes as install_graph_review_routes
from app.postgres_jobs import DDL as JOB_AUDIT_DDL
from app.postgres_jobs import install_routes as install_job_routes
from app.postgres_knowledge import AUDIT_DDL as KNOWLEDGE_AUDIT_DDL
from app.postgres_knowledge import DDL as KNOWLEDGE_DDL
from app.postgres_knowledge import SETTINGS_AUDIT_DDL as KNOWLEDGE_SETTINGS_AUDIT_DDL
from app.postgres_knowledge import SETTINGS_DDL as KNOWLEDGE_SETTINGS_DDL
from app.postgres_knowledge import install_routes as install_knowledge_routes
from app.postgres_provisional_queue import DDL as PROVISIONAL_QUEUE_DDL
from app.postgres_provisional_queue import install_routes as install_provisional_queue_routes
from app.postgres_resume_field_review import DDL as RESUME_FIELD_REVIEW_DDL
from app.postgres_resume_field_review import install_routes as install_resume_field_review_routes
from app.postgres_resume_mask import DDL as RESUME_MASK_DDL
from app.postgres_resume_mask import install_routes as install_resume_mask_routes
from app.postgres_resume_mask import masked_source as postgres_masked_source
from app.postgres_resume_structure import install_routes as install_resume_structure_routes
from app.postgres_rubric import (
    CRITERIA_DDL,
    EVIDENCE_DDL,
    HISTORY_DDL,
    HISTORY_INDEX,
    seed_job_criteria,
    validate_saved_review,
)
from app.postgres_rubric import DDL as RUBRIC_DDL
from app.postgres_rubric import WEIGHTS as RUBRIC_WEIGHTS
from app.postgres_rubric import install_routes as install_rubric_routes
from app.postgres_rubric_audit import DDL as RUBRIC_AUDIT_DDL
from app.postgres_rubric_audit import INDEX_DDL as RUBRIC_AUDIT_INDEX
from app.postgres_rubric_audit import install_routes as install_rubric_audit_routes
from app.postgres_rubric_audit import record_event as record_rubric_event
from app.postgres_scheduling import DDL as SCHEDULING_DDL
from app.postgres_scheduling import install_routes
from app.postgres_submission_notices import DDL as SUBMISSION_NOTICE_DDL
from app.postgres_submission_notices import install_routes as install_submission_notice_routes
from app.recruitment import (
    FIXTURE_FILE,
    application_view,
    job_data,
    normalize,
    score_masked_resume,
    screening_audit_details,
)
from app.recruitment import score_resume as preview_score_resume
from app.resume_mask import require_reviewed_mask

_SCHEMA = re.compile(r'^tawzeef_exp_[a-z0-9]{8,32}$')
_SCHEMA_VERSION = 2
_SCREEN_WORKERS = BoundedSemaphore(2)
_PREVIEW_WORKERS = BoundedSemaphore(2)


def score_resume(job: dict, source: dict) -> dict:
    """Score the current masked résumé through a patchable test seam."""
    require_reviewed_mask(source)
    return score_masked_resume(job, source)


WORKFLOW_DDL = (
    '''CREATE TABLE IF NOT EXISTS recruitment_workflows (
        application_id bigint PRIMARY KEY REFERENCES applications(id) ON DELETE CASCADE,
        last_step text NOT NULL CHECK (last_step IN (
            'screen','human_review','schedule_interview','await_interview','confirm_interview',
            'review_interview','prepare_offer','await_offer_response','review_offer',
            'finalize_hire','complete')),
        updated_at timestamptz NOT NULL DEFAULT clock_timestamp())''',
)


def _record_postgres_screening(db, application_id: int, actor_id: int, *, allow_advanced: bool = False) -> dict:
    """Persist one bounded HR screening in the caller's transaction."""
    row = db.execute('''SELECT a.*, j.required_skills, j.preferred_skills
        FROM applications a JOIN jobs j ON j.id=a.job_id WHERE a.id=%s
        FOR UPDATE OF a FOR SHARE OF j''', (application_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail='Application not found')
    if row['status'] != 'submitted' and not (allow_advanced and row['status'] == 'advanced'):
        raise HTTPException(status_code=409, detail='Application is not awaiting screening')
    source = postgres_masked_source(db, application_id)
    if source['status'] != 'reviewed':
        raise HTTPException(status_code=409,
                            detail='HR must review and save the résumé identity mask before screening or matching.')
    if (len(row['resume_text']) > 12000 or len(normalize(row['resume_text'])) > 16000
            or len(normalize(source['text'])) > 16000):
        raise HTTPException(status_code=422, detail='Resume exceeds experimental screening work limit')
    try:
        job = {key: json.loads(row[key]) for key in ('required_skills', 'preferred_skills')}
        if any(not isinstance(value, list) or len(value) > 20
               or any(not isinstance(skill, str) or len(skill) > 80 for skill in value)
               for value in job.values()):
            raise ValueError('Job requirements exceed work limit')
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail='Job requirements invalid or exceed screening work limit') from None

    score = score_resume(job, source)
    serialized = json.dumps(score, ensure_ascii=False)
    db.execute('''UPDATE applications SET score_json=%s,
        updated_at=to_char(clock_timestamp() AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.MS"Z"')
        WHERE id=%s''', (serialized, application_id))
    event = db.execute('''INSERT INTO audit_events(application_id,actor_id,action,details)
        VALUES (%s,%s,'screened',%s) RETURNING id''',
        (application_id, actor_id, screening_audit_details(score, serialized))).fetchone()
    db.execute('INSERT INTO screening_history(audit_event_id,score_json) VALUES (%s,%s)',
               (event['id'], serialized))
    job_revision = db.execute('SELECT revision FROM provisional_job_revisions WHERE job_id=%s',
                              (row['job_id'],)).fetchone()
    assignment_revision = db.execute('SELECT revision FROM provisional_application_revisions WHERE application_id=%s',
                                     (application_id,)).fetchone()
    required = score['required']
    db.execute('''INSERT INTO provisional_snapshots
        (application_id,job_id,job_revision,assignment_revision,source_context,source_revision,mask_revision,
         source_review_status,automatic_masked,additional_masked,score,required_mentioned,required_total,
         snapshot_kind,created_by,audit_event_id)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'scored',%s,%s)''',
        (application_id,row['job_id'],job_revision['revision'] if job_revision else 0,
         assignment_revision['revision'] if assignment_revision else 0,source['context_sha256'],
         source['source_revision'],source['mask_revision'],source['status'],source['automatic_masked'],
         source['additional_masked'],score['score'],sum(item['mentioned'] for item in required),
         len(required),actor_id,event['id']))
    return score


def _postgres_workflow_status(db, application_id: int) -> dict:
    application = db.execute('''SELECT id,candidate_id,status,score_json FROM applications
        WHERE id=%s FOR SHARE''', (application_id,)).fetchone()
    if application is None:
        raise HTTPException(status_code=404, detail='Application not found')

    interview = db.execute('''SELECT id,start_at,end_at,completed FROM interviews
        WHERE application_id=%s AND status='scheduled' ORDER BY id DESC LIMIT 1''',
        (application_id,)).fetchone()
    offer = db.execute('''SELECT status FROM job_offers WHERE application_id=%s AND recipient_id=%s
        ORDER BY id DESC LIMIT 1''', (application_id, application['candidate_id'])).fetchone()
    checkpoint = db.execute('''SELECT last_step,updated_at FROM recruitment_workflows
        WHERE application_id=%s''', (application_id,)).fetchone()
    status = application['status']
    screened = application['score_json'] is not None
    if status in ('hired', 'rejected', 'withdrawn'):
        next_step = 'complete'
    elif status == 'offered':
        next_step = {'presented': 'await_offer_response', 'accepted': 'finalize_hire'}.get(
            offer['status'] if offer else None, 'review_offer')
    elif not screened:
        next_step = 'screen'
    elif status == 'submitted':
        next_step = 'human_review'
    elif not interview:
        next_step = 'schedule_interview'
    elif not interview['completed']:
        start_at, end_at = interview['start_at'], interview['end_at']
        if (start_at.tzinfo is None or end_at.tzinfo is None
                or start_at.utcoffset() is None or end_at.utcoffset() is None):
            next_step = 'review_interview'
        else:
            next_step = 'confirm_interview' if end_at <= datetime.now(UTC) else 'await_interview'
    elif offer and offer['status'] in ('declined', 'withdrawn'):
        next_step = 'review_offer'
    else:
        next_step = 'prepare_offer'

    return {
        'application_id': application['id'],
        'status': status,
        'screened': screened,
        'interview': ({**dict(interview), 'completed': bool(interview['completed'])}
                      if interview else None),
        'next_step': next_step,
        'last_step': checkpoint['last_step'] if checkpoint else None,
        'updated_at': checkpoint['updated_at'] if checkpoint else None,
        'plan': ['screen', 'human_review', 'schedule_interview', 'await_interview',
                 'confirm_interview', 'prepare_offer', 'await_offer_response',
                 'finalize_hire', 'complete'],
        'mode': 'deterministic-human-supervised',
    }


_DDL = (
    '''CREATE TABLE metadata (version integer NOT NULL, demo_mode boolean NOT NULL)''',
    '''CREATE TABLE users (id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
        username text NOT NULL UNIQUE, display_name text NOT NULL,
        role text NOT NULL CHECK(role IN ('candidate','employee','hr')),
        password_hash text NOT NULL, active integer NOT NULL DEFAULT 1 CHECK(active IN (0,1)))''',
    '''CREATE TABLE sessions (token_hash text PRIMARY KEY, user_id bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        expires_at bigint NOT NULL)''',
    'CREATE INDEX sessions_expiry ON sessions(expires_at)',
    '''CREATE TABLE jobs (id text PRIMARY KEY, title text NOT NULL, location text NOT NULL,
        required_skills text NOT NULL, preferred_skills text NOT NULL, responsibilities text NOT NULL)''',
    '''CREATE TABLE applications (id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
        candidate_id bigint NOT NULL REFERENCES users(id), job_id text NOT NULL REFERENCES jobs(id),
        filename text NOT NULL, resume_text text NOT NULL, status text NOT NULL DEFAULT 'submitted',
        created_at text NOT NULL DEFAULT to_char(clock_timestamp() AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.MS"Z"'),
        updated_at text NOT NULL DEFAULT to_char(clock_timestamp() AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.MS"Z"'),
        score_json text, extraction_json text)''',
    'CREATE INDEX applications_owner ON applications(candidate_id,id DESC)',
    '''CREATE TABLE audit_events (id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
        application_id bigint NOT NULL REFERENCES applications(id), actor_id bigint NOT NULL REFERENCES users(id),
        action text NOT NULL, details text NOT NULL,
        created_at text NOT NULL DEFAULT to_char(clock_timestamp() AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.MS"Z"'))''',
    '''CREATE TABLE IF NOT EXISTS rubric_triage_thresholds (
        job_id text PRIMARY KEY REFERENCES jobs(id),
        threshold integer NOT NULL CHECK(threshold BETWEEN 0 AND 100),
        version integer NOT NULL CHECK(version > 0))''',
    '''CREATE TABLE IF NOT EXISTS rubric_triage_audit (
        id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
        job_id text NOT NULL REFERENCES jobs(id), actor_id bigint NOT NULL REFERENCES users(id),
        threshold integer NOT NULL CHECK(threshold BETWEEN 0 AND 100), version integer NOT NULL CHECK(version > 0),
        created_at timestamptz NOT NULL DEFAULT clock_timestamp())''',
    '''CREATE TABLE hr_notifications (id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
        application_id bigint NOT NULL UNIQUE REFERENCES applications(id), submitted_job_id text NOT NULL,
        created_at text NOT NULL DEFAULT to_char(clock_timestamp() AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.MS"Z"'))''',
    '''CREATE TABLE provisional_job_revisions (job_id text PRIMARY KEY REFERENCES jobs(id), revision bigint NOT NULL DEFAULT 0)''',
    '''CREATE TABLE provisional_application_revisions (application_id bigint PRIMARY KEY REFERENCES applications(id),
        revision bigint NOT NULL DEFAULT 0)''',
    '''CREATE TABLE provisional_snapshots (id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
        application_id bigint NOT NULL REFERENCES applications(id), job_id text NOT NULL REFERENCES jobs(id),
        job_revision bigint NOT NULL, assignment_revision bigint NOT NULL, source_review_status text NOT NULL,
        snapshot_kind text NOT NULL CHECK(snapshot_kind IN ('pending','scored')), created_by bigint NOT NULL REFERENCES users(id))''',
)


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=256)


class RubricTriageThreshold(BaseModel):
    model_config = {'extra': 'forbid'}
    threshold: int = Field(ge=0, le=100, strict=True)
    expected_version: int = Field(ge=0, strict=True)


def _acquire_schema_lock(db, schema):
    deadline = time.monotonic() + 30
    while not db.execute('SELECT pg_try_advisory_lock(hashtext(%s)) AS locked', (schema,)).fetchone()['locked']:
        if time.monotonic() >= deadline:
            raise RuntimeError('Timed out waiting for experimental schema initialization')
        time.sleep(0.05)


def create_postgres_app(*, seed_demo: bool, require_new_schema: bool = False, on_schema_created=None) -> FastAPI:
    dsn = os.environ.get('TAWZEEF_POSTGRES_DSN')
    schema = os.environ.get('TAWZEEF_POSTGRES_SCHEMA', '')
    if not dsn or not _SCHEMA.fullmatch(schema):
        raise RuntimeError('Set a PostgreSQL DSN and an experimental schema name')
    pool = ConnectionPool(
        conninfo=dsn,
        kwargs={'row_factory': dict_row},
        min_size=1,
        max_size=8,
        timeout=5,
        open=False,
    )
    gateway = os.environ.get('TAWZEEF_DEMO_GATEWAY_IP', '')
    if gateway:
        try:
            gateway_address = ipaddress.ip_address(gateway)
        except ValueError as exc:
            raise RuntimeError('Invalid demo gateway address') from exc
        if not gateway_address.is_private or gateway_address.is_loopback:
            raise RuntimeError('Demo gateway must be a private non-loopback address')
        gateway = str(gateway_address)

    @contextmanager
    def connect():
        with pool.connection() as db:
            db.execute(sql.SQL('SET LOCAL search_path TO {}, pg_catalog').format(sql.Identifier(schema)))
            yield db

    @contextmanager
    def provider_delivery_lock(scope: str, resource_id: int):
        """Hold a session lock across one external provider operation.

        The dedicated session is separate from the request pool so the send can
        continue using short, independent transactions without exhausting the
        pool. A process or connection crash releases the lock automatically.
        """
        with psycopg.connect(dsn, autocommit=True, row_factory=dict_row) as lock_db:
            lock_db.execute(sql.SQL('SET search_path TO {}, pg_catalog').format(sql.Identifier(schema)))
            key = lock_db.execute('''SELECT hashtextextended(%s || ':' || %s || ':' || %s, 0) AS key''',
                                  (schema, scope, str(resource_id))).fetchone()['key']
            acquired = lock_db.execute('SELECT pg_try_advisory_lock(%s) AS acquired', (key,)).fetchone()['acquired']
            if not acquired:
                raise HTTPException(status_code=409, detail='Another external provider operation is in progress')
            try:
                yield
            finally:
                lock_db.execute('SELECT pg_advisory_unlock(%s)', (key,))

    @asynccontextmanager
    async def lifespan(app):
        pool.open(wait=True)
        auto_screen_worker = None
        try:
            # Use one session lock across schema and saver setup. Poll without a
            # waiting PostgreSQL transaction: concurrent index creation must not
            # wait on an advisory-lock waiter holding an old snapshot.
            with psycopg.connect(dsn, autocommit=True, row_factory=dict_row) as db:
                _acquire_schema_lock(db, schema)
                try:
                    with db.transaction():
                        exists = db.execute('SELECT 1 FROM pg_namespace WHERE nspname=%s', (schema,)).fetchone()
                        if exists and require_new_schema:
                            raise RuntimeError('Experimental schema already exists')
                        if exists:
                            marker = db.execute('''SELECT 1 FROM information_schema.tables
                                WHERE table_schema=%s AND table_name='metadata' ''', (schema,)).fetchone()
                            if not marker:
                                raise RuntimeError('Experimental schema exists without a valid marker')
                            db.execute(sql.SQL('SET LOCAL search_path TO {}, pg_catalog').format(sql.Identifier(schema)))
                            metadata_columns = {row['column_name'] for row in db.execute('''
                                SELECT column_name FROM information_schema.columns
                                WHERE table_schema=%s AND table_name='metadata' ''', (schema,)).fetchall()}
                            versions = db.execute('SELECT version FROM metadata').fetchall()
                            if len(versions) != 1 or versions[0]['version'] not in (1, _SCHEMA_VERSION):
                                raise RuntimeError('Unsupported experimental PostgreSQL schema version')
                            if 'demo_mode' not in metadata_columns:
                                db.execute('ALTER TABLE metadata ADD COLUMN demo_mode boolean NOT NULL DEFAULT true')
                            if versions[0]['version'] == 1:
                                db.execute('UPDATE metadata SET version=%s', (_SCHEMA_VERSION,))
                            mode = db.execute('SELECT demo_mode FROM metadata').fetchone()['demo_mode']
                            if mode is not seed_demo:
                                raise RuntimeError('PostgreSQL schema demo mode does not match this application mode')
                        else:
                            db.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
                            db.execute(sql.SQL('REVOKE ALL ON SCHEMA {} FROM PUBLIC').format(sql.Identifier(schema)))
                            db.execute(sql.SQL('SET LOCAL search_path TO {}, pg_catalog').format(sql.Identifier(schema)))
                            for statement in _DDL:
                                db.execute(statement)
                            db.execute('INSERT INTO metadata VALUES (%s,%s)', (_SCHEMA_VERSION, seed_demo))
                            if seed_demo:
                                for username, role in (('candidate','candidate'), ('candidate2','candidate'), ('employee','employee'), ('hr','hr')):
                                    db.execute('INSERT INTO users(username,display_name,role,password_hash) VALUES (%s,%s,%s,%s)',
                                               (username, 'Demo ' + username, role, hash_password(username + '-demo-only')))
                                jobs = json.loads(FIXTURE_FILE.read_text(encoding='utf-8'))['jobs']
                                for job in jobs:
                                    db.execute('INSERT INTO jobs VALUES (%s,%s,%s,%s,%s,%s)',
                                               (job['id'], job['title'], job['location'],
                                                *(json.dumps(job[key], ensure_ascii=False) for key in
                                                  ('required_skills','preferred_skills','responsibilities'))))
                        for statement in SCHEDULING_DDL:
                            db.execute(statement)
                        for statement in WORKFLOW_DDL:
                            db.execute(statement)
                        db.execute(SUBMISSION_NOTICE_DDL)
                        for statement in PROVISIONAL_QUEUE_DDL:
                            db.execute(statement)
                        db.execute(RUBRIC_DDL)
                        db.execute(CRITERIA_DDL)
                        db.execute(EVIDENCE_DDL)
                        db.execute(HISTORY_DDL)
                        db.execute(HISTORY_INDEX)
                        db.execute(RUBRIC_AUDIT_DDL)
                        db.execute(RUBRIC_AUDIT_INDEX)
                        hr_actor = db.execute("SELECT id FROM users WHERE role='hr' ORDER BY id LIMIT 1").fetchone()
                        if hr_actor:
                            for job in db.execute('SELECT * FROM jobs ORDER BY id').fetchall():
                                seed_job_criteria(db, job['id'], hr_actor['id'], json.loads(job['required_skills']),
                                                  json.loads(job['preferred_skills']), json.loads(job['responsibilities']))
                        for statement in FEEDBACK_DDL:
                            db.execute(statement)
                        db.execute(KNOWLEDGE_DDL)
                        db.execute(KNOWLEDGE_SETTINGS_DDL)
                        db.execute(KNOWLEDGE_SETTINGS_AUDIT_DDL)
                        if seed_demo:
                            db.execute('''INSERT INTO knowledge_settings(id,include_sample_policies) VALUES (1,0)
                                ON CONFLICT(id) DO NOTHING''')
                        db.execute('ALTER TABLE knowledge_documents ADD COLUMN IF NOT EXISTS job_id text')
                        db.execute('ALTER TABLE knowledge_documents ADD COLUMN IF NOT EXISTS section text')
                        db.execute('ALTER TABLE knowledge_documents ADD COLUMN IF NOT EXISTS source_sha256 text')
                        db.execute('ALTER TABLE knowledge_documents ADD COLUMN IF NOT EXISTS filename text')
                        db.execute('ALTER TABLE knowledge_documents ADD COLUMN IF NOT EXISTS ocr_pages text')
                        collection_check = db.execute('''SELECT pg_get_constraintdef(oid) AS definition
                            FROM pg_constraint WHERE conrelid='knowledge_documents'::regclass
                            AND conname='knowledge_documents_collection_check' ''').fetchone()
                        if not collection_check:
                            raise RuntimeError('Missing knowledge collection constraint')
                        if 'legacy_unclassified' not in collection_check['definition']:
                            db.execute('ALTER TABLE knowledge_documents DROP CONSTRAINT knowledge_documents_collection_check')
                            db.execute('''ALTER TABLE knowledge_documents ADD CONSTRAINT knowledge_documents_collection_check
                                CHECK (collection IN ('legacy_unclassified','handbook','job_description','past_hire_patterns'))''')
                        db.execute(KNOWLEDGE_AUDIT_DDL)
                        for statement in CONVERSATION_DDL:
                            db.execute(statement)
                        db.execute(JOB_AUDIT_DDL)
                        db.execute(GRAPH_DRAFT_DDL)
                        # Existing demo schemas used the automatically named check.
                        # Widen it once under the schema startup lock; retain all
                        # previous values and reject unknown workflow intents.
                        intent_check = db.execute('''SELECT pg_get_constraintdef(oid) AS definition
                            FROM pg_constraint WHERE conrelid='graph_review_drafts'::regclass
                            AND conname='graph_review_drafts_intent_check' ''').fetchone()
                        if not intent_check:
                            raise RuntimeError('Missing review intent constraint')
                        if 'present_offer' not in intent_check['definition']:
                            db.execute('ALTER TABLE graph_review_drafts DROP CONSTRAINT graph_review_drafts_intent_check')
                            db.execute("ALTER TABLE graph_review_drafts ADD CONSTRAINT graph_review_drafts_intent_check CHECK (intent IN ('review','advance','reserve_slot','present_offer'))")
                        db.execute('CREATE INDEX IF NOT EXISTS audit_events_application_cursor ON audit_events(application_id,id DESC)')
                        db.execute('ALTER TABLE graph_review_drafts ADD COLUMN IF NOT EXISTS slot_proposal jsonb')
                        db.execute('ALTER TABLE graph_review_drafts ADD COLUMN IF NOT EXISTS offer_details text')
                        db.execute('ALTER TABLE graph_review_drafts ADD COLUMN IF NOT EXISTS checkpoint_version integer NOT NULL DEFAULT 0')
                        db.execute('ALTER TABLE graph_review_drafts ADD COLUMN IF NOT EXISTS adaptive_plan jsonb')
                        db.execute('ALTER TABLE graph_review_drafts ADD COLUMN IF NOT EXISTS adaptive_plan_source text')
                        # Additive and idempotent for schemas created by earlier demo versions.
                        db.execute('''CREATE TABLE IF NOT EXISTS screening_history (
                            audit_event_id bigint PRIMARY KEY REFERENCES audit_events(id), score_json text NOT NULL)''')
                        for statement in RESUME_MASK_DDL:
                            db.execute(statement)
                        for statement in RESUME_FIELD_REVIEW_DDL:
                            db.execute(statement)
                        for statement in ADMIN_USER_DDL:
                            db.execute(statement)
                    if not exists and on_schema_created is not None:
                        on_schema_created(db.execute('SELECT oid FROM pg_namespace WHERE nspname=%s', (schema,)).fetchone()['oid'])
                    db.execute(sql.SQL('SET search_path TO {}, pg_catalog').format(sql.Identifier(schema)))
                    PostgresSaver(db).setup()
                finally:
                    db.execute('SELECT pg_advisory_unlock(hashtext(%s))', (schema,))

            if os.environ.get('TAWZEEF_POSTGRES_AUTO_PROVISIONAL') == '1':
                from app.postgres_auto_provisional import PostgresAutoScreenWorker
                auto_screen_worker = PostgresAutoScreenWorker(connect)
                auto_screen_worker.start()
            app.state.auto_screen_worker = auto_screen_worker
            yield
        finally:
            try:
                if auto_screen_worker is not None:
                    auto_screen_worker.stop()
                pool.close()
            finally:
                if telemetry:
                    telemetry.shutdown()

    app = FastAPI(title='TawzeefAI experimental PostgreSQL recruitment API', lifespan=lifespan)
    app.state.provider_delivery_lock = provider_delivery_lock
    telemetry = configure_observability(app)
    if os.environ.get('TAWZEEF_ENABLE_GOOGLE') == '1':
        from app.postgres_google_calendar import configure as configure_google_calendar
        configure_google_calendar(app)
        if os.environ.get('TAWZEEF_POSTGRES_ENABLE_GMAIL') == '1':
            app.state.google_email_preflight = app.state.google_preflight
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=['localhost', '127.0.0.1', '[::1]', 'testserver'])

    # This interface calls only this application's PostgreSQL API. The main
    # application assets are intentionally not mounted in this mode.
    frontend = Path(__file__).resolve().parents[2] / 'frontend' / 'postgres-demo'

    @app.get('/', include_in_schema=False)
    def demo_page():
        return FileResponse(frontend / 'index.html', headers={'Cache-Control': 'no-store'})

    @app.get('/postgres-demo.js', include_in_schema=False)
    def demo_script():
        return FileResponse(frontend / 'app.js', headers={'Cache-Control': 'no-store'})

    @app.get('/postgres-demo-i18n.js', include_in_schema=False)
    def demo_i18n_script():
        return FileResponse(frontend.parent / 'i18n.js', headers={'Cache-Control': 'no-store'})

    @app.get('/postgres-demo-evidence-bundle.js', include_in_schema=False)
    def demo_evidence_bundle_script():
        return FileResponse(frontend / 'evidence-bundle.js', headers={'Cache-Control': 'no-store'})

    @app.get('/postgres-demo-ocr-options.js', include_in_schema=False)
    def demo_ocr_options_script():
        return FileResponse(frontend / 'ocr-form-options.js', headers={'Cache-Control': 'no-store'})

    @app.get('/postgres-demo.css', include_in_schema=False)
    def demo_style():
        return FileResponse(frontend / 'style.css', headers={'Cache-Control': 'no-store'})

    @app.get('/postgres-demo-favicon.svg', include_in_schema=False)
    def demo_favicon():
        return FileResponse(frontend.parent / 'favicon.svg', media_type='image/svg+xml',
                            headers={'Cache-Control': 'public, max-age=86400'})

    @app.middleware('http')
    async def check_origin(request: Request, call_next):
        peer = request.client.host if request.client else ''
        try:
            loopback = ipaddress.ip_address(peer).is_loopback
        except ValueError:
            loopback = peer == 'testclient'
        if not loopback and (not gateway or peer != gateway):
            return JSONResponse({'detail': 'Local access only'}, status_code=403)
        if request.method not in {'GET','HEAD','OPTIONS'}:
            origin = request.headers.get('origin')
            if origin:
                parsed = urlsplit(origin)
                if (parsed.scheme, parsed.netloc) != (request.url.scheme, request.headers.get('host')):
                    return JSONResponse({'detail':'Cross-origin request denied'}, status_code=403)
            if request.headers.get('sec-fetch-site', '').lower() == 'cross-site':
                return JSONResponse({'detail':'Cross-origin request denied'}, status_code=403)
        return await call_next(request)

    def authenticate(request: Request) -> User:
        token = request.cookies.get(COOKIE_NAME, '')
        with connect() as db:
            row = session_user(db, dialect='postgres', token_hash=token_digest(token), now=int(time.time())) if token else None
        if not row:
            raise HTTPException(status_code=401, detail='Authentication required')
        return User(**dict(row))

    def authorize_locked(db, request, user, role=None):
        token = request.cookies.get(COOKIE_NAME, '')
        actor = db.execute('''SELECT u.id,u.username,u.role FROM sessions s JOIN users u ON u.id=s.user_id
            WHERE s.token_hash=%s AND s.expires_at>%s AND u.active=1 FOR SHARE OF s,u''',
            (token_digest(token), int(time.time()))).fetchone() if token else None
        if not actor or actor['id'] != user.id or actor['username'] != user.username:
            raise HTTPException(status_code=401, detail='Authentication required')
        if actor['role'] != user.role:
            raise HTTPException(status_code=403, detail='Access denied')
        if role == 'content_manager':
            if actor['role'] == 'hr':
                return
            admin = db.execute('SELECT user_id FROM user_admins WHERE user_id=%s FOR SHARE',
                               (user.id,)).fetchone()
            if not admin:
                raise HTTPException(status_code=403, detail='Content management access required')
        elif role and actor['role'] != role:
            raise HTTPException(status_code=403, detail='Access denied')

    @app.get('/api/dashboard/screenings/daily')
    def dashboard_daily_screenings(request: Request, user: Annotated[User, Depends(authenticate)],
                                   days: int = Query(default=30, ge=1, le=90),
                                   end_date: date | None = None):
        """Count retained applications and screening events by UTC calendar day."""
        if days < 1 or days > 90:
            raise HTTPException(status_code=422, detail='days must be between 1 and 90')
        end = end_date or datetime.now(UTC).date()
        try:
            start = end - timedelta(days=days - 1)
        except OverflowError:
            raise HTTPException(status_code=422, detail='Date range is outside the supported calendar.') from None
        with connect() as db:
            db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            authorize_locked(db, request, user, 'hr')
            rows = db.execute("""SELECT substring(e.created_at,1,10) AS day,
                       COUNT(*) AS events, COUNT(DISTINCT e.application_id) AS applications
                FROM audit_events e JOIN applications a ON a.id=e.application_id
                WHERE e.action='screened' AND substring(e.created_at,1,10) BETWEEN %s AND %s
                GROUP BY substring(e.created_at,1,10) ORDER BY day""",
                              (start.isoformat(), end.isoformat())).fetchall()
            authorize_locked(db, request, user, 'hr')
        counts = {row['day']: (row['events'], row['applications']) for row in rows}
        result = []
        for offset in range(days):
            day = (start + timedelta(days=offset)).isoformat()
            events, applications = counts.get(day, (0, 0))
            result.append({'date': day, 'screening_events': events, 'applications_screened': applications})
        return {'timezone': 'UTC', 'start_date': start.isoformat(), 'end_date': end.isoformat(),
                'definition': ('Recorded screened audit events for retained applications, by UTC day. '
                               'Repeated screenings count as separate events, but each application counts once per day. '
                               'This is screening activity, not a measure of HR decisions or applicant quality.'),
                'days': result}

    @app.get('/api/dashboard')
    def dashboard_summary(request: Request, user: Annotated[User, Depends(authenticate)]):
        """Summarize retained application status, milestones, and time to hire."""
        actions = ('screened', 'interview_scheduled', 'interview_completed', 'interview_cancelled',
                   'offer_presented', 'offer_accepted', 'offer_declined', 'offer_withdrawn')
        with connect() as db:
            db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            authorize_locked(db, request, user, 'hr')
            apps = db.execute('SELECT id,status,created_at FROM applications').fetchall()
            screenings = db.execute("SELECT COUNT(*) AS n FROM audit_events WHERE action='screened'").fetchone()['n']
            decisions = db.execute("SELECT application_id,details,created_at FROM audit_events "
                                   "WHERE action='decision' ORDER BY id DESC").fetchall()
            milestone_events = db.execute(
                "SELECT application_id,action,details FROM audit_events WHERE action = ANY(%s)",
                (list(actions),)).fetchall()
            authorize_locked(db, request, user, 'hr')

        retained = {row['id'] for row in apps}
        milestones = {name: set() for name in (*actions, 'advanced', 'hired', 'rejected')}
        hire_times = {}
        for event in decisions:
            app_id = event['application_id']
            if app_id not in retained:
                continue
            try:
                detail = json.loads(event['details'])
                decision = detail.get('decision') if isinstance(detail, dict) else None
            except (TypeError, ValueError):
                continue
            label = {'advance': 'advanced', 'hire': 'hired', 'reject': 'rejected'}.get(decision)
            if label:
                milestones[label].add(app_id)
            if decision == 'hire':
                hire_times.setdefault(app_id, event['created_at'])
        for event in milestone_events:
            if event['application_id'] in retained:
                milestones[event['action']].add(event['application_id'])
        by_status = {}
        elapsed = []
        for app in apps:
            by_status[app['status']] = by_status.get(app['status'], 0) + 1
            if app['status'] == 'hired' and app['id'] in hire_times:
                try:
                    days_elapsed = (datetime.fromisoformat(hire_times[app['id']]) -
                                    datetime.fromisoformat(app['created_at'])).total_seconds() / 86400
                    if days_elapsed >= 0:
                        elapsed.append(days_elapsed)
                except (ValueError, TypeError, OverflowError):
                    continue
        return {
            'applications_total': len(apps),
            'screening_events': screenings,
            'pipeline': [{'status': status, 'count': count} for status, count in sorted(by_status.items())],
            'recorded_milestones': [
                {'stage': 'received', 'count': len(apps)},
                *[{'stage': name, 'count': len(milestones[name])} for name in
                  ('screened', 'advanced', 'interview_scheduled', 'interview_completed', 'offer_presented', 'hired')],
            ],
            'recorded_outcomes': [{'outcome': name, 'count': len(milestones[name])} for name in
                                  ('interview_cancelled', 'offer_accepted', 'offer_declined', 'offer_withdrawn', 'rejected')],
            'time_to_hire': {
                'average_days': round(sum(elapsed) / len(elapsed), 2) if elapsed else None,
                'count': len(elapsed),
                'definition': 'Days from application submission to latest recorded hire decision for currently hired applications; invalid or negative durations excluded.',
            },
            'calendar': 'local-only',
        }

    @app.get('/api/dashboard/jobs')
    def dashboard_jobs(request: Request, user: Annotated[User, Depends(authenticate)]):
        """Current pipeline and recorded screening activity for each job."""
        with connect() as db:
            # All metrics come from one database snapshot. The session and
            # account are locked until the response is ready to commit.
            db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            authorize_locked(db, request, user, 'hr')
            jobs = db.execute('SELECT id,title FROM jobs ORDER BY title,id').fetchall()
            apps = db.execute('SELECT id,job_id,status,created_at FROM applications').fetchall()
            events = db.execute("""SELECT e.application_id,e.action,e.details,e.created_at FROM audit_events e
                JOIN applications a ON a.id=e.application_id
                WHERE e.action IN ('screened','decision','interview_completed','offer_presented') ORDER BY e.id DESC""").fetchall()
            screening_counts = {}
            hire_times = {}
            reached = {key: set() for key in ('screened', 'advanced', 'interview_completed', 'offer_presented', 'hired', 'rejected')}
            for event in events:
                if event['action'] == 'screened':
                    screening_counts[event['application_id']] = screening_counts.get(event['application_id'], 0) + 1
                    reached['screened'].add(event['application_id'])
                elif event['action'] in ('interview_completed', 'offer_presented'):
                    reached[event['action']].add(event['application_id'])
                elif event['action'] == 'decision':
                    try:
                        detail = json.loads(event['details'])
                        decision = detail.get('decision') if isinstance(detail, dict) else None
                        if decision in ('advance', 'hire', 'reject'):
                            reached[{'advance': 'advanced', 'hire': 'hired', 'reject': 'rejected'}[decision]].add(event['application_id'])
                            if decision == 'hire':
                                hire_times.setdefault(event['application_id'], event['created_at'])
                    except (TypeError, ValueError):
                        continue
            groups = {j['id']: {'job_id': j['id'], 'title': j['title'], 'applications_total': 0,
                'screening_events': 0, 'statuses': {}, 'durations': [],
                'milestones': {key: 0 for key in reached}} for j in jobs}
            for item in apps:
                group = groups[item['job_id']]
                group['applications_total'] += 1
                group['statuses'][item['status']] = group['statuses'].get(item['status'], 0) + 1
                group['screening_events'] += screening_counts.get(item['id'], 0)
                for milestone, application_ids in reached.items():
                    group['milestones'][milestone] += item['id'] in application_ids
                if item['status'] == 'hired' and item['id'] in hire_times:
                    try:
                        elapsed = (datetime.fromisoformat(hire_times[item['id']]) -
                                   datetime.fromisoformat(item['created_at'])).total_seconds() / 86400
                        if elapsed >= 0:
                            group['durations'].append(elapsed)
                    except (ValueError, TypeError, OverflowError):
                        pass
            output = []
            for group in groups.values():
                durations = group.pop('durations')
                statuses = group.pop('statuses')
                group['pipeline'] = [{'status': k, 'count': v} for k, v in sorted(statuses.items())]
                group['time_to_hire'] = {'average_days': round(sum(durations) / len(durations), 2) if durations else None,
                                         'count': len(durations)}
                output.append(group)
            authorize_locked(db, request, user, 'hr')
            return {'jobs': output, 'definition': 'Current status counts and recorded screening events for retained applications. '
                    'Time to hire is days from submission to the latest recorded hire decision for currently hired '
                    'applications; missing, invalid or negative durations are excluded. Milestones count distinct retained '
                    'applications with each recorded event; they can overlap and are not a conversion funnel. '
                    'A rubric review does not count as a keyword screening. Not a manual baseline.'}

    @app.get('/api/health')
    def health():
        return {'status':'ok', 'mode':'postgres-experimental-recruitment'}

    @app.get('/api/ready')
    def ready():
        """Check database connectivity and the expected demo schema marker."""
        try:
            with psycopg.connect(dsn, row_factory=dict_row, connect_timeout=3) as db:
                db.execute("SET LOCAL statement_timeout = '2s'")
                db.execute(sql.SQL('SET LOCAL search_path TO {}, pg_catalog').format(sql.Identifier(schema)))
                versions = db.execute('SELECT version,demo_mode FROM metadata LIMIT 2').fetchall()
                if (len(versions) != 1 or versions[0]['version'] != _SCHEMA_VERSION
                        or versions[0]['demo_mode'] is not seed_demo):
                    raise ValueError('Invalid schema marker')
        except (psycopg.Error, ValueError):
            return JSONResponse({'status': 'unavailable'}, status_code=503, headers={'Cache-Control': 'no-store'})
        return JSONResponse({'status': 'ready'}, headers={'Cache-Control': 'no-store'})

    @app.post('/api/auth/login')
    def login(payload: Login, request: Request, response: Response):
        with connect() as db:
            account = db.execute('SELECT * FROM users WHERE username=%s', (payload.username,)).fetchone()
        if not account or not verify_password(payload.password, account['password_hash']):
            raise HTTPException(status_code=401, detail='Invalid credentials')
        token = secrets.token_urlsafe(32)
        with connect() as db:
            try:
                now = int(time.time())
                issue_session(db, dialect='postgres', user_id=account['id'], expected_password_hash=account['password_hash'],
                              token_hash=token_digest(token), now=now, expires_at=now + SESSION_SECONDS)
            except InvalidAccount:
                raise HTTPException(status_code=401, detail='Invalid credentials') from None
            old = request.cookies.get(COOKIE_NAME)
            if old:
                db.execute('DELETE FROM sessions WHERE token_hash=%s', (token_digest(old),))
        response.set_cookie(COOKIE_NAME, token, max_age=SESSION_SECONDS, httponly=True, samesite='strict', path='/')
        return {key:account[key] for key in ('id','username','display_name','role')}

    @app.post('/api/auth/logout', status_code=204)
    def logout(request: Request):
        token = request.cookies.get(COOKIE_NAME)
        if token:
            with connect() as db:
                db.execute('DELETE FROM sessions WHERE token_hash=%s', (token_digest(token),))
        response = Response(status_code=204)
        response.delete_cookie(COOKIE_NAME, path='/', httponly=True, samesite='strict')
        return response

    @app.get('/api/auth/me')
    def me(user: Annotated[User, Depends(authenticate)]):
        return {'id':user.id, 'username':user.username, 'display_name':user.display_name, 'role':user.role}

    @app.get('/api/jobs')
    def jobs(request: Request, user: Annotated[User, Depends(authenticate)]):
        with connect() as db:
            authorize_locked(db, request, user)
            result = [job_data(row) for row in db.execute('SELECT * FROM jobs ORDER BY title')]
            authorize_locked(db, request, user)
            return result

    @app.post('/api/applications', status_code=201)
    async def apply(request: Request, user: Annotated[User, Depends(authenticate)], job_id: str, filename: str,
                    ocr: bool = False, ocr_language: Literal['eng', 'eng+ara'] = 'eng'):
        if user.role != 'candidate':
            raise HTTPException(status_code=403, detail='Access denied')
        if ocr:
            try:
                require_ocr_enabled()
            except DocumentTextError as exc:
                raise HTTPException(status_code=422, detail={'code': exc.code, 'message': str(exc)}) from exc
        if len(filename) > 255 or not filename or '\x00' in filename:
            raise HTTPException(status_code=400, detail='Invalid filename')
        filename = PurePath(filename.replace('\\','/')).name
        with connect() as db:
            authorize_locked(db, request, user, 'candidate')
            if not db.execute('SELECT 1 FROM jobs WHERE id=%s', (job_id,)).fetchone():
                raise HTTPException(status_code=404, detail='Job not found')
        chunks = bytearray()
        async for chunk in request.stream():
            if len(chunks) + len(chunk) > MAX_FILE_BYTES:
                raise HTTPException(status_code=413, detail='File exceeds 5 MiB limit')
            chunks.extend(chunk)
        try:
            extraction = None
            if ocr:
                pages, ocr_pages = await run_in_threadpool(
                    extract_pdf_pages_with_ocr, filename, bytes(chunks), ocr_language
                )
                content = '\n'.join(page['text'] for page in pages if page['text'])
                extraction = json.dumps({'ocr_pages': ocr_pages, 'notice': OCR_NOTICE}, ensure_ascii=False)
            else:
                content = await run_in_threadpool(extract_document_text, filename, bytes(chunks))
        except DocumentTextError as exc:
            raise HTTPException(status_code=422, detail={'code':exc.code, 'message':str(exc)}) from exc
        with connect() as db:
            authorize_locked(db, request, user, 'candidate')
            application_id = submit_application(db, dialect='postgres', candidate_id=user.id, job_id=job_id,
                                                filename=filename, resume_text=content, extraction_json=extraction)
            if application_id is None:
                raise HTTPException(status_code=404, detail='Job not found')
            row = db.execute('SELECT * FROM applications WHERE id=%s', (application_id,)).fetchone()
            authorize_locked(db, request, user, 'candidate')
            return application_view(row, user)

    @app.get('/api/applications')
    def applications(request: Request, user: Annotated[User, Depends(authenticate)]):
        with connect() as db:
            authorize_locked(db, request, user)
            if user.role == 'hr':
                rows = db.execute('SELECT * FROM applications ORDER BY id DESC').fetchall()
            elif user.role == 'candidate':
                rows = db.execute('SELECT * FROM applications WHERE candidate_id=%s ORDER BY id DESC', (user.id,)).fetchall()
            else:
                raise HTTPException(status_code=403, detail='Access denied')
            result = [application_view(row, user) for row in rows]
            authorize_locked(db, request, user)
            return result

    @app.get('/api/applications/{application_id}')
    def application_detail(application_id: int, request: Request, user: Annotated[User, Depends(authenticate)]):
        with connect() as db:
            authorize_locked(db, request, user)
            if user.role not in ('hr', 'candidate'):
                raise HTTPException(status_code=403, detail='Access denied')
            row = db.execute('SELECT * FROM applications WHERE id=%s FOR SHARE', (application_id,)).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail='Application not found')
            require_owner_or_hr(user, row['candidate_id'])
            result = application_view(row, user)
            authorize_locked(db, request, user)
            return result

    @app.get('/api/applications/{application_id}/candidate-screening')
    def candidate_screening(application_id: int, request: Request, user: Annotated[User, Depends(authenticate)]):
        """Compute a fresh, read-only keyword preview for the application owner."""
        with connect() as db:
            authorize_locked(db, request, user, 'candidate')
            row = db.execute('''SELECT a.job_id,a.resume_text,octet_length(a.resume_text) AS source_bytes,
                    j.required_skills,j.preferred_skills
                FROM applications a JOIN jobs j ON j.id=a.job_id
                WHERE a.id=%s AND a.candidate_id=%s FOR SHARE OF a,j''',
                (application_id, user.id)).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail='Application not found')
            if row['source_bytes'] > MAX_PREVIEW_BYTES or len(row['resume_text']) > MAX_PREVIEW_CHARS:
                raise HTTPException(status_code=422, detail='Resume exceeds the preview work limit of 4,000 characters.')
            skill_json = (row['required_skills'], row['preferred_skills'])
            if any(not isinstance(value, str) or len(value) > MAX_PREVIEW_SKILL_JSON_CHARS for value in skill_json):
                raise HTTPException(status_code=422, detail='Job requirements exceed the preview work limit.')
            try:
                skills = [json.loads(value) for value in skill_json]
            except (TypeError, ValueError):
                raise HTTPException(status_code=422, detail='Job requirements cannot be previewed.') from None
            if (any(not isinstance(value, list) for value in skills)
                    or sum(len(value) for value in skills) > MAX_PREVIEW_SKILLS
                    or any(not isinstance(skill, str) or len(skill) > MAX_PREVIEW_SKILL_CHARS
                           for value in skills for skill in value)):
                raise HTTPException(status_code=422, detail='Job requirements exceed the preview work limit.')
            job = {'required_skills': skills[0], 'preferred_skills': skills[1]}
            source = postgres_masked_source(db, application_id)
            source_context = source['context_sha256']
            job_id = row['job_id']

        if not _PREVIEW_WORKERS.acquire(blocking=False):
            raise HTTPException(status_code=503, detail='Preview is busy; retry shortly.')
        try:
            preview = preview_score_resume(job, source['text'])
        finally:
            _PREVIEW_WORKERS.release()

        with connect() as db:
            authorize_locked(db, request, user, 'candidate')
            current = db.execute('''SELECT a.job_id,j.required_skills,j.preferred_skills
                FROM applications a JOIN jobs j ON j.id=a.job_id
                WHERE a.id=%s AND a.candidate_id=%s FOR SHARE OF a,j''',
                (application_id, user.id)).fetchone()
            if (current is None or current['job_id'] != job_id
                    or (current['required_skills'], current['preferred_skills']) != skill_json
                    or postgres_masked_source(db, application_id)['context_sha256'] != source_context):
                raise HTTPException(status_code=409, detail='Preview inputs changed; retry with current information.')
            authorize_locked(db, request, user, 'candidate')
            return {'application_id': application_id, 'mode': 'current_preview',
                    'score': preview['score'], 'required': preview['required'],
                    'preferred': preview['preferred'], 'evidence_status': preview['evidence_status'],
                    'notice': 'Current keyword-mention preview, not the saved HR screening, '
                              'a verification of experience, or a hiring decision. '
                              'Negation and personal-data redaction are imperfect. '
                              'Preview limits: 4,000 resume characters and 20 job skills of up to 80 characters each.'}

    @app.get('/api/workflows/{application_id}/progress')
    def candidate_progress(application_id: int, request: Request, user: Annotated[User, Depends(authenticate)]):
        """Expose the owner's actual stage without disclosing HR assessment."""
        with connect() as db:
            authorize_locked(db, request, user, 'candidate')
            result = candidate_stage(db, application_id, user.id)
            authorize_locked(db, request, user, 'candidate')
            return result

    @app.get('/api/workflows/{application_id}')
    def workflow_status(application_id: int, request: Request, user: Annotated[User, Depends(authenticate)]):
        """Return the deterministic HR workflow view without candidate-private fields."""
        with connect() as db:
            db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            authorize_locked(db, request, user, 'hr')
            result = _postgres_workflow_status(db, application_id)
            authorize_locked(db, request, user, 'hr')
            return result

    @app.post('/api/workflows/{application_id}/run')
    def run_workflow(application_id: int, request: Request, user: Annotated[User, Depends(authenticate)]):
        """Run the next safe step and persist its checkpoint atomically."""
        screening_acquired = False
        with connect() as db:
            authorize_locked(db, request, user, 'hr')
            locked = db.execute('SELECT id FROM applications WHERE id=%s FOR UPDATE',
                                (application_id,)).fetchone()
            if locked is None:
                raise HTTPException(status_code=404, detail='Application not found')
            state = _postgres_workflow_status(db, application_id)
            if state['next_step'] == 'complete':
                raise HTTPException(status_code=409, detail='Application is already closed')
            step = state['next_step']
            try:
                if step == 'screen':
                    screening_acquired = _SCREEN_WORKERS.acquire(blocking=False)
                    if not screening_acquired:
                        raise HTTPException(status_code=503, detail='Screening is busy; retry later')
                    _record_postgres_screening(db, application_id, user.id)
                db.execute('''INSERT INTO recruitment_workflows(application_id,last_step)
                    VALUES (%s,%s) ON CONFLICT(application_id) DO UPDATE SET
                    last_step=EXCLUDED.last_step,updated_at=clock_timestamp()''',
                    (application_id, step))
                authorize_locked(db, request, user, 'hr')
                return _postgres_workflow_status(db, application_id)
            finally:
                if screening_acquired:
                    _SCREEN_WORKERS.release()

    @app.post('/api/applications/{application_id}/screen')
    def screen(application_id: int, request: Request, user: Annotated[User, Depends(authenticate)]):
        """Record a bounded keyword screen in the PostgreSQL demo transaction."""
        if not _SCREEN_WORKERS.acquire(blocking=False):
            raise HTTPException(status_code=503, detail='Screening is busy; retry later')
        try:
            with connect() as db:
                authorize_locked(db, request, user, 'hr')
                score = _record_postgres_screening(db, application_id, user.id)
                authorize_locked(db, request, user, 'hr')
                return score
        finally:
            _SCREEN_WORKERS.release()

    @app.get('/api/jobs/{job_id}/rubric/triage-threshold')
    def get_rubric_triage_threshold(job_id: str, request: Request,
                                    user: Annotated[User, Depends(authenticate)]):
        with connect() as db:
            db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            authorize_locked(db, request, user, 'hr')
            if not db.execute('SELECT id FROM jobs WHERE id=%s FOR SHARE', (job_id,)).fetchone():
                raise HTTPException(status_code=404, detail='Job not found')
            row = db.execute('SELECT threshold,version FROM rubric_triage_thresholds WHERE job_id=%s FOR SHARE',
                             (job_id,)).fetchone()
            authorize_locked(db, request, user, 'hr')
            return dict(row) if row else {'threshold': None, 'version': 0}

    @app.put('/api/jobs/{job_id}/rubric/triage-threshold')
    def put_rubric_triage_threshold(job_id: str, payload: RubricTriageThreshold, request: Request,
                                    user: Annotated[User, Depends(authenticate)]):
        with connect() as db:
            authorize_locked(db, request, user, 'hr')
            if not db.execute('SELECT id FROM jobs WHERE id=%s FOR UPDATE', (job_id,)).fetchone():
                raise HTTPException(status_code=404, detail='Job not found')
            row = db.execute('SELECT threshold,version FROM rubric_triage_thresholds WHERE job_id=%s FOR UPDATE',
                             (job_id,)).fetchone()
            current_version = row['version'] if row else 0
            if current_version != payload.expected_version:
                raise HTTPException(status_code=409, detail='Threshold changed; reload before saving')
            version = current_version + 1
            db.execute('''INSERT INTO rubric_triage_thresholds(job_id,threshold,version) VALUES (%s,%s,%s)
                ON CONFLICT(job_id) DO UPDATE SET threshold=EXCLUDED.threshold,version=EXCLUDED.version''',
                (job_id, payload.threshold, version))
            triage_event = db.execute('''INSERT INTO rubric_triage_audit(job_id,actor_id,threshold,version)
                VALUES (%s,%s,%s,%s) RETURNING id''',
                (job_id, user.id, payload.threshold, version)).fetchone()
            record_rubric_event(db, user.id, 'triage_threshold_updated', job_id=job_id,
                                reference_id=triage_event['id'])
            authorize_locked(db, request, user, 'hr')
            return {'threshold': payload.threshold, 'version': version}

    @app.get('/api/jobs/{job_id}/rubric/triage')
    def get_rubric_triage(job_id: str, request: Request,
                          user: Annotated[User, Depends(authenticate)]):
        with connect() as db:
            db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            authorize_locked(db, request, user, 'hr')
            if not db.execute('SELECT id FROM jobs WHERE id=%s FOR SHARE', (job_id,)).fetchone():
                raise HTTPException(status_code=404, detail='Job not found')
            setting_row = db.execute('SELECT threshold,version FROM rubric_triage_thresholds WHERE job_id=%s',
                                     (job_id,)).fetchone()
            setting = dict(setting_row) if setting_row else {'threshold': None, 'version': 0}
            rows = db.execute('''SELECT a.id AS application_id,a.status AS application_status,
                    r.reviewer_id,r.source_digest,r.review_json,
                    h.audit_event_id,h.review_json AS history_review_json,h.source_digest AS history_source_digest,
                    h.reviewer_id AS history_reviewer_id,e.action,e.actor_id,e.application_id AS audit_application,
                    e.details
                FROM applications a
                LEFT JOIN hr_rubric_assessments r ON r.application_id=a.id
                LEFT JOIN hr_rubric_history h ON h.audit_event_id=(
                    SELECT max(x.audit_event_id) FROM hr_rubric_history x WHERE x.application_id=a.id)
                LEFT JOIN audit_events e ON e.id=h.audit_event_id
                WHERE a.job_id=%s ORDER BY a.id''', (job_id,)).fetchall()
            items = []
            for row in rows:
                assessment_status = 'not_assessed'
                bounds = None
                if row['review_json'] is not None:
                    assessment_status = 'outdated'
                    try:
                        details = json.loads(row['details']) if row['details'] else None
                        review_json = row['review_json']
                        digest = row['source_digest']
                        intact = (row['audit_event_id'] is not None
                            and row['history_review_json'] == review_json
                            and row['history_source_digest'] == digest
                            and row['history_reviewer_id'] == row['reviewer_id']
                            and row['action'] == 'rubric_reviewed'
                            and row['actor_id'] == row['reviewer_id']
                            and row['audit_application'] == row['application_id']
                            and isinstance(details, dict)
                            and details.get('source_digest') == digest
                            and details.get('review_digest') == hashlib.sha256(review_json.encode()).hexdigest())
                        saved = json.loads(review_json)
                        validated = validate_saved_review(db, row['application_id'], saved, digest) if intact else None
                        if validated is not None:
                            assessment_status = 'current'
                            bounds = {'minimum': validated['lower'], 'maximum': validated['upper'],
                                      'coverage_percent': validated['result']['coverage_percent']
                                      if validated['version'] == 2 else
                                      sum(RUBRIC_WEIGHTS[item.category] for item in validated['items']
                                          if item.score is not None)}
                    except (TypeError, ValueError, KeyError, AttributeError):
                        pass
                if row['application_status'] in ('hired', 'rejected', 'withdrawn'):
                    recommendation = 'finalized'
                elif assessment_status != 'current' or bounds is None:
                    recommendation = 'unknown'
                elif setting['threshold'] is None:
                    recommendation = 'threshold_not_configured'
                elif bounds['minimum'] >= setting['threshold']:
                    recommendation = 'priority_review'
                elif bounds['maximum'] < setting['threshold']:
                    recommendation = 'needs_review'
                else:
                    recommendation = 'inconclusive'
                items.append({'application_id': row['application_id'],
                    'application_status': row['application_status'],
                    'assessment_status': assessment_status, 'bounds': bounds,
                    'recommendation': recommendation})
            authorize_locked(db, request, user, 'hr')
            return {'job_id': job_id, **setting, 'items': items,
                'notice': 'Review priority only, based on current human judgments; not a hiring decision or verified ability. '
                    'All applications require human review; no applicant is rejected automatically.'}

    install_duplicate_routes(app, connect, authenticate, authorize_locked)
    install_agent_routes(app, connect, authenticate, authorize_locked, _postgres_workflow_status)
    install_evaluation_routes(app, connect, authenticate, authorize_locked)
    install_rubric_routes(app, connect, authenticate, authorize_locked)
    install_resume_mask_routes(app, connect, authenticate, authorize_locked)
    install_resume_structure_routes(app, connect, authenticate, authorize_locked)
    install_resume_field_review_routes(app, connect, authenticate, authorize_locked)
    install_audit_routes(app, connect, authenticate, authorize_locked)
    install_rubric_audit_routes(app, connect, authenticate, authorize_locked)
    install_job_routes(app, connect, authenticate, authorize_locked)
    install_feedback_routes(app, connect, authenticate, authorize_locked)
    install_graph_review_routes(app, connect, authenticate, authorize_locked)
    install_knowledge_routes(app, connect, authenticate, authorize_locked)
    install_conversation_routes(app, connect, authenticate, authorize_locked)
    install_submission_notice_routes(app, connect, authenticate, authorize_locked)
    install_provisional_queue_routes(app, connect, authenticate, authorize_locked)
    install_routes(app, connect, authenticate, authorize_locked)
    install_admin_user_routes(app, connect, authenticate)
    return app
