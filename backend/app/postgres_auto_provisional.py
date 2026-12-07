"""Opt-in, bounded PostgreSQL worker for provisional keyword screening."""

import json
import secrets
import threading
import time

from fastapi import HTTPException

from app.postgres_resume_mask import masked_source
from app.provisional_queue import (
    MAX_SKILL_CHARS,
    MAX_SKILL_JSON_CHARS,
    MAX_SKILLS,
    MAX_SOURCE_BYTES,
    MAX_SOURCE_CHARS,
)
from app.recruitment import score_masked_resume

LEASE_SECONDS = 60
MAX_ATTEMPTS = 3
MAX_CONCURRENT_CLAIMS = 2


def _revision(db, table, key, value):
    row = db.execute(f'SELECT revision FROM {table} WHERE {key}=%s', (value,)).fetchone()
    return row['revision'] if row else 0


def _bounded_job(db, job_id):
    row = db.execute('SELECT required_skills,preferred_skills FROM jobs WHERE id=%s', (job_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail='Job not found')
    if any(len(row[key]) > MAX_SKILL_JSON_CHARS for key in ('required_skills', 'preferred_skills')):
        raise HTTPException(status_code=422, detail='Job exceeds the local screening work limit; review manually')
    try:
        job = {key: json.loads(row[key]) for key in ('required_skills', 'preferred_skills')}
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail='Job skills are invalid; review manually') from None
    values = list(job.values())
    if (any(not isinstance(value, list) for value in values)
            or sum(len(value) for value in values) > MAX_SKILLS
            or any(not isinstance(skill, str) or len(skill) > MAX_SKILL_CHARS for value in values for skill in value)):
        raise HTTPException(status_code=422, detail='Job exceeds the local screening work limit; review manually')
    return job


def _backfill(db):
    cursor = db.execute('SELECT after_id FROM auto_provisional_backfill WHERE singleton=1 FOR UPDATE').fetchone()['after_id']
    batch = db.execute('''SELECT id,application_id,snapshot_kind FROM provisional_snapshots
        WHERE id>%s ORDER BY id LIMIT 100''', (cursor,)).fetchall()
    for item in batch:
        if item['snapshot_kind'] != 'pending':
            continue
        latest = db.execute('SELECT id FROM provisional_snapshots WHERE application_id=%s ORDER BY id DESC LIMIT 1',
                            (item['application_id'],)).fetchone()
        if latest and latest['id'] == item['id']:
            db.execute('INSERT INTO auto_provisional_jobs(snapshot_id) VALUES(%s) ON CONFLICT DO NOTHING', (item['id'],))
    if batch:
        db.execute('UPDATE auto_provisional_backfill SET after_id=%s WHERE singleton=1', (batch[-1]['id'],))


def _claim(connect):
    token = secrets.token_hex(24)
    with connect() as db:
        # One transaction-level lock makes the concurrent-claim cap global across
        # all app processes, while SKIP LOCKED keeps individual claims nonblocking.
        lock = db.execute("SELECT pg_try_advisory_xact_lock(hashtext('tawzeef-auto-provisional')) AS acquired").fetchone()
        if not lock['acquired']:
            return None
        _backfill(db)
        db.execute('''UPDATE auto_provisional_jobs SET state='failed',lease_token=NULL,lease_until=NULL
            WHERE state='running' AND lease_until<=extract(epoch FROM clock_timestamp()) AND attempts>=%s''',
            (MAX_ATTEMPTS,))
        running = db.execute('''SELECT count(*) AS count FROM auto_provisional_jobs
            WHERE state='running' AND lease_until>extract(epoch FROM clock_timestamp())''').fetchone()['count']
        if running >= MAX_CONCURRENT_CLAIMS:
            return None
        row = db.execute('''WITH candidate AS (
                SELECT snapshot_id FROM auto_provisional_jobs
                WHERE state='pending' OR (state='running' AND lease_until<=extract(epoch FROM clock_timestamp()) AND attempts<%s)
                ORDER BY snapshot_id FOR UPDATE SKIP LOCKED LIMIT 1
            )
            UPDATE auto_provisional_jobs j SET state='running',attempts=j.attempts+1,
                lease_token=%s,lease_until=extract(epoch FROM clock_timestamp())+%s
            FROM candidate c WHERE j.snapshot_id=c.snapshot_id RETURNING j.snapshot_id''',
            (MAX_ATTEMPTS, token, LEASE_SECONDS)).fetchone()
        return (row['snapshot_id'], token) if row else None


def _set_state(connect, snapshot_id, token, state):
    with connect() as db:
        db.execute('''UPDATE auto_provisional_jobs SET state=%s,lease_token=NULL,lease_until=NULL
            WHERE snapshot_id=%s AND state='running' AND lease_token=%s
            AND lease_until>extract(epoch FROM clock_timestamp())''', (state, snapshot_id, token))


def _process(connect, snapshot_id, token):
    try:
        with connect() as db:
            row = db.execute('''SELECT s.application_id,s.job_id,s.snapshot_kind,a.status,
                    octet_length(a.resume_text) AS source_bytes,a.job_id AS current_job,
                    a.resume_text FROM provisional_snapshots s JOIN applications a ON a.id=s.application_id
                WHERE s.id=%s''', (snapshot_id,)).fetchone()
            if row is None:
                _set_state(connect, snapshot_id, token, 'superseded')
                return
            application_id, job_id = row['application_id'], row['job_id']
            latest = db.execute('SELECT id FROM provisional_snapshots WHERE application_id=%s ORDER BY id DESC LIMIT 1',
                                (application_id,)).fetchone()
            if (row['snapshot_kind'] != 'pending' or latest is None or latest['id'] != snapshot_id
                    or row['status'] in ('hired', 'rejected', 'withdrawn') or row['current_job'] != job_id):
                _set_state(connect, snapshot_id, token, 'superseded')
                return
            if row['source_bytes'] > MAX_SOURCE_BYTES or len(row['resume_text']) > MAX_SOURCE_CHARS:
                _set_state(connect, snapshot_id, token, 'manual')
                return
            job = _bounded_job(db, job_id)
            source = masked_source(db, application_id)
            if source['status'] != 'reviewed':
                _set_state(connect, snapshot_id, token, 'manual')
                return
            revisions = (source['source_revision'], source['mask_revision'])
            job_revision = _revision(db, 'provisional_job_revisions', 'job_id', job_id)
            assignment_revision = _revision(db, 'provisional_application_revisions', 'application_id', application_id)
        result = score_masked_resume(job, source)
        required = result['required']
        with connect() as db:
            # Keep lock ordering aligned with mask saving: application first,
            # then worker row. This avoids an application/lease-row deadlock.
            application = db.execute('SELECT job_id,status FROM applications WHERE id=%s FOR UPDATE',
                                     (application_id,)).fetchone()
            lease = db.execute('''SELECT state,lease_token,
                    lease_until>extract(epoch FROM clock_timestamp()) AS lease_active
                FROM auto_provisional_jobs WHERE snapshot_id=%s FOR UPDATE''', (snapshot_id,)).fetchone()
            if (lease is None or lease['state'] != 'running' or lease['lease_token'] != token
                    or not lease['lease_active']):
                return
            latest = db.execute('SELECT id FROM provisional_snapshots WHERE application_id=%s ORDER BY id DESC LIMIT 1',
                                (application_id,)).fetchone()
            current_source = masked_source(db, application_id)
            if (application is None or application['status'] in ('hired', 'rejected', 'withdrawn')
                    or application['job_id'] != job_id or latest is None or latest['id'] != snapshot_id
                    or _revision(db, 'provisional_job_revisions', 'job_id', job_id) != job_revision
                    or _revision(db, 'provisional_application_revisions', 'application_id', application_id) != assignment_revision
                    or (current_source['source_revision'], current_source['mask_revision']) != revisions
                    or current_source['context_sha256'] != source['context_sha256']
                    or current_source['status'] != 'reviewed'):
                db.execute('''UPDATE auto_provisional_jobs SET state='superseded',lease_token=NULL,lease_until=NULL
                    WHERE snapshot_id=%s AND lease_token=%s''', (snapshot_id, token))
                return
            db.execute('''UPDATE auto_provisional_jobs SET state='done',lease_token=NULL,lease_until=NULL,
                job_id=%s,job_revision=%s,assignment_revision=%s,source_revision=%s,mask_revision=%s,
                source_review_status=%s,automatic_masked=%s,additional_masked=%s,score=%s,
                required_mentioned=%s,required_total=%s,completed_at=clock_timestamp()
                WHERE snapshot_id=%s AND lease_token=%s''',
                (job_id, job_revision, assignment_revision, *revisions, source['status'],
                 source['automatic_masked'], source['additional_masked'], result['score'],
                 sum(bool(item['mentioned']) for item in required), len(required), snapshot_id, token))
    except HTTPException:
        _set_state(connect, snapshot_id, token, 'manual')
    except Exception:  # noqa: BLE001 - bounded retry without logging résumé content.
        with connect() as db:
            db.execute('''UPDATE auto_provisional_jobs SET state=CASE WHEN attempts>=%s THEN 'failed' ELSE 'pending' END,
                lease_token=NULL,lease_until=NULL WHERE snapshot_id=%s AND state='running' AND lease_token=%s
                AND lease_until>extract(epoch FROM clock_timestamp())''', (MAX_ATTEMPTS, snapshot_id, token))


class PostgresAutoScreenWorker:
    def __init__(self, connect):
        self.connect = connect
        self.worker_id = secrets.token_hex(16)
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._run, name='postgres-provisional-screen-worker', daemon=False)

    def _heartbeat(self):
        now = time.time()
        with self.connect() as db:
            db.execute('DELETE FROM auto_provisional_workers WHERE last_heartbeat<%s', (now - 300,))
            db.execute('''INSERT INTO auto_provisional_workers(worker_id,last_heartbeat) VALUES(%s,%s)
                ON CONFLICT(worker_id) DO UPDATE SET last_heartbeat=EXCLUDED.last_heartbeat''',
                (self.worker_id, now))

    def _run(self):
        next_heartbeat = 0
        while not self.stop_event.is_set():
            try:
                if time.monotonic() >= next_heartbeat:
                    self._heartbeat()
                    next_heartbeat = time.monotonic() + 5
                claim = _claim(self.connect)
                if claim:
                    _process(self.connect, *claim)
                else:
                    self.stop_event.wait(1)
            except Exception:  # noqa: BLE001 - keep the opt-in worker alive across transient failures.
                self.stop_event.wait(1)
        try:
            with self.connect() as db:
                db.execute('DELETE FROM auto_provisional_workers WHERE worker_id=%s', (self.worker_id,))
        except Exception:  # noqa: BLE001,S110 - heartbeat expires if shutdown cannot delete it.
            pass

    def start(self):
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        self.thread.join(timeout=10)
