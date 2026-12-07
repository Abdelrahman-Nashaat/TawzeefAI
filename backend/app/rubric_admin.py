"""HR-managed, evidence-linked rubric assessments for a local demonstration.

Reviewers work against a partially redacted resume; this is not a guarantee of
anonymity. Neither a score nor an assessment changes an application decision.
"""

import hashlib
import json
import time
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

from app.auth import COOKIE_NAME, User, require_roles, token_digest
from app.blind import redact_resume
from app.db import connect
from app.recruitment import get_application
from app.resume_mask import masked_source, require_reviewed_mask
from app.rubric import (
    WEIGHTS,
    Assessment,
    calculate_rubric,
    criteria_fingerprint,
    evidence_is_current,
    job_fingerprint,
)

router = APIRouter(prefix='/api')
HR = Annotated[User, Depends(require_roles('hr'))]
Category = Literal['mandatory', 'preferred', 'experience', 'projects', 'education']


def initialize_rubric_admin(path: str | Path) -> None:
    with connect(path) as db:
        db.executescript('''
        CREATE TABLE IF NOT EXISTS rubric_criteria (
            id INTEGER PRIMARY KEY, job_id TEXT NOT NULL REFERENCES jobs(id),
            category TEXT NOT NULL CHECK(category IN ('mandatory','preferred','experience','projects','education')),
            label TEXT NOT NULL, created_by INTEGER NOT NULL REFERENCES users(id),
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
        );
        CREATE TABLE IF NOT EXISTS rubric_evidence (
            id INTEGER PRIMARY KEY, application_id INTEGER NOT NULL REFERENCES applications(id),
            start_offset INTEGER NOT NULL, end_offset INTEGER NOT NULL, excerpt TEXT NOT NULL,
            created_by INTEGER NOT NULL REFERENCES users(id),
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
        );
        CREATE TABLE IF NOT EXISTS rubric_assessments (
            id INTEGER PRIMARY KEY, application_id INTEGER NOT NULL REFERENCES applications(id),
            actor_id INTEGER NOT NULL REFERENCES users(id), assessment_json TEXT NOT NULL,
            result_json TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
        );
        CREATE TABLE IF NOT EXISTS rubric_audit_events (
            id INTEGER PRIMARY KEY, actor_id INTEGER NOT NULL REFERENCES users(id),
            action TEXT NOT NULL, job_id TEXT REFERENCES jobs(id),
            application_id INTEGER REFERENCES applications(id), reference_id INTEGER,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
        );
        CREATE INDEX IF NOT EXISTS rubric_criteria_job ON rubric_criteria(job_id);
        CREATE INDEX IF NOT EXISTS rubric_evidence_application ON rubric_evidence(application_id);
        CREATE INDEX IF NOT EXISTS rubric_assessments_application ON rubric_assessments(application_id, id);
        CREATE TABLE IF NOT EXISTS rubric_publications (
            application_id INTEGER PRIMARY KEY REFERENCES applications(id),
            assessment_id INTEGER NOT NULL REFERENCES rubric_assessments(id),
            snapshot_digest TEXT NOT NULL,
            published_by INTEGER NOT NULL REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS rubric_publication_revisions (
            application_id INTEGER PRIMARY KEY REFERENCES applications(id) ON DELETE CASCADE,
            revision INTEGER NOT NULL DEFAULT 0
        );
        CREATE TRIGGER IF NOT EXISTS publication_revision_application_changed AFTER UPDATE OF resume_text,job_id,candidate_id ON applications BEGIN
            INSERT OR IGNORE INTO rubric_publication_revisions(application_id,revision)
                SELECT id,0 FROM applications WHERE id=OLD.id;
            UPDATE rubric_publication_revisions SET revision=revision+1 WHERE application_id=OLD.id;
        END;
        CREATE TRIGGER IF NOT EXISTS publication_revision_job_changed AFTER UPDATE ON jobs BEGIN
            INSERT OR IGNORE INTO rubric_publication_revisions(application_id,revision)
                SELECT id,0 FROM applications WHERE id IN (SELECT id FROM applications WHERE job_id=OLD.id);
            UPDATE rubric_publication_revisions SET revision=revision+1 WHERE application_id IN (SELECT id FROM applications WHERE job_id=OLD.id);
        END;
        CREATE TRIGGER IF NOT EXISTS publication_revision_criterion_added AFTER INSERT ON rubric_criteria BEGIN
            INSERT OR IGNORE INTO rubric_publication_revisions(application_id,revision)
                SELECT id,0 FROM applications WHERE id IN (SELECT id FROM applications WHERE job_id=NEW.job_id);
            UPDATE rubric_publication_revisions SET revision=revision+1 WHERE application_id IN (SELECT id FROM applications WHERE job_id=NEW.job_id);
        END;
        CREATE TRIGGER IF NOT EXISTS publication_revision_criterion_changed AFTER UPDATE ON rubric_criteria BEGIN
            INSERT OR IGNORE INTO rubric_publication_revisions(application_id,revision)
                SELECT id,0 FROM applications WHERE id IN (SELECT id FROM applications WHERE job_id IN (OLD.job_id,NEW.job_id));
            UPDATE rubric_publication_revisions SET revision=revision+1 WHERE application_id IN (SELECT id FROM applications WHERE job_id IN (OLD.job_id,NEW.job_id));
        END;
        CREATE TRIGGER IF NOT EXISTS publication_revision_criterion_removed AFTER DELETE ON rubric_criteria BEGIN
            INSERT OR IGNORE INTO rubric_publication_revisions(application_id,revision)
                SELECT id,0 FROM applications WHERE id IN (SELECT id FROM applications WHERE job_id=OLD.job_id);
            UPDATE rubric_publication_revisions SET revision=revision+1 WHERE application_id IN (SELECT id FROM applications WHERE job_id=OLD.job_id);
        END;
        CREATE TRIGGER IF NOT EXISTS publication_revision_evidence_added AFTER INSERT ON rubric_evidence BEGIN
            INSERT OR IGNORE INTO rubric_publication_revisions(application_id,revision)
                SELECT id,0 FROM applications WHERE id=NEW.application_id;
            UPDATE rubric_publication_revisions SET revision=revision+1 WHERE application_id=NEW.application_id;
        END;
        CREATE TRIGGER IF NOT EXISTS publication_revision_evidence_changed AFTER UPDATE ON rubric_evidence BEGIN
            INSERT OR IGNORE INTO rubric_publication_revisions(application_id,revision)
                SELECT id,0 FROM applications WHERE id IN (OLD.application_id,NEW.application_id);
            UPDATE rubric_publication_revisions SET revision=revision+1 WHERE application_id IN (OLD.application_id,NEW.application_id);
        END;
        CREATE TRIGGER IF NOT EXISTS publication_revision_evidence_removed AFTER DELETE ON rubric_evidence BEGIN
            INSERT OR IGNORE INTO rubric_publication_revisions(application_id,revision)
                SELECT id,0 FROM applications WHERE id=OLD.application_id;
            UPDATE rubric_publication_revisions SET revision=revision+1 WHERE application_id=OLD.application_id;
        END;
        CREATE TRIGGER IF NOT EXISTS publication_revision_assessment_added AFTER INSERT ON rubric_assessments BEGIN
            INSERT OR IGNORE INTO rubric_publication_revisions(application_id,revision)
                SELECT id,0 FROM applications WHERE id=NEW.application_id;
            UPDATE rubric_publication_revisions SET revision=revision+1 WHERE application_id=NEW.application_id;
        END;
        CREATE TRIGGER IF NOT EXISTS publication_revision_assessment_changed AFTER UPDATE ON rubric_assessments BEGIN
            INSERT OR IGNORE INTO rubric_publication_revisions(application_id,revision)
                SELECT id,0 FROM applications WHERE id IN (OLD.application_id,NEW.application_id);
            UPDATE rubric_publication_revisions SET revision=revision+1 WHERE application_id IN (OLD.application_id,NEW.application_id);
        END;
        CREATE TRIGGER IF NOT EXISTS publication_revision_assessment_removed AFTER DELETE ON rubric_assessments BEGIN
            INSERT OR IGNORE INTO rubric_publication_revisions(application_id,revision)
                SELECT id,0 FROM applications WHERE id=OLD.application_id;
            UPDATE rubric_publication_revisions SET revision=revision+1 WHERE application_id=OLD.application_id;
        END;
        CREATE TRIGGER IF NOT EXISTS publication_application_changed
        AFTER UPDATE OF resume_text,job_id,candidate_id ON applications BEGIN
            DELETE FROM rubric_publications WHERE application_id=OLD.id;
        END;
        CREATE TRIGGER IF NOT EXISTS publication_job_changed
        AFTER UPDATE ON jobs BEGIN
            DELETE FROM rubric_publications WHERE application_id IN (SELECT id FROM applications WHERE job_id=OLD.id);
        END;
        CREATE TRIGGER IF NOT EXISTS publication_criterion_added AFTER INSERT ON rubric_criteria BEGIN
            DELETE FROM rubric_publications WHERE application_id IN (SELECT id FROM applications WHERE job_id=NEW.job_id);
        END;
        CREATE TRIGGER IF NOT EXISTS publication_criterion_changed AFTER UPDATE ON rubric_criteria BEGIN
            DELETE FROM rubric_publications WHERE application_id IN (SELECT id FROM applications WHERE job_id IN (OLD.job_id,NEW.job_id));
        END;
        CREATE TRIGGER IF NOT EXISTS publication_criterion_removed AFTER DELETE ON rubric_criteria BEGIN
            DELETE FROM rubric_publications WHERE application_id IN (SELECT id FROM applications WHERE job_id=OLD.job_id);
        END;
        CREATE TRIGGER IF NOT EXISTS publication_evidence_added AFTER INSERT ON rubric_evidence BEGIN
            DELETE FROM rubric_publications WHERE application_id=NEW.application_id;
        END;
        CREATE TRIGGER IF NOT EXISTS publication_evidence_changed AFTER UPDATE ON rubric_evidence BEGIN
            DELETE FROM rubric_publications WHERE application_id IN (OLD.application_id,NEW.application_id);
        END;
        CREATE TRIGGER IF NOT EXISTS publication_evidence_removed AFTER DELETE ON rubric_evidence BEGIN
            DELETE FROM rubric_publications WHERE application_id=OLD.application_id;
        END;
        CREATE TRIGGER IF NOT EXISTS publication_assessment_added AFTER INSERT ON rubric_assessments BEGIN
            DELETE FROM rubric_publications WHERE application_id=NEW.application_id;
        END;
        CREATE TRIGGER IF NOT EXISTS publication_assessment_changed AFTER UPDATE ON rubric_assessments BEGIN
            DELETE FROM rubric_publications WHERE application_id IN (OLD.application_id,NEW.application_id);
        END;
        CREATE TRIGGER IF NOT EXISTS publication_assessment_removed AFTER DELETE ON rubric_assessments BEGIN
            DELETE FROM rubric_publications WHERE application_id=OLD.application_id;
        END;
        ''')
        columns = {row['name'] for row in db.execute('PRAGMA table_info(rubric_assessments)')}
        if 'criteria_fingerprint' not in columns:
            db.execute('ALTER TABLE rubric_assessments ADD COLUMN criteria_fingerprint TEXT')
        if 'source_fingerprint' not in columns:
            db.execute('ALTER TABLE rubric_assessments ADD COLUMN source_fingerprint TEXT')
        if 'source_context' not in columns:
            db.execute('ALTER TABLE rubric_assessments ADD COLUMN source_context TEXT')
        if 'job_fingerprint' not in columns:
            db.execute('ALTER TABLE rubric_assessments ADD COLUMN job_fingerprint TEXT')
        evidence_columns = {row['name'] for row in db.execute('PRAGMA table_info(rubric_evidence)')}
        if 'source_context' not in evidence_columns:
            db.execute('ALTER TABLE rubric_evidence ADD COLUMN source_context TEXT')


class CriterionCreate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    category: Category
    label: str = Field(min_length=1, max_length=200)

    @field_validator('label')
    @classmethod
    def normalize_label(cls, value: str) -> str:
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
            raise ValueError('Control characters are not allowed')
        value = ' '.join(value.split())
        if not value:
            raise ValueError('A criterion label is required')
        if redact_resume(value).masked:
            raise ValueError('A criterion cannot contain detected identifying information')
        return value


class ExpectedCriterion(BaseModel):
    model_config = ConfigDict(extra='forbid')
    criterion_ref: str = Field(pattern=r'^c-[1-9][0-9]{0,18}$')
    category: Category
    label: str = Field(min_length=1, max_length=200)


class EvidenceCreate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    source_digest: str | None = Field(default=None, pattern=r'^[a-f0-9]{64}$')
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    expected_source_sha256: str | None = Field(default=None, pattern=r'^[a-f0-9]{64}$')
    expected_source_context: str | None = Field(default=None, pattern=r'^[a-f0-9]{64}$')
    expected_criterion: ExpectedCriterion | None = None

    @model_validator(mode='after')
    def validate_range(self):
        if self.end <= self.start or self.end - self.start > 500:
            raise ValueError('Evidence must span 1 to 500 characters')
        if not any((self.source_digest, self.expected_source_sha256, self.expected_source_context)):
            raise ValueError('A current source digest or context is required')
        return self


def _source_digest(db, application_id: int, blind: dict) -> str:
    row = db.execute('''SELECT a.job_id,a.resume_text,j.title,j.required_skills,j.preferred_skills,j.responsibilities
        FROM applications a JOIN jobs j ON j.id=a.job_id WHERE a.id=?''', (application_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail='Application not found')
    criteria = [dict(item) for item in db.execute(
        'SELECT id,job_id,category,label FROM rubric_criteria WHERE job_id=? ORDER BY id', (row['job_id'],))]
    basis = json.dumps([row['job_id'], row['resume_text'], blind['text'], blind['context_sha256'], row['title'],
                        row['required_skills'], row['preferred_skills'], row['responsibilities'], criteria],
                       ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(basis.encode('utf-8')).hexdigest()


class Judgment(BaseModel):
    model_config = ConfigDict(extra='forbid')
    criterion_ref: str = Field(pattern=r'^c-[1-9][0-9]{0,18}$')
    status: Literal['met', 'missing', 'unknown']
    evidence_refs: list[str] = Field(default_factory=list, max_length=20)
    absence_review_attested: StrictBool = False

    @field_validator('evidence_refs')
    @classmethod
    def validate_evidence_refs(cls, refs: list[str]) -> list[str]:
        import re
        if len(refs) != len(set(refs)) or any(not re.fullmatch(r'e-[1-9][0-9]{0,18}', ref) for ref in refs):
            raise ValueError('Invalid or duplicated evidence references')
        return refs

    @model_validator(mode='after')
    def validate_status_evidence(self):
        if self.status == 'unknown' and self.evidence_refs:
            raise ValueError('Unknown judgments cannot claim evidence')
        if self.status != 'unknown' and not self.evidence_refs:
            raise ValueError('A reviewed judgment requires evidence')
        if self.status == 'missing' and not self.absence_review_attested:
            raise ValueError('Attest that you reviewed the available source and found no evidence for this criterion')
        if self.status != 'missing' and self.absence_review_attested:
            raise ValueError('Absence attestation applies only to missing judgments')
        return self


class AssessmentCreate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    judgments: list[Judgment] = Field(max_length=250)
    expected_source_context: str | None = Field(default=None, pattern=r'^[a-f0-9]{64}$')
    source_digest: str | None = Field(default=None, pattern=r'^[a-f0-9]{64}$')

    @model_validator(mode='after')
    def no_duplicates(self):
        refs = [j.criterion_ref for j in self.judgments]
        if len(refs) != len(set(refs)):
            raise ValueError('Duplicate criteria')
        return self


def require_job(db, job_id: str) -> None:
    if not db.execute('SELECT 1 FROM jobs WHERE id = ?', (job_id,)).fetchone():
        raise HTTPException(status_code=404, detail='Job not found')


def public_criterion(row) -> dict:
    return {'criterion_ref': f"c-{row['id']}", 'job_id': row['job_id'],
            'category': row['category'], 'label': row['label']}


def public_evidence(row) -> dict:
    return {'evidence_ref': f"e-{row['id']}", 'application_id': row['application_id'],
            'start': row['start_offset'], 'end': row['end_offset'], 'excerpt': row['excerpt']}


@router.get('/jobs/{job_id}/rubric/criteria')
def list_criteria(job_id: str, request: Request, user: HR):
    with connect(request.app.state.database_path) as db:
        require_job(db, job_id)
        return [public_criterion(row) for row in db.execute(
            'SELECT * FROM rubric_criteria WHERE job_id = ? ORDER BY id', (job_id,))]


@router.post('/jobs/{job_id}/rubric/criteria', status_code=201)
def create_criterion(job_id: str, payload: CriterionCreate, request: Request, user: HR):
    with connect(request.app.state.database_path) as db:
        db.execute('BEGIN IMMEDIATE')
        require_job(db, job_id)
        if db.execute('SELECT COUNT(*) FROM rubric_criteria WHERE job_id = ? AND category = ?',
                      (job_id, payload.category)).fetchone()[0] >= 50:
            raise HTTPException(status_code=409, detail='Category criterion limit reached')
        cursor = db.execute('INSERT INTO rubric_criteria (job_id,category,label,created_by) VALUES (?,?,?,?)',
                            (job_id, payload.category, payload.label, user.id))
        if cursor.lastrowid > 9999:
            raise HTTPException(status_code=409, detail='Criterion reference limit reached')
        db.execute('INSERT INTO rubric_audit_events (actor_id,action,job_id,reference_id) VALUES (?, ?, ?, ?)',
                   (user.id, 'criterion_created', job_id, cursor.lastrowid))
        return public_criterion(db.execute('SELECT * FROM rubric_criteria WHERE id=?', (cursor.lastrowid,)).fetchone())


@router.get('/applications/{application_id}/rubric/source')
def blind_source(application_id: int, request: Request, user: HR):
    with connect(request.app.state.database_path) as db:
        db.execute('BEGIN')
        blind = masked_source(db, application_id)
        digest = _source_digest(db, application_id, blind)
    return {'text': blind['text'], 'source_digest': digest, 'source_sha256': blind['source_sha256'],
            'source_context': blind['context_sha256'], 'requires_review': True, 'notice': blind['notice']}


@router.post('/applications/{application_id}/rubric/suggestions')
def semantic_suggestions(application_id: int, request: Request, user: HR):
    """Suggest spans locally, then recheck the session, source and rubric."""
    from app.semantic_screening import suggest

    path = request.app.state.database_path
    with connect(path) as db:
        db.execute('BEGIN')
        application = get_application(db, application_id)
        job_id = application['job_id']
        blind = masked_source(db, application_id)
        require_reviewed_mask(blind)
        source_digest = _source_digest(db, application_id, blind)
        source = blind['text']
        criteria = [public_criterion(row) for row in db.execute(
            'SELECT * FROM rubric_criteria WHERE job_id = ? ORDER BY id', (job_id,))]
    if not criteria:
        raise HTTPException(status_code=409, detail='No rubric criteria are configured for this job')
    from app.resume_structure import structure_resume

    sections = structure_resume(source)['sections']
    recognized = [name for name, section in sections.items() if section['items']]
    truncated = any(section['truncated'] for section in sections.values())
    candidates = suggest(source, criteria)
    with connect(path) as db:
        db.execute('BEGIN')
        token = request.cookies.get(COOKIE_NAME, '')
        actor = db.execute('''SELECT u.id,u.username,u.role FROM sessions s
            JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires_at>? AND u.active=1''',
            (token_digest(token), int(time.time()))).fetchone()
        if actor is None or actor['id'] != user.id or actor['username'] != user.username or actor['role'] != 'hr':
            raise HTTPException(status_code=401, detail='Session changed during screening')
        current = get_application(db, application_id)
        current_criteria = [public_criterion(row) for row in db.execute(
            'SELECT * FROM rubric_criteria WHERE job_id = ? ORDER BY id', (job_id,))]
        current_blind = masked_source(db, application_id)
        current_digest = _source_digest(db, application_id, current_blind)
        if (current['job_id'] != job_id or current_blind['context_sha256'] != blind['context_sha256']
                or current_criteria != criteria or current_digest != source_digest):
            raise HTTPException(status_code=409, detail='Source or criteria changed; retry screening')
    return {'source_digest': source_digest, 'source_sha256': blind['source_sha256'],
            'source_context': blind['context_sha256'],
            'offset_unit': 'unicode_code_points', 'criteria': candidates, 'requires_human_review': True,
            'status': 'ok' if recognized else 'no_recognized_sections',
            'recognized_sections': recognized, 'sections_truncated': truncated,
            'notice': ('Experimental local suggestions only. Similarity does not establish a qualification; '
                       'redaction is partial and missing suggestions do not prove absence. Some sections may be '
                       'unrecognized or truncated; review the full source and each suggested excerpt.'
                       + (' No recognizable resume sections were found.' if not recognized else ''))}


@router.get('/applications/{application_id}/rubric/evidence')
def list_evidence(application_id: int, request: Request, user: HR):
    with connect(request.app.state.database_path) as db:
        db.execute('BEGIN')
        blind = masked_source(db, application_id)
        return [public_evidence(row) for row in db.execute(
            'SELECT * FROM rubric_evidence WHERE application_id = ? ORDER BY id', (application_id,))
            if (row['source_context'] or blind['source_sha256']) == blind['context_sha256']
            and 0 <= row['start_offset'] < row['end_offset'] <= len(blind['text'])
            and blind['text'][row['start_offset']:row['end_offset']] == row['excerpt']]


@router.post('/applications/{application_id}/rubric/evidence', status_code=201)
def create_evidence(application_id: int, payload: EvidenceCreate, request: Request, user: HR):
    with connect(request.app.state.database_path) as db:
        db.execute('BEGIN IMMEDIATE')
        application = get_application(db, application_id)
        blind = masked_source(db, application_id)
        require_reviewed_mask(blind)
        source_digest = _source_digest(db, application_id, blind)
        if payload.source_digest is not None and payload.source_digest != source_digest:
            raise HTTPException(status_code=409, detail='Source or criteria changed; reopen the review')
        if (payload.expected_source_context is not None
                and payload.expected_source_context != blind['context_sha256']):
            raise HTTPException(status_code=409, detail='Source changed; request fresh suggestions')
        if payload.expected_source_sha256 is not None:
            digest = blind['source_sha256']
            if digest != payload.expected_source_sha256:
                raise HTTPException(status_code=409, detail='Source changed; request fresh suggestions')
        if payload.expected_criterion is not None:
            expected = payload.expected_criterion
            criterion = db.execute('SELECT * FROM rubric_criteria WHERE id=? AND job_id=?',
                                   (int(expected.criterion_ref[2:]), application['job_id'])).fetchone()
            if criterion is None or criterion['category'] != expected.category or criterion['label'] != expected.label:
                raise HTTPException(status_code=409, detail='Criterion changed; request fresh suggestions')
        if payload.end > len(blind['text']):
            raise HTTPException(status_code=422, detail='Evidence range exceeds the source')
        excerpt = blind['text'][payload.start:payload.end]
        if not excerpt.strip():
            raise HTTPException(status_code=422, detail='Evidence must contain visible text')
        cursor = db.execute('''INSERT INTO rubric_evidence
            (application_id,start_offset,end_offset,excerpt,created_by,source_context) VALUES (?,?,?,?,?,?)''',
            (application_id, payload.start, payload.end, excerpt, user.id, blind['context_sha256']))
        if cursor.lastrowid > 9999:
            raise HTTPException(status_code=409, detail='Evidence reference limit reached')
        db.execute('INSERT INTO rubric_audit_events (actor_id,action,application_id,reference_id) VALUES (?, ?, ?, ?)',
                   (user.id, 'evidence_created', application_id, cursor.lastrowid))
        return public_evidence(db.execute('SELECT * FROM rubric_evidence WHERE id=?', (cursor.lastrowid,)).fetchone())


@router.get('/applications/{application_id}/rubric/assessment')
def latest_assessment(application_id: int, request: Request, user: HR):
    with connect(request.app.state.database_path) as db:
        db.execute('BEGIN')
        application = get_application(db, application_id)
        row = db.execute('''SELECT id, actor_id, assessment_json, result_json, created_at, criteria_fingerprint, source_fingerprint, source_context, job_fingerprint,
            (SELECT MAX(id) FROM rubric_audit_events e WHERE e.application_id=rubric_assessments.application_id
             AND e.action='assessment_created' AND e.reference_id=rubric_assessments.id) AS audit_event_id
            FROM rubric_assessments
            WHERE application_id=? ORDER BY id DESC LIMIT 1''', (application_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail='Assessment not found')
        result = json.loads(row['result_json'])
        # Older saved assessments had no explicit absence attestation. Treat
        # those judgments as unknown until a reviewer makes a fresh assessment.
        legacy_missing = False
        for component in result['components']:
            for claim in component['claims']:
                if claim['status'] == 'missing' and claim.get('absence_review_attested') is not True:
                    claim.update(status='unknown', evidence_refs=[], reviewed_by_hr=False,
                                 absence_review_attested=False)
                    legacy_missing = True
        if legacy_missing:
            result = calculate_rubric(Assessment.model_validate({
                component['category']: component['claims'] for component in result['components']
            }))
        assessed = {claim['criterion_ref'] for component in result['components'] for claim in component['claims']}
        current_rows = db.execute('SELECT id,category,label FROM rubric_criteria WHERE job_id = ?',
                                  (application['job_id'],)).fetchall()
        current = {f"c-{item['id']}" for item in current_rows}
        criteria_changed = (not row['criteria_fingerprint'] or
                            row['criteria_fingerprint'] != criteria_fingerprint(current_rows))
        blind = masked_source(db, application_id)
        blind_source = blind['text']
        source_digest = blind['source_sha256']
        source_changed = (not row['source_fingerprint'] or row['source_fingerprint'] != source_digest or
                          (row['source_context'] or row['source_fingerprint']) != blind['context_sha256'])
        current_job = db.execute('SELECT * FROM jobs WHERE id=?', (application['job_id'],)).fetchone()
        job_changed = (not row['job_fingerprint'] or row['job_fingerprint'] != job_fingerprint(current_job))
        try:
            stored_assessment = Assessment.model_validate_json(row['assessment_json'])
            evidence = db.execute('SELECT * FROM rubric_evidence WHERE application_id=?', (application_id,)).fetchall()
            evidence_changed = not evidence_is_current(stored_assessment, blind_source, evidence, blind['context_sha256'])
            if not legacy_missing:
                result = calculate_rubric(stored_assessment)
            assessed = {claim.criterion_ref: category for category in WEIGHTS
                        for claim in getattr(stored_assessment, category)}
            current = {f"c-{item['id']}": item['category'] for item in current_rows}
        except (TypeError, ValueError):
            evidence_changed = True
        return {'id': row['id'], 'audit_event_id': row['audit_event_id'], 'actor_id': row['actor_id'], 'created_at': row['created_at'],
                'result': result, 'outdated': blind['status'] != 'reviewed' or legacy_missing or assessed != current or criteria_changed or source_changed or evidence_changed or job_changed,
                'requires_absence_review': legacy_missing}


@router.get('/rubric/audit')
def rubric_audit(request: Request, user: HR):
    with connect(request.app.state.database_path) as db:
        return [dict(row) for row in db.execute('SELECT * FROM rubric_audit_events ORDER BY id DESC')]


@router.post('/applications/{application_id}/rubric/assessment', status_code=201)
def assess(application_id: int, payload: AssessmentCreate, request: Request, user: HR):
    with connect(request.app.state.database_path) as db:
        db.execute('BEGIN IMMEDIATE')
        application = get_application(db, application_id)
        criteria = db.execute('SELECT * FROM rubric_criteria WHERE job_id = ? ORDER BY id',
                              (application['job_id'],)).fetchall()
        if not criteria:
            raise HTTPException(status_code=409, detail='No rubric criteria are configured for this job')
        known = {f"c-{row['id']}": row for row in criteria}
        judgments = {j.criterion_ref: j for j in payload.judgments}
        if not set(judgments).issubset(known):
            raise HTTPException(status_code=422, detail='Criterion does not belong to the application job')
        grouped = {key: [] for key in WEIGHTS}
        for criterion_ref, row in known.items():
            judgment = judgments.get(criterion_ref)
            status = judgment.status if judgment else 'unknown'
            refs = judgment.evidence_refs if judgment else []
            for ref in refs:
                if not db.execute('SELECT 1 FROM rubric_evidence WHERE id = ? AND application_id = ?',
                                  (int(ref[2:]), application_id)).fetchone():
                    raise HTTPException(status_code=422, detail='Evidence does not belong to the application')
            grouped[row['category']].append({'criterion_ref': criterion_ref, 'status': status,
                'evidence_refs': refs, 'reviewed_by_hr': status != 'unknown',
                'absence_review_attested': judgment.absence_review_attested if judgment else False})
        assessment = Assessment.model_validate(grouped)
        blind = masked_source(db, application_id)
        require_reviewed_mask(blind)
        if (payload.expected_source_context or blind['source_sha256']) != blind['context_sha256']:
            raise HTTPException(status_code=409, detail='Source changed; review again')
        if payload.source_digest is not None and payload.source_digest != _source_digest(db, application_id, blind):
            raise HTTPException(status_code=409, detail='Source or criteria changed; review again')
        evidence = db.execute('SELECT * FROM rubric_evidence WHERE application_id=?', (application_id,)).fetchall()
        if not evidence_is_current(assessment, blind['text'], evidence, blind['context_sha256']):
            raise HTTPException(status_code=409, detail='Evidence no longer matches the current resume; review it again')
        result = calculate_rubric(assessment)
        job = db.execute('SELECT * FROM jobs WHERE id=?', (application['job_id'],)).fetchone()
        cursor = db.execute('''INSERT INTO rubric_assessments
            (application_id,actor_id,assessment_json,result_json,criteria_fingerprint,source_fingerprint,source_context,job_fingerprint) VALUES (?,?,?,?,?,?,?,?)''',
            (application_id, user.id, assessment.model_dump_json(), json.dumps(result), criteria_fingerprint(criteria),
             blind['source_sha256'], blind['context_sha256'], job_fingerprint(job)))
        event = db.execute('INSERT INTO rubric_audit_events (actor_id,action,application_id,reference_id) VALUES (?, ?, ?, ?)',
                           (user.id, 'assessment_created', application_id, cursor.lastrowid))
        return {'id': cursor.lastrowid, 'audit_event_id': event.lastrowid, 'actor_id': user.id, 'result': result}
