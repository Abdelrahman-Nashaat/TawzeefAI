"""Real PostgreSQL tests for the deliberately partial offline copy."""

import os
import sqlite3
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

psycopg = pytest.importorskip('psycopg')
from psycopg import sql

from app import postgres_core_rehearsal as migration
from app.db import connect
from app.main import create_app
from app.postgres_core_rehearsal import TABLE_COLUMNS, rehearse


@pytest.fixture
def pg():
    dsn = os.environ.get('TAWZEEF_TEST_POSTGRES_DSN')
    if not dsn:
        pytest.skip('Set TAWZEEF_TEST_POSTGRES_DSN to a disposable PostgreSQL database')
    schema = 'tawzeef_rehearsal_test_' + uuid.uuid4().hex[:20]
    with psycopg.connect(dsn, autocommit=True) as connection:
        try:
            yield connection, schema
        finally:
            # Only the randomized, explicitly created test namespace is removed.
            connection.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(schema)))


@pytest.fixture
def source(tmp_path, monkeypatch):
    for name in ('TAWZEEF_ENABLE_GROQ', 'TAWZEEF_ENABLE_GOOGLE', 'TAWZEEF_AUTO_PROVISIONAL'):
        monkeypatch.setenv(name, '0')
    path = tmp_path / 'synthetic.sqlite3'
    with TestClient(create_app(path, seed_demo=True)), connect(path) as db:
        candidate = db.execute("SELECT id FROM users WHERE username='candidate'").fetchone()[0]
        hr = db.execute("SELECT id FROM users WHERE username='hr'").fetchone()[0]
        db.execute('INSERT INTO sessions(token_hash,user_id,expires_at) VALUES (?,?,?)',
                   ('synthetic-test-only', candidate, 1799999999))
        app = db.execute('''INSERT INTO applications(candidate_id,job_id,filename,resume_text,score_json)
            VALUES (?,'job-backend-python','fictional.docx','Skills: Python, SQL','{"score": 42}')''', (candidate,)).lastrowid
        db.execute("INSERT INTO audit_events(application_id,actor_id,action,details) VALUES (?,?,'submitted','{}')", (app, hr))
        screening_event = db.execute(
            "INSERT INTO audit_events(application_id,actor_id,action,details) VALUES (?,?,'screened','{}')",
            (app, hr),
        ).lastrowid
        db.execute('INSERT INTO screening_history(audit_event_id,score_json) VALUES (?,?)',
                   (screening_event, '{"score":42}'))
        db.execute('INSERT INTO provisional_job_revisions(job_id,revision) VALUES (?,?)',
                   ('job-backend-python', 1))
        db.execute('INSERT INTO provisional_application_revisions(application_id,revision) VALUES (?,?)', (app, 1))
        snapshot_id = db.execute('''INSERT INTO provisional_snapshots(application_id,job_id,job_revision,assignment_revision,
            source_context,source_revision,mask_revision,source_review_status,automatic_masked,additional_masked,
            score,required_mentioned,required_total,snapshot_kind,created_by)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (app, 'job-backend-python', 1, 1, '{"source":"synthetic"}', 1, 1, 'reviewed',
             0, 0, 42, 2, 3, 'scored', hr)).lastrowid
        db.execute('INSERT INTO auto_provisional_backfill(singleton,after_id) VALUES (1,0) '
                   'ON CONFLICT(singleton) DO UPDATE SET after_id=excluded.after_id')
        db.execute('''INSERT INTO auto_provisional_jobs(snapshot_id,state,attempts,lease_token,lease_until,
            job_id,job_revision,assignment_revision,source_revision,mask_revision,source_review_status,
            automatic_masked,additional_masked,score,required_mentioned,required_total,completed_at)
            VALUES (?,? ,2,'synthetic-lease',123456.5,'job-backend-python',1,1,1,1,'reviewed',0,0,42,2,3,
                    'synthetic-time')''', (snapshot_id, 'done'))
        db.execute('INSERT INTO auto_provisional_workers(worker_id,last_heartbeat) VALUES (?,?)',
                   ('synthetic-worker-1', 123456.5))
        db.execute('INSERT INTO provisional_thresholds(job_id,threshold,version) VALUES (?,?,?)',
                   ('job-backend-python', 60, 1))
        db.execute('INSERT INTO provisional_threshold_history(job_id,threshold,version,actor_id) VALUES (?,?,?,?)',
                   ('job-backend-python', 60, 1, hr))
        db.execute('INSERT INTO resume_mask_state(application_id,source_revision,mask_revision) VALUES (?,?,?)',
                   (app, 1, 2))
        db.execute('''INSERT INTO resume_masks(application_id,revision,source_revision,source_sha256,raw_sha256,
            spans_json,created_by) VALUES (?,?,?,?,?,?,?)''',
            (app, 2, 1, 'a' * 64, 'b' * 64, '[]', hr))
        db.execute('INSERT INTO resume_mask_prior_scores(application_id,mask_revision,score_json) VALUES (?,?,?)',
                   (app, 1, '{"score":40}'))
        db.execute('''INSERT INTO resume_field_reviews(application_id,version,source_sha256,fields_json,created_by,
            source_context) VALUES (?,?,?,?,?,?)''',
            (app, 1, 'c' * 64, '{"fields":[]}', hr, '{"source":"synthetic"}'))
        db.execute('''INSERT INTO rubric_criteria(job_id,category,label,created_by)
            VALUES ('job-backend-python','mandatory','Python',?)''', (hr,))
        db.execute('''INSERT INTO rubric_evidence(application_id,start_offset,end_offset,excerpt,created_by,source_context)
            VALUES (?,8,14,'Python',?,'synthetic-context')''', (app, hr))
        assessment = db.execute('''INSERT INTO rubric_assessments(application_id,actor_id,assessment_json,result_json,
            criteria_fingerprint,source_fingerprint,source_context) VALUES (?,?,'{}','{}','criteria-hash','source-hash','synthetic-context')''',
            (app, hr)).lastrowid
        db.execute('INSERT INTO rubric_publications(application_id,assessment_id,snapshot_digest,published_by) VALUES (?,?,?,?)',
                   (app, assessment, 'snapshot-hash', hr))
        db.execute('''INSERT INTO rubric_audit_events(actor_id,action,job_id,application_id,reference_id)
            VALUES (?,'assessment_saved','job-backend-python',?,?)''', (hr, app, assessment))
        db.execute('INSERT INTO rubric_triage_thresholds(job_id,threshold,version) VALUES (?,?,?)',
                   ('job-backend-python', 70, 1))
        db.execute('INSERT INTO rubric_triage_audit(job_id,actor_id,threshold,version) VALUES (?,?,?,?)',
                   ('job-backend-python', hr, 70, 1))
        conversation = db.execute('INSERT INTO conversations(owner_id,title) VALUES (?,?)',
                                  (candidate, 'Synthetic policy chat')).lastrowid
        db.execute('''INSERT INTO conversation_messages(conversation_id,question,answer,sources_json,mode,
            context_role,status_application_id) VALUES (?,?,?,?,?,?,?)''',
            (conversation, 'Synthetic question?', 'Synthetic answer.', '[]', 'lexical', 'candidate', app))
        document = db.execute('''INSERT INTO knowledge_documents(title,audience,filename,text,active,created_by,
            pages_json,collection,job_id,sections_json,ocr_pages_json)
            VALUES ('Synthetic handbook','staff','fictional.txt','Synthetic policy text',1,?,'[]',
                    'handbook','job-backend-python','[]','[]')''', (hr,)).lastrowid
        db.execute("INSERT INTO knowledge_document_audit(document_id,actor_id,action) VALUES (?,?,'created')",
                   (document, hr))
        db.execute('UPDATE knowledge_settings SET include_sample_policies=0 WHERE id=1')
        db.execute('INSERT INTO knowledge_settings_audit(actor_id,include_sample_policies) VALUES (?,0)', (hr,))
        db.execute("INSERT INTO job_audit_events(job_id,actor_id,action) VALUES ('job-backend-python',?,'updated')",
                   (hr,))
        db.execute("INSERT INTO recruitment_workflows(application_id,last_step) VALUES (?,'screening')", (app,))
        db.execute('INSERT INTO hr_review_references(reference,application_id,actor_id,session_hash,job_id,status,revision,status_revision,expires_at) '
                   'VALUES (?,?,?,?,?,?,?,?,?)',
                   ('synthetic-review-reference', app, hr, 'synthetic-session-hash', 'job-backend-python',
                    'submitted', 2, 3, 1799999999))
        db.execute('INSERT INTO hr_review_status_revisions(application_id,revision) VALUES (?,3)', (app,))
        db.execute('INSERT INTO user_admin_audit(actor_id,target_id,action,details) VALUES (?,?,?,?)',
                   (hr, candidate, 'granted', '{}'))
        db.execute('INSERT INTO user_admins(user_id,granted_by) VALUES (?,?)', (hr, hr))
    return path


def table_rows(connection, schema, table):
    columns = TABLE_COLUMNS[table]
    key = migration._PRIMARY_KEYS[table]
    query = sql.SQL('SELECT {} FROM {}.{} ORDER BY {}').format(
        sql.SQL(', ').join(map(sql.Identifier, columns)), sql.Identifier(schema),
        sql.Identifier(table), sql.Identifier(key))
    return connection.execute(query).fetchall()


def test_copy_preserves_values_foreign_keys_and_counts(pg, source):
    connection, schema = pg
    counts = rehearse(source, connection, schema)
    with sqlite3.connect(source) as original:
        for table, columns in TABLE_COLUMNS.items():
            names = ', '.join(f'"{name}"' for name in columns)
            key = migration._PRIMARY_KEYS[table]
            rows = original.execute(f'SELECT {names} FROM "{table}" ORDER BY "{key}"').fetchall()
            assert table_rows(connection, schema, table) == rows
            assert counts[table] == len(rows)
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        connection.execute(sql.SQL("INSERT INTO {}.audit_events VALUES (9999,9999,9999,'x','{{}}','x')").format(sql.Identifier(schema)))


def test_bad_source_rolls_back_entire_schema(pg, source):
    connection, schema = pg
    with sqlite3.connect(source) as db:
        db.execute("UPDATE applications SET resume_text='bad' || char(0) || 'value'")
    with pytest.raises(ValueError, match='Unsupported text'):
        rehearse(source, connection, schema)
    assert connection.execute('SELECT 1 FROM pg_namespace WHERE nspname=%s', (schema,)).fetchone() is None


def test_existing_destination_and_unknown_source_column_are_never_overwritten(pg, source):
    connection, schema = pg
    connection.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
    connection.execute(sql.SQL('CREATE TABLE {}.sentinel(value text)').format(sql.Identifier(schema)))
    with pytest.raises(psycopg.errors.DuplicateSchema):
        rehearse(source, connection, schema)
    assert connection.execute('SELECT 1 FROM pg_namespace WHERE nspname=%s', (schema,)).fetchone()
    with sqlite3.connect(source) as db:
        db.execute('ALTER TABLE users ADD COLUMN unsupported TEXT')
    with pytest.raises(ValueError, match='Unsupported source schema'):
        rehearse(source, connection, schema + 'a')
    assert connection.execute('SELECT 1 FROM pg_namespace WHERE nspname=%s', (schema + 'a',)).fetchone() is None


def test_copy_reads_one_snapshot_while_source_changes(pg, source, monkeypatch):
    connection, schema = pg
    with sqlite3.connect(source) as db:
        db.execute('PRAGMA journal_mode=WAL')
        before = db.execute("SELECT title FROM jobs WHERE id='job-backend-python'").fetchone()[0]
    original = migration._snapshot

    def snapshot_then_change(path):
        snapshot = original(path)
        with sqlite3.connect(source) as writer:
            writer.execute("UPDATE jobs SET title='Changed after snapshot' WHERE id='job-backend-python'")
        return snapshot

    monkeypatch.setattr(migration, '_snapshot', snapshot_then_change)
    rehearse(source, connection, schema)
    title = connection.execute(sql.SQL("SELECT title FROM {}.jobs WHERE id='job-backend-python'").format(sql.Identifier(schema))).fetchone()[0]
    assert title == before
    with sqlite3.connect(source) as db:
        assert db.execute("SELECT title FROM jobs WHERE id='job-backend-python'").fetchone()[0] == 'Changed after snapshot'


def test_rejects_unsafe_schema_without_touching_database(pg, source):
    connection, _ = pg
    for name in ('public', 'tawzeef_rehearsal_', 'tawzeef_rehearsal_test;DROP', 'x'):
        with pytest.raises(ValueError, match='prefix'):
            rehearse(source, connection, name)


def test_rejects_existing_transaction_and_source_fk_corruption(pg, source):
    connection, schema = pg
    with connection.transaction(), pytest.raises(ValueError, match='idle'):
        rehearse(source, connection, schema)
    assert connection.execute('SELECT 1 FROM pg_namespace WHERE nspname=%s', (schema,)).fetchone() is None
    with sqlite3.connect(source) as db:
        db.execute('PRAGMA foreign_keys=OFF')
        db.execute('UPDATE applications SET candidate_id=999999')
    with pytest.raises(ValueError, match='foreign-key'):
        rehearse(source, connection, schema)
    assert connection.execute('SELECT 1 FROM pg_namespace WHERE nspname=%s', (schema,)).fetchone() is None


def test_cli_reports_only_counts_and_generic_failure(pg, source):
    connection, schema = pg
    env = os.environ.copy()
    env['TAWZEEF_POSTGRES_REHEARSAL_DSN'] = env['TAWZEEF_TEST_POSTGRES_DSN']
    command = [sys.executable, '-m', 'app.postgres_core_rehearsal', '--source', str(source), '--schema', schema]
    result = subprocess.run(command, cwd=Path(__file__).resolve().parents[1], env=env,
                            capture_output=True, text=True, timeout=120, check=False)
    assert result.returncode == 0
    assert 'partial_rehearsal_only' in result.stdout and 'sensitive data' in result.stdout
    assert 'synthetic-test-only' not in result.stdout + result.stderr
    assert 'Skills: Python' not in result.stdout + result.stderr
    failure = subprocess.run(command, cwd=Path(__file__).resolve().parents[1], env=env,
                             capture_output=True, text=True, timeout=120, check=False)
    assert failure.returncode == 1
    assert 'no new schema was committed' in failure.stderr
    assert 'synthetic-test-only' not in failure.stdout + failure.stderr
    assert connection.execute('SELECT 1 FROM pg_namespace WHERE nspname=%s', (schema,)).fetchone()


def test_optional_lifecycle_copy_preserves_rows_and_foreign_keys(pg, source):
    connection, schema = pg
    with sqlite3.connect(source) as db:
        app_id = db.execute('SELECT id FROM applications LIMIT 1').fetchone()[0]
        candidate = db.execute("SELECT id FROM users WHERE username='candidate'").fetchone()[0]
        hr = db.execute("SELECT id FROM users WHERE username='hr'").fetchone()[0]
        interview = db.execute("""INSERT INTO interviews(application_id,candidate_id,start_at,end_at,interviewer,interviewer_key,status,created_by)
            VALUES (?,?,'2026-01-01T09:00:00Z','2026-01-01T10:00:00Z','Fictional','fictional','scheduled',?)""", (app_id, candidate, hr)).lastrowid
        db.execute('INSERT INTO interview_completions(interview_id,recorded_by) VALUES (?,?)', (interview, hr))
        db.execute('INSERT INTO google_context_revisions(interview_id,revision) VALUES (?,4)', (interview,))
        calendar_delivery = db.execute('''INSERT INTO google_deliveries(interview_id,application_id,kind,event_id,
            start_at,end_at,state,created_by,calendar_binding,calendar_etag)
            VALUES (?,?,'calendar','synthetic-event','start','end','confirmed',?,'primary','synthetic-etag')''',
            (interview, app_id, hr)).lastrowid
        email_delivery = db.execute('''INSERT INTO google_deliveries(interview_id,application_id,kind,recipient,
            start_at,end_at,state,created_by) VALUES (?,?,'email','candidate@example.test','start','end','confirmed',?)''',
            (interview, app_id, hr)).lastrowid
        db.execute('''INSERT INTO google_email_attempts(delivery_id,generation,state,provider_id,created_by,resolved_by)
            VALUES (?,0,'verified_sent','synthetic-message-id',?,?)''', (email_delivery, hr, hr))
        db.execute("INSERT INTO google_calendar_removals(delivery_id,state,actor_id) VALUES (?,'removed',?)",
                   (calendar_delivery, hr))
        db.execute('INSERT INTO google_delivery_context(delivery_id,candidate_id,revision) VALUES (?,?,?)',
                   (email_delivery, candidate, 4))
        db.execute('''INSERT INTO google_rejected_attempts(delivery_id,generation,kind,recipient,start_at,end_at,
            rejected_at,reviewed_by) VALUES (?,1,'email','candidate@example.test','start','end','synthetic-time',?)''',
            (email_delivery, hr))
        db.execute('''INSERT INTO cancellation_notices(interview_id,confirmation_id,application_id,recipient,
            start_at,end_at,state,provider_id,created_by,resolved_by)
            VALUES (?,?,?,'candidate@example.test','start','end','confirmed','synthetic-provider',?,?)''',
            (interview, email_delivery, app_id, hr, hr))
        slot = db.execute("""INSERT INTO interview_slots(start_at,end_at,interviewer,interviewer_key,created_by,interview_id,target_application_id,target_candidate_id)
            VALUES ('2026-01-01T09:00:00Z','2026-01-01T10:00:00Z','Fictional','fictional',?,?,?,?)""", (hr, interview, app_id, candidate)).lastrowid
        db.execute("INSERT INTO slot_audit_events(slot_id,actor_id,action) VALUES (?,?,'booked')", (slot, hr))
        booking = db.execute('INSERT INTO candidate_interview_bookings(interview_id,candidate_id) VALUES (?,?)',
                             (interview, candidate)).lastrowid
        db.execute('INSERT INTO candidate_interview_booking_reads(booking_id,actor_id) VALUES (?,?)',
                   (booking, hr))
        cancellation = db.execute(
            'INSERT INTO candidate_interview_cancellations(interview_id,candidate_id) VALUES (?,?)',
            (interview, candidate),
        ).lastrowid
        db.execute('INSERT INTO candidate_interview_cancellation_reads(cancellation_id,actor_id) VALUES (?,?)',
                   (cancellation, hr))
        db.execute('INSERT INTO hr_interview_cancellations(interview_id,candidate_id) VALUES (?,?)',
                   (interview, candidate))
        db.execute("INSERT INTO slot_batches(id,created_by,payload,fingerprint,status) "
                   "VALUES ('synthetic-slot-batch',?,'{}','synthetic-fingerprint','pending')", (hr,))
        db.execute("INSERT INTO job_offers(application_id,recipient_id,details,status,created_by) VALUES (?,?,'Fictional offer','accepted',?)", (app_id, candidate, hr))
        notification = db.execute("INSERT INTO hr_notifications(application_id,submitted_job_id) VALUES (?,'job-backend-python')", (app_id,)).lastrowid
        db.execute('INSERT INTO hr_notification_reads(notification_id,actor_id) VALUES (?,?)', (notification, hr))
    counts = rehearse(source, connection, schema, include_lifecycle=True)
    with sqlite3.connect(source) as original:
        source_tables = {
            row[0] for row in original.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        for table, columns in migration.LIFECYCLE_COLUMNS.items():
            if table in migration._OPTIONAL_GRAPH_TABLES and table not in source_tables:
                continue
            keys = migration.LIFECYCLE_KEYS[table]
            names = ', '.join(f'"{column}"' for column in columns)
            order = ', '.join(f'"{key}"' for key in keys)
            expected = original.execute(f'SELECT {names} FROM "{table}" ORDER BY {order}').fetchall()
            query = sql.SQL('SELECT {} FROM {}.{} ORDER BY {}').format(
                sql.SQL(', ').join(map(sql.Identifier, columns)), sql.Identifier(schema),
                sql.Identifier(table), sql.SQL(', ').join(map(sql.Identifier, keys)))
            assert connection.execute(query).fetchall() == expected
            assert counts[table] == len(expected)
    interview_id = connection.execute(sql.SQL('SELECT id FROM {}.interviews LIMIT 1').format(
        sql.Identifier(schema))).fetchone()[0]
    context_revision = sql.SQL('SELECT revision FROM {}.google_context_revisions WHERE interview_id=%s').format(
        sql.Identifier(schema))
    application_id = connection.execute(sql.SQL('SELECT application_id FROM {}.interviews WHERE id=%s').format(
        sql.Identifier(schema)), (interview_id,)).fetchone()[0]
    assert connection.execute(context_revision, (interview_id,)).fetchone()[0] == 4
    connection.execute(sql.SQL('UPDATE {}.interviews SET start_at=start_at WHERE id=%s').format(
        sql.Identifier(schema)), (interview_id,))
    assert connection.execute(context_revision, (interview_id,)).fetchone()[0] == 4
    connection.execute(sql.SQL('UPDATE {}.interviews SET start_at=%s WHERE id=%s').format(
        sql.Identifier(schema)), ('changed-start', interview_id))
    assert connection.execute(context_revision, (interview_id,)).fetchone()[0] == 5
    candidate_id = connection.execute(sql.SQL("SELECT id FROM {}.users WHERE username='candidate'").format(
        sql.Identifier(schema))).fetchone()[0]
    candidate_name = connection.execute(sql.SQL('SELECT display_name FROM {}.users WHERE id=%s').format(
        sql.Identifier(schema)), (candidate_id,)).fetchone()[0]
    connection.execute(sql.SQL('UPDATE {}.users SET display_name=display_name WHERE id=%s').format(
        sql.Identifier(schema)), (candidate_id,))
    assert connection.execute(context_revision, (interview_id,)).fetchone()[0] == 5
    connection.execute(sql.SQL('UPDATE {}.users SET display_name=%s WHERE id=%s').format(
        sql.Identifier(schema)), (candidate_name + ' Updated', candidate_id))
    assert connection.execute(context_revision, (interview_id,)).fetchone()[0] == 6
    connection.execute(sql.SQL('UPDATE {}.applications SET status=status WHERE id=%s').format(
        sql.Identifier(schema)), (application_id,))
    assert connection.execute(context_revision, (interview_id,)).fetchone()[0] == 6
    hr_status_revision = sql.SQL('SELECT revision FROM {}.hr_review_status_revisions WHERE application_id=%s').format(
        sql.Identifier(schema))
    assert connection.execute(hr_status_revision, (application_id,)).fetchone()[0] == 3
    connection.execute(sql.SQL('UPDATE {}.applications SET status=%s WHERE id=%s').format(
        sql.Identifier(schema)), ('reviewed', application_id))
    assert connection.execute(context_revision, (interview_id,)).fetchone()[0] == 7
    assert connection.execute(hr_status_revision, (application_id,)).fetchone()[0] == 4
    connection.execute(sql.SQL("UPDATE {}.jobs SET title=title WHERE id='job-backend-python'").format(
        sql.Identifier(schema)))
    assert connection.execute(context_revision, (interview_id,)).fetchone()[0] == 7
    connection.execute(sql.SQL("UPDATE {}.jobs SET title=title || %s WHERE id='job-backend-python'").format(
        sql.Identifier(schema)), (' Updated',))
    assert connection.execute(context_revision, (interview_id,)).fetchone()[0] == 8
    assert connection.execute("SELECT 1 FROM information_schema.tables WHERE table_schema=%s AND table_name='sessions'", (schema,)).fetchone()
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        connection.execute(sql.SQL('INSERT INTO {}.sessions VALUES (%s,999999,1)').format(sql.Identifier(schema)),
                           ('session-token-hash-not-real',))
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        connection.execute(
            sql.SQL('''INSERT INTO {}.provisional_snapshots
                (id,application_id,job_id,job_revision,assignment_revision,source_review_status,
                 snapshot_kind,created_by,created_at)
                VALUES (99999,999999,%s,1,1,%s,%s,1,%s)''').format(sql.Identifier(schema)),
            ('job-backend-python', 'reviewed', 'scored', 'x'),
        )
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        connection.execute(sql.SQL("INSERT INTO {}.interview_completions VALUES (9999,9999,'x')").format(sql.Identifier(schema)))
    application_id = connection.execute(sql.SQL('SELECT id FROM {}.applications LIMIT 1').format(sql.Identifier(schema))).fetchone()[0]
    state = sql.SQL('SELECT source_revision FROM {}.resume_mask_state WHERE application_id=%s').format(sql.Identifier(schema))
    assert connection.execute(state, (application_id,)).fetchone()[0] == 1
    connection.execute(sql.SQL('UPDATE {}.applications SET resume_text=resume_text WHERE id=%s').format(sql.Identifier(schema)),
                       (application_id,))
    assert connection.execute(state, (application_id,)).fetchone()[0] == 1
    connection.execute(sql.SQL('UPDATE {}.applications SET resume_text=resume_text || %s WHERE id=%s').format(sql.Identifier(schema)),
                       (' updated', application_id))
    assert connection.execute(state, (application_id,)).fetchone()[0] == 2
    connection.execute(sql.SQL('DELETE FROM {}.resume_mask_state WHERE application_id=%s').format(sql.Identifier(schema)),
                       (application_id,))
    connection.execute(sql.SQL('UPDATE {}.applications SET resume_text=resume_text || %s WHERE id=%s').format(sql.Identifier(schema)),
                       (' again', application_id))
    state_pair = sql.SQL('SELECT source_revision,mask_revision FROM {}.resume_mask_state WHERE application_id=%s').format(sql.Identifier(schema))
    assert connection.execute(state_pair, (application_id,)).fetchone() == (1, 0)
    rubric_revision = sql.SQL('SELECT revision FROM {}.rubric_publication_revisions WHERE application_id=%s').format(sql.Identifier(schema))
    publication = sql.SQL('SELECT assessment_id FROM {}.rubric_publications WHERE application_id=%s').format(sql.Identifier(schema))
    hr_id = connection.execute(sql.SQL("SELECT id FROM {}.users WHERE username='hr'").format(sql.Identifier(schema))).fetchone()[0]
    assessment_id = connection.execute(publication, (application_id,)).fetchone()[0]
    assert connection.execute(rubric_revision, (application_id,)).fetchone()[0] == 3
    connection.execute(sql.SQL('UPDATE {}.rubric_assessments SET result_json=%s WHERE id=%s').format(sql.Identifier(schema)),
                       ('{"score":43}', assessment_id))
    assert connection.execute(publication, (application_id,)).fetchone() is None
    assert connection.execute(rubric_revision, (application_id,)).fetchone()[0] == 4
    connection.execute(sql.SQL('INSERT INTO {}.rubric_publications(application_id,assessment_id,snapshot_digest,published_by) VALUES (%s,%s,%s,%s)').format(sql.Identifier(schema)),
                       (application_id, assessment_id, 'next-snapshot', hr_id))
    criterion_id = connection.execute(sql.SQL('SELECT id FROM {}.rubric_criteria WHERE job_id=%s LIMIT 1').format(sql.Identifier(schema)),
                                      ('job-backend-python',)).fetchone()[0]
    connection.execute(sql.SQL('UPDATE {}.rubric_criteria SET label=%s WHERE id=%s').format(sql.Identifier(schema)),
                       ('Python and SQL', criterion_id))
    assert connection.execute(publication, (application_id,)).fetchone() is None
    assert connection.execute(rubric_revision, (application_id,)).fetchone()[0] == 5
    connection.execute(sql.SQL('INSERT INTO {}.rubric_publications(application_id,assessment_id,snapshot_digest,published_by) VALUES (%s,%s,%s,%s)').format(sql.Identifier(schema)),
                       (application_id, assessment_id, 'next-snapshot', hr_id))
    connection.execute(sql.SQL('INSERT INTO {}.rubric_evidence(application_id,start_offset,end_offset,excerpt,created_by,created_at) VALUES (%s,0,1,%s,%s,%s)').format(sql.Identifier(schema)),
                       (application_id, 'S', hr_id, 'synthetic-time'))
    assert connection.execute(publication, (application_id,)).fetchone() is None
    assert connection.execute(rubric_revision, (application_id,)).fetchone()[0] == 6
    candidate_id = connection.execute(sql.SQL("SELECT id FROM {}.users WHERE username='candidate'").format(
        sql.Identifier(schema))).fetchone()[0]
    hr_id = connection.execute(sql.SQL("SELECT id FROM {}.users WHERE username='hr'").format(
        sql.Identifier(schema))).fetchone()[0]
    new_interview_id = connection.execute(sql.SQL('''INSERT INTO {}.interviews
        (application_id,candidate_id,start_at,end_at,interviewer,interviewer_key,status,created_by,created_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id''').format(sql.Identifier(schema)),
        (application_id, candidate_id, 'start', 'end', 'Synthetic', 'synthetic', 'scheduled', hr_id,
         'synthetic-time')).fetchone()[0]
    booking_id = connection.execute(sql.SQL('''INSERT INTO {}.candidate_interview_bookings
        (interview_id,candidate_id,created_at) VALUES (%s,%s,%s) RETURNING id''').format(sql.Identifier(schema)),
        (new_interview_id, candidate_id, 'synthetic-time')).fetchone()[0]
    assert new_interview_id > 1 and booking_id > 1
    admin_audit_id = connection.execute(sql.SQL('''INSERT INTO {}.user_admin_audit
        (actor_id,target_id,action,details,created_at) VALUES (%s,%s,%s,%s,%s) RETURNING id''').format(
        sql.Identifier(schema)), (hr_id, candidate_id, 'reviewed', '{}', 'synthetic-time')).fetchone()[0]
    assert admin_audit_id > 1
    conversation_id = connection.execute(sql.SQL('SELECT id FROM {}.conversations LIMIT 1').format(sql.Identifier(schema))).fetchone()[0]
    message_id = connection.execute(sql.SQL('''INSERT INTO {}.conversation_messages
        (conversation_id,question,answer,sources_json,mode,created_at,context_role)
        VALUES (%s,%s,%s,%s,%s,%s,%s)
        RETURNING id''').format(sql.Identifier(schema)),
        (conversation_id, 'Another synthetic question?', 'Another synthetic answer.', '[]', 'lexical',
         'synthetic-time', 'candidate')).fetchone()[0]
    assert message_id > 1
    document_id = connection.execute(sql.SQL('''INSERT INTO {}.knowledge_documents
        (title,audience,text,created_by,created_at) VALUES (%s,%s,%s,%s,%s) RETURNING id''').format(sql.Identifier(schema)),
        ('Another synthetic handbook', 'staff', 'Synthetic policy text', hr_id, 'synthetic-time')).fetchone()[0]
    audit_id = connection.execute(sql.SQL('''INSERT INTO {}.knowledge_document_audit
        (document_id,actor_id,action,created_at) VALUES (%s,%s,%s,%s) RETURNING id''').format(sql.Identifier(schema)),
        (document_id, hr_id, 'created', 'synthetic-time')).fetchone()[0]
    assert document_id > 1 and audit_id > 1


def test_application_demo_migration_runs_candidate_to_hire_journey(pg, source, monkeypatch):
    connection, _ = pg
    app_schema = 'tawzeef_exp_' + uuid.uuid4().hex[:16]
    try:
        with sqlite3.connect(source) as db:
            application_id = db.execute('SELECT id FROM applications LIMIT 1').fetchone()[0]
            db.execute("UPDATE applications SET status='advanced' WHERE id=?", (application_id,))
            candidate_id = db.execute("SELECT id FROM users WHERE username='candidate'").fetchone()[0]
            hr_id = db.execute("SELECT id FROM users WHERE username='hr'").fetchone()[0]
            interview_id = db.execute('''INSERT INTO interviews
                (application_id,candidate_id,start_at,end_at,interviewer,interviewer_key,status,created_by)
                VALUES (?,?,? ,?,? ,?,'scheduled',?)''',
                (application_id, candidate_id, '2020-01-01T09:00:00Z', '2020-01-01T10:00:00Z',
                 'Synthetic interviewer', 'synthetic interviewer', hr_id)).lastrowid
            db.execute('INSERT INTO interview_completions(interview_id,recorded_by) VALUES (?,?)',
                       (interview_id, hr_id))
            slot_id = db.execute('''INSERT INTO interview_slots
                (start_at,end_at,interviewer,interviewer_key,created_by,interview_id)
                VALUES (?,?,?,?,?,?)''',
                ('2020-01-01T09:00:00Z', '2020-01-01T10:00:00Z', 'Synthetic interviewer',
                 'synthetic interviewer', hr_id, interview_id)).lastrowid
        copied = rehearse(source, connection, app_schema, include_lifecycle=True,
                          application_demo_schema=True)
        assert copied['users'] == 3
        assert copied['applications'] == 1
        assert connection.execute(sql.SQL(
            'SELECT slot_id FROM {}.interviews WHERE id=%s').format(sql.Identifier(app_schema)),
            (interview_id,)).fetchone()[0] == slot_id

        monkeypatch.setenv('TAWZEEF_POSTGRES_DSN', os.environ['TAWZEEF_TEST_POSTGRES_DSN'])
        monkeypatch.setenv('TAWZEEF_POSTGRES_SCHEMA', app_schema)
        monkeypatch.setenv('TAWZEEF_POSTGRES_AUTO_PROVISIONAL', '0')
        from app.postgres_experimental import create_postgres_app

        with TestClient(create_postgres_app(seed_demo=True)) as client:
            assert client.get('/api/ready').json()['status'] == 'ready'
            login = client.post('/api/auth/login', json={
                'username': 'candidate', 'password': 'candidate-demo-only',
            })
            assert login.status_code == 200
            applications = client.get('/api/applications')
            assert applications.status_code == 200
            assert len(applications.json()) == 1
            assert applications.json()[0]['status'] == 'advanced'
            interviews = client.get('/api/interviews')
            assert interviews.status_code == 200
            assert len(interviews.json()) == 1
            assert interviews.json()[0]['status'] == 'scheduled'
            assert interviews.json()[0]['completed'] is True

            client.post('/api/auth/logout')
            login = client.post('/api/auth/login', json={'username': 'hr', 'password': 'hr-demo-only'})
            assert login.status_code == 200
            hr_applications = client.get('/api/applications')
            assert hr_applications.status_code == 200
            assert len(hr_applications.json()) == 1
            assert hr_applications.json()[0]['filename'] == 'fictional.docx'
            created_slot = client.post('/api/slots', json={
                'start_at': '2100-01-01T09:00:00Z',
                'end_at': '2100-01-01T09:30:00Z',
                'interviewer': 'Synthetic interviewer',
            })
            assert created_slot.status_code == 201
            slot_id = created_slot.json()['id']
            client.post('/api/auth/logout')
            login = client.post('/api/auth/login', json={
                'username': 'candidate', 'password': 'candidate-demo-only',
            })
            assert login.status_code == 200
            booked = client.post(f'/api/slots/{slot_id}/book', json={
                'application_id': application_id,
            })
            assert booked.status_code == 201
            booked_interview_id = booked.json()['id']
            interviews = client.get('/api/interviews')
            assert interviews.status_code == 200
            assert len(interviews.json()) == 2

            client.post('/api/auth/logout')
            login = client.post('/api/auth/login', json={'username': 'hr', 'password': 'hr-demo-only'})
            assert login.status_code == 200
            cancelled = client.post(f'/api/interviews/{booked_interview_id}/cancel')
            assert cancelled.status_code == 200
            offer = client.post(f'/api/applications/{application_id}/offers', json={
                'details': 'Synthetic offer for the migration integration check.',
            })
            assert offer.status_code == 201

            client.post('/api/auth/logout')
            login = client.post('/api/auth/login', json={
                'username': 'candidate', 'password': 'candidate-demo-only',
            })
            assert login.status_code == 200
            accepted = client.post(f"/api/offers/{offer.json()['id']}/respond", json={
                'decision': 'accepted',
            })
            assert accepted.status_code == 200
            assert accepted.json()['status'] == 'accepted'

            client.post('/api/auth/logout')
            login = client.post('/api/auth/login', json={'username': 'hr', 'password': 'hr-demo-only'})
            assert login.status_code == 200
            hired = client.post(f'/api/applications/{application_id}/decision', json={
                'decision': 'hire', 'note': 'Synthetic end-to-end migration check.',
            })
            assert hired.status_code == 200
            assert hired.json()['status'] == 'hired'
        version = connection.execute(sql.SQL('SELECT version FROM {}.metadata').format(
            sql.Identifier(app_schema))).fetchone()[0]
        assert version == 2
    finally:
        connection.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(app_schema)))


def test_optional_lifecycle_copy_translates_langgraph_checkpoint_writes(pg, source):
    from typing import TypedDict

    from langgraph.checkpoint.sqlite import SqliteSaver
    from langgraph.graph import END, START, StateGraph

    class State(TypedDict):
        value: str

    graph_builder = StateGraph(State)
    graph_builder.add_node('update', lambda state: {'value': state['value'] + '-saved'})
    graph_builder.add_edge(START, 'update')
    graph_builder.add_edge('update', END)
    with sqlite3.connect(source, check_same_thread=False) as db:
        saver = SqliteSaver(db)
        saver.setup()
        graph = graph_builder.compile(checkpointer=saver)
        config = {'configurable': {'thread_id': 'synthetic-checkpoint-thread'}}
        graph.invoke({'value': 'synthetic'}, config)
        latest = saver.get_tuple(config)
        assert latest is not None
        saver.put_writes(latest.config,
                         [('pending_synthetic_channel', {'value': 'pending-synthetic-write'})],
                         task_id='synthetic-task-id', task_path='review/update')

    connection, schema = pg
    counts = rehearse(source, connection, schema, include_lifecycle=True)
    assert counts['checkpoints'] >= 2
    assert counts['writes'] >= 1


def test_optional_lifecycle_unknown_column_aborts_entire_copy(pg, source):
    connection, schema = pg
    with sqlite3.connect(source) as db:
        db.execute('ALTER TABLE interviews ADD COLUMN unexpected TEXT')
    with pytest.raises(ValueError, match='Unsupported source schema for interviews'):
        rehearse(source, connection, schema, include_lifecycle=True)
    assert connection.execute('SELECT 1 FROM pg_namespace WHERE nspname=%s', (schema,)).fetchone() is None


def test_optional_lifecycle_bad_value_rolls_back_every_table(pg, source):
    connection, schema = pg
    with sqlite3.connect(source) as db:
        app_id = db.execute('SELECT id FROM applications LIMIT 1').fetchone()[0]
        hr = db.execute("SELECT id FROM users WHERE username='hr'").fetchone()[0]
        db.execute("INSERT INTO job_offers(application_id,details,status,created_by) VALUES (?,'bad' || char(0) || 'value','presented',?)", (app_id, hr))
    with pytest.raises(ValueError, match='Unsupported text in job_offers'):
        rehearse(source, connection, schema, include_lifecycle=True)
    assert connection.execute('SELECT 1 FROM pg_namespace WHERE nspname=%s', (schema,)).fetchone() is None


def test_optional_lifecycle_rehearsal_rejects_unmapped_source_tables(source):
    with sqlite3.connect(source) as db:
        migration._validate_lifecycle_schema(db)
        db.execute('CREATE TABLE future_feature_records (id INTEGER PRIMARY KEY, payload TEXT NOT NULL)')
        with pytest.raises(ValueError, match='Unmapped source tables: future_feature_records'):
            migration._validate_lifecycle_schema(db)
