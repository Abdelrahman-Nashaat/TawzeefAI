"""Versioned, HR-selected résumé masking for the synthetic PostgreSQL demo."""

import json
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from app.auth import User
from app.blind import redact_resume
from app.resume_mask import (
    MAX_SOURCE_CHARS,
    NOTICE,
    MaskSave,
    Span,
    _apply,
    _context_sha256,
    _digest,
)

DDL = (
    '''CREATE TABLE IF NOT EXISTS resume_mask_state (
        application_id bigint PRIMARY KEY REFERENCES applications(id) ON DELETE CASCADE,
        source_revision bigint NOT NULL DEFAULT 0 CHECK(source_revision >= 0),
        mask_revision bigint NOT NULL DEFAULT 0 CHECK(mask_revision >= 0))''',
    '''CREATE TABLE IF NOT EXISTS resume_masks (
        application_id bigint NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
        revision bigint NOT NULL CHECK(revision > 0), source_revision bigint NOT NULL CHECK(source_revision >= 0),
        source_sha256 text NOT NULL, raw_sha256 text NOT NULL, spans_json text NOT NULL,
        created_by bigint NOT NULL REFERENCES users(id),
        created_at timestamptz NOT NULL DEFAULT clock_timestamp(), PRIMARY KEY(application_id,revision))''',
    '''CREATE TABLE IF NOT EXISTS resume_mask_prior_scores (
        application_id bigint NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
        mask_revision bigint NOT NULL, score_json text NOT NULL,
        PRIMARY KEY(application_id,mask_revision))''',
    '''CREATE OR REPLACE FUNCTION tawzeef_resume_mask_source_changed() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.resume_text IS DISTINCT FROM OLD.resume_text THEN
                INSERT INTO resume_mask_state(application_id,source_revision,mask_revision)
                VALUES(NEW.id,1,0)
                ON CONFLICT(application_id) DO UPDATE
                    SET source_revision=resume_mask_state.source_revision+1;
            END IF;
            RETURN NEW;
        END;
        $$''',
    'DROP TRIGGER IF EXISTS resume_mask_source_changed ON applications',
    '''CREATE TRIGGER resume_mask_source_changed AFTER UPDATE OF resume_text ON applications
        FOR EACH ROW EXECUTE FUNCTION tawzeef_resume_mask_source_changed()''',
)


def _base(db, application_id: int, *, lock: str = ''):
    if lock not in ('', 'FOR SHARE', 'FOR UPDATE'):
        raise ValueError('Invalid row lock')
    row = db.execute(f'SELECT resume_text FROM applications WHERE id=%s {lock}', (application_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail='Application not found')
    raw = row['resume_text']
    base = redact_resume(raw).text
    state = db.execute('SELECT source_revision,mask_revision FROM resume_mask_state WHERE application_id=%s',
                       (application_id,)).fetchone()
    source_revision = state['source_revision'] if state else 0
    revision = state['mask_revision'] if state else 0
    latest = db.execute('SELECT COALESCE(MAX(revision),0) AS revision FROM resume_masks WHERE application_id=%s',
                        (application_id,)).fetchone()['revision']
    if revision != latest:
        raise HTTPException(status_code=409, detail='Resume mask state is invalid; review storage before proceeding')
    return raw, base, source_revision, revision


def _mask_row(db, application_id: int, source_revision: int, revision: int, raw: str, base: str):
    row = db.execute('''SELECT source_revision,source_sha256,raw_sha256,spans_json FROM resume_masks
        WHERE application_id=%s AND revision=%s''', (application_id, revision)).fetchone()
    if (row is None or row['source_revision'] != source_revision or row['source_sha256'] != _digest(base)
            or row['raw_sha256'] != _digest(raw)):
        raise HTTPException(status_code=409, detail='Resume mask is stale; review it before proceeding')
    try:
        values = json.loads(row['spans_json'])
        if not isinstance(values, list) or len(values) > 200:
            raise ValueError('Invalid stored mask')
        spans = [Span.model_validate(value) for value in values]
        text = _apply(base, spans)
    except (TypeError, ValueError, KeyError):
        raise HTTPException(status_code=409, detail='Resume mask is invalid; review it before proceeding') from None
    return spans, text


def masked_source(db, application_id: int) -> dict:
    """Return the version-bound source for screening inside an authorized transaction."""
    raw, base, source_revision, revision = _base(db, application_id)
    status, text = 'unreviewed', base
    if revision:
        _, text = _mask_row(db, application_id, source_revision, revision, raw, base)
        status = 'reviewed'
    source_sha = _digest(text)
    return {'text': text, 'source_sha256': source_sha, 'source_revision': source_revision,
            'mask_revision': revision, 'context_sha256': _context_sha256(source_sha, source_revision, revision),
            'status': status, 'automatic_masked': redact_resume(raw).masked,
            'additional_masked': text != base, 'notice': NOTICE}


def install_routes(app, connect, authenticate, authorize_locked):
    @app.get('/api/applications/{application_id}/resume/mask')
    def read_mask(application_id: int, request: Request, user: Annotated[User, Depends(authenticate)]):
        with connect() as db:
            authorize_locked(db, request, user, 'hr')
            raw, base, source_revision, revision = _base(db, application_id, lock='FOR SHARE')
            if len(base) > MAX_SOURCE_CHARS:
                raise HTTPException(status_code=422, detail='Redacted resume exceeds the review limit')
            status, spans = 'unreviewed', []
            if revision:
                try:
                    spans, _ = _mask_row(db, application_id, source_revision, revision, raw, base)
                    status = 'reviewed'
                except HTTPException as exc:
                    if exc.status_code != 409:
                        raise
                    status = 'stale'
            authorize_locked(db, request, user, 'hr')
            return {'source': base, 'source_sha256': _digest(base), 'source_revision': source_revision,
                    'revision': revision, 'status': status, 'spans': [span.model_dump() for span in spans],
                    'offset_unit': 'unicode_code_points', 'notice': NOTICE}

    @app.put('/api/applications/{application_id}/resume/mask')
    def save_mask(application_id: int, payload: MaskSave, request: Request,
                  user: Annotated[User, Depends(authenticate)]):
        with connect() as db:
            authorize_locked(db, request, user, 'hr')
            raw, base, source_revision, revision = _base(db, application_id, lock='FOR UPDATE')
            if len(base) > MAX_SOURCE_CHARS:
                raise HTTPException(status_code=422, detail='Redacted resume exceeds the review limit')
            if (payload.source_sha256 != _digest(base) or payload.expected_source_revision != source_revision
                    or payload.expected_revision != revision):
                raise HTTPException(status_code=409, detail='Resume or mask changed; reload before saving')
            try:
                _apply(base, payload.spans)
            except ValueError:
                raise HTTPException(status_code=422, detail='Invalid selection in redacted resume') from None
            next_revision = revision + 1
            db.execute('''INSERT INTO resume_mask_state(application_id,source_revision,mask_revision)
                VALUES(%s,%s,%s) ON CONFLICT(application_id) DO UPDATE SET mask_revision=EXCLUDED.mask_revision''',
                (application_id, source_revision, next_revision))
            db.execute('''INSERT INTO resume_masks(application_id,revision,source_revision,source_sha256,
                raw_sha256,spans_json,created_by) VALUES(%s,%s,%s,%s,%s,%s,%s)''',
                (application_id, next_revision, source_revision, _digest(base), _digest(raw),
                 json.dumps([span.model_dump() for span in payload.spans], separators=(',', ':')), user.id))
            db.execute('''INSERT INTO resume_mask_prior_scores(application_id,mask_revision,score_json)
                SELECT id,%s,score_json FROM applications WHERE id=%s AND score_json IS NOT NULL
                ON CONFLICT(application_id,mask_revision) DO NOTHING''', (next_revision, application_id))
            db.execute('UPDATE applications SET score_json=NULL WHERE id=%s AND score_json IS NOT NULL',
                       (application_id,))
            db.execute('''INSERT INTO provisional_application_revisions(application_id,revision)
                VALUES(%s,1) ON CONFLICT(application_id) DO UPDATE
                SET revision=provisional_application_revisions.revision+1''', (application_id,))
            db.execute('''INSERT INTO audit_events(application_id,actor_id,action,details)
                VALUES(%s,%s,'resume_mask_reviewed',%s)''',
                (application_id, user.id, json.dumps({'revision': next_revision, 'span_count': len(payload.spans)})))
            db.execute('''UPDATE auto_provisional_jobs SET state='pending',attempts=0,lease_token=NULL,lease_until=NULL,
                job_id=NULL,job_revision=NULL,assignment_revision=NULL,source_revision=NULL,mask_revision=NULL,
                source_review_status=NULL,automatic_masked=NULL,additional_masked=NULL,score=NULL,
                required_mentioned=NULL,required_total=NULL,completed_at=NULL
                WHERE snapshot_id=(SELECT id FROM provisional_snapshots WHERE application_id=%s
                    ORDER BY id DESC LIMIT 1) AND snapshot_id IN (
                        SELECT id FROM provisional_snapshots WHERE application_id=%s AND snapshot_kind='pending')''',
                (application_id, application_id))
            authorize_locked(db, request, user, 'hr')
            source = masked_source(db, application_id)
            return {key: value for key, value in source.items() if key != 'text'}

    @app.get('/api/applications/{application_id}/resume/mask/prior-scores')
    def prior_scores(application_id: int, request: Request, user: Annotated[User, Depends(authenticate)]):
        with connect() as db:
            authorize_locked(db, request, user, 'hr')
            _base(db, application_id, lock='FOR SHARE')
            rows = db.execute('''SELECT p.mask_revision,p.score_json,m.created_at
                FROM resume_mask_prior_scores p JOIN resume_masks m
                ON m.application_id=p.application_id AND m.revision=p.mask_revision
                WHERE p.application_id=%s ORDER BY p.mask_revision DESC LIMIT 100''',
                (application_id,)).fetchall()
            entries = []
            for row in rows:
                try:
                    result = json.loads(row['score_json'])
                    if not isinstance(result, dict):
                        raise TypeError('Invalid archived score')
                except (TypeError, ValueError):
                    result = None
                entries.append({'mask_revision': row['mask_revision'], 'archived_at': row['created_at'],
                                'result': result})
            authorize_locked(db, request, user, 'hr')
            return {'entries': entries,
                    'notice': 'Historical screening scores predate the current mask and are not current.'}
