"""Explicitly shared, recipient-bound feedback in the local PostgreSQL demo."""
import hashlib
import json
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt

from app.auth import User
from app.postgres_rubric import (
    WEIGHTS,
    _source,
    criterion_ref,
    validate_saved_review,
)
from app.postgres_rubric_audit import record_event as record_rubric_event

DDL = ('''CREATE TABLE IF NOT EXISTS candidate_rubric_feedback (
    application_id bigint PRIMARY KEY REFERENCES applications(id),
    recipient_id bigint NOT NULL REFERENCES users(id),
    assessment_event_id bigint NOT NULL REFERENCES hr_rubric_history(audit_event_id),
    source_digest text NOT NULL, explanation text NOT NULL,
    include_details boolean NOT NULL DEFAULT false,
    published_by bigint NOT NULL REFERENCES users(id),
    published_at timestamptz NOT NULL DEFAULT clock_timestamp())''',
    'ALTER TABLE candidate_rubric_feedback ADD COLUMN IF NOT EXISTS include_details boolean NOT NULL DEFAULT false',
)


class Publication(BaseModel):
    audit_event_id: StrictInt = Field(gt=0)
    explanation: str = Field(min_length=1, max_length=2000)
    include_details: StrictBool = False


class PublicationSnapshot(BaseModel):
    model_config = ConfigDict(extra='forbid')
    assessment_id: StrictInt = Field(gt=0)
    snapshot_digest: str = Field(pattern=r'^[a-f0-9]{64}$')


def current_review_record(db, application_id, event_id, digest):
    row = db.execute('''SELECT h.review_json,h.source_digest,h.reviewer_id,
        e.details,e.action,e.actor_id,e.application_id AS audit_application
        FROM hr_rubric_history h JOIN audit_events e ON e.id=h.audit_event_id
        JOIN hr_rubric_assessments a ON a.application_id=h.application_id
        WHERE h.application_id=%s AND h.audit_event_id=%s
          AND h.audit_event_id=(SELECT max(audit_event_id) FROM hr_rubric_history WHERE application_id=%s)
          AND h.source_digest=a.source_digest AND h.review_json=a.review_json AND h.reviewer_id=a.reviewer_id
        FOR SHARE OF h,e,a''', (application_id, event_id, application_id)).fetchone()
    try:
        details = json.loads(row['details'])
        data = json.loads(row['review_json'])
        validated = validate_saved_review(db, application_id, data, digest)
        valid = (row['source_digest'] == digest and row['action'] == 'rubric_reviewed'
                 and row['actor_id'] == row['reviewer_id'] and row['audit_application'] == application_id
                 and details.get('source_digest') == digest
                 and details.get('review_digest') == hashlib.sha256(row['review_json'].encode()).hexdigest()
                 and validated is not None)
        if not valid:
            return None
        return validated
    except (ValueError, TypeError, KeyError, AttributeError):
        return None


def current_review(db, application_id, event_id, digest):
    record = current_review_record(db, application_id, event_id, digest)
    return (record['lower'], record['upper']) if record else None


def candidate_preview(review):
    """Shape a current criterion-level review for the shared candidate UI."""
    if review is None or review['version'] != 2:
        return None
    labels = {criterion_ref(item): item['label'] for item in review['criteria']}
    excerpts = {f"e-{item['id']}": item['excerpt'] for item in review['evidence']}
    components = []
    criteria = []
    for component in review['result']['components']:
        components.append({key: component[key] for key in (
            'category', 'weight', 'minimum_points', 'maximum_points', 'covered_weight', 'unconfigured', 'counts')})
        for claim in component['claims']:
            criteria.append({
                'category': component['category'],
                'criterion': labels[claim['criterion_ref']],
                'status': claim['status'],
                'evidence': [excerpts[ref] for ref in claim['evidence_refs']],
            })
    return {
        'status': 'current',
        'bounds': {
            'minimum': review['result']['minimum_score'],
            'maximum': review['result']['maximum_score'],
            'coverage_percent': review['result']['coverage_percent'],
        },
        'components': components,
        'criteria': criteria,
        'notice': ('This is a human-reviewed summary of available evidence, not verified ability or a hiring decision. '
                   'A score range reflects uncertainty; missing evidence does not prove a lack of skill.'),
    }


def release_snapshot(db, application_id):
    """Return a snapshot only for the latest current criterion-level review."""
    try:
        _, _, digest, _ = _source(db, application_id)
    except HTTPException as error:
        if error.status_code in (409, 422):
            return None, None, None, None
        raise
    event = db.execute('SELECT max(audit_event_id) AS id FROM hr_rubric_history WHERE application_id=%s',
                       (application_id,)).fetchone()['id']
    if event is None:
        return None, None, None, None
    review = current_review_record(db, application_id, event, digest)
    preview = candidate_preview(review)
    if preview is None:
        return None, None, None, None
    encoded = json.dumps({'version': 1, 'assessment_id': event, 'source_digest': digest, 'preview': preview},
                         ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return event, hashlib.sha256(encoded).hexdigest(), preview, digest


def store_publication(db, application_id, event_id, digest, explanation, include_details, user_id, recipient_id):
    db.execute('''INSERT INTO candidate_rubric_feedback(application_id,recipient_id,assessment_event_id,source_digest,explanation,include_details,published_by)
        VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(application_id) DO UPDATE SET
        recipient_id=EXCLUDED.recipient_id,assessment_event_id=EXCLUDED.assessment_event_id,
        source_digest=EXCLUDED.source_digest,explanation=EXCLUDED.explanation,published_by=EXCLUDED.published_by,
        include_details=EXCLUDED.include_details,published_at=clock_timestamp()''',
        (application_id, recipient_id, event_id, digest, explanation, include_details, user_id))
    db.execute("INSERT INTO audit_events(application_id,actor_id,action,details) VALUES (%s,%s,'feedback_published',%s)",
               (application_id, user_id, json.dumps({'assessment_event_id': event_id,
                                                      'include_details': include_details})))
    record_rubric_event(db, user_id, 'assessment_published', application_id=application_id,
                        reference_id=event_id)


def install_routes(app, connect, authenticate, authorize_locked):
    @app.post('/api/applications/{application_id}/candidate-feedback')
    def publish(application_id: int, payload: Publication, request: Request,
                user: Annotated[User, Depends(authenticate)]):
        explanation = payload.explanation.strip()
        if not explanation:
            raise HTTPException(status_code=422, detail='Feedback explanation is required')
        with connect() as db:
            authorize_locked(db, request, user, 'hr')
            row, _, digest, _ = _source(db, application_id)
            owner = db.execute('SELECT candidate_id FROM applications WHERE id=%s', (application_id,)).fetchone()['candidate_id']
            if not db.execute("SELECT 1 FROM users WHERE id=%s AND role='candidate' AND active=1 FOR SHARE", (owner,)).fetchone():
                raise HTTPException(status_code=409, detail='An active candidate is required')
            bounds = current_review(db, application_id, payload.audit_event_id, digest)
            if bounds is None:
                raise HTTPException(status_code=409, detail='A current reviewed assessment is required')
            store_publication(db, row['id'], payload.audit_event_id, digest, explanation,
                              payload.include_details, user.id, owner)
            authorize_locked(db, request, user, 'hr')
            return {'lower': bounds[0], 'upper': bounds[1], 'explanation': explanation,
                    'assessment_event_id': payload.audit_event_id, 'include_details': payload.include_details}

    @app.get('/api/applications/{application_id}/rubric/candidate-publication')
    def publication_preview(application_id: int, request: Request,
                            user: Annotated[User, Depends(authenticate)]):
        with connect() as db:
            authorize_locked(db, request, user, 'hr')
            application = db.execute('SELECT id FROM applications WHERE id=%s FOR SHARE',
                                     (application_id,)).fetchone()
            if application is None:
                raise HTTPException(status_code=404, detail='Application not found')
            event_id, snapshot_digest, preview, source_digest = release_snapshot(db, application_id)
            release = db.execute('SELECT assessment_event_id,source_digest,include_details FROM candidate_rubric_feedback WHERE application_id=%s FOR SHARE',
                                 (application_id,)).fetchone()
            current = preview is not None
            published = bool(current and release and release['include_details']
                             and release['assessment_event_id'] == event_id
                             and release['source_digest'] == source_digest)
            authorize_locked(db, request, user, 'hr')
            return {'status': 'current' if current else 'unavailable', 'published': published,
                    'has_publication': release is not None,
                    'assessment_id': event_id, 'snapshot_digest': snapshot_digest, 'preview': preview}

    @app.put('/api/applications/{application_id}/rubric/candidate-publication')
    def publish_snapshot(application_id: int, payload: PublicationSnapshot, request: Request,
                         user: Annotated[User, Depends(authenticate)]):
        with connect() as db:
            authorize_locked(db, request, user, 'hr')
            _, _, source_digest, _ = _source(db, application_id)
            event_id, snapshot_digest, _, snapshot_source_digest = release_snapshot(db, application_id)
            if (event_id != payload.assessment_id or snapshot_digest != payload.snapshot_digest
                    or source_digest != snapshot_source_digest):
                raise HTTPException(status_code=409, detail='Assessment changed; review the preview again')
            owner = db.execute('SELECT candidate_id FROM applications WHERE id=%s FOR UPDATE',
                               (application_id,)).fetchone()['candidate_id']
            if not db.execute("SELECT 1 FROM users WHERE id=%s AND role='candidate' AND active=1 FOR SHARE",
                              (owner,)).fetchone():
                raise HTTPException(status_code=409, detail='An active candidate is required')
            store_publication(db, application_id, event_id, source_digest,
                              'HR-shared reviewed assessment', True, user.id, owner)
            authorize_locked(db, request, user, 'hr')
            return {'published': True}

    @app.delete('/api/applications/{application_id}/rubric/candidate-publication')
    def withdraw_snapshot(application_id: int, request: Request,
                          user: Annotated[User, Depends(authenticate)]):
        return retract(application_id, request, user)

    @app.get('/api/applications/{application_id}/candidate-feedback')
    def read(application_id: int, request: Request, user: Annotated[User, Depends(authenticate)]):
        with connect() as db:
            authorize_locked(db, request, user, 'candidate')
            application = db.execute('SELECT id FROM applications WHERE id=%s AND candidate_id=%s FOR UPDATE',
                                     (application_id, user.id)).fetchone()
            if application is None:
                raise HTTPException(status_code=404, detail='Application not found')
            feedback = db.execute('SELECT * FROM candidate_rubric_feedback WHERE application_id=%s AND recipient_id=%s FOR SHARE',
                                  (application_id,user.id)).fetchone()
            bounds = None
            if feedback:
                try:
                    _, _, digest, _ = _source(db, application_id)
                    if feedback['source_digest'] == digest:
                        bounds = current_review(db, application_id, feedback['assessment_event_id'], digest)
                except HTTPException as error:
                    if error.status_code not in (409, 422):
                        raise
            authorize_locked(db, request, user, 'candidate')
            if bounds is None:
                return {'status': 'unavailable'}
            return {'status': 'current', 'lower': bounds[0], 'upper': bounds[1], 'explanation': feedback['explanation'],
                    'notice': 'HR-reviewed assessment; scores do not verify qualifications or determine the hiring decision.'}

    @app.get('/api/applications/{application_id}/candidate-assessment')
    def candidate_assessment(application_id: int, request: Request,
                             user: Annotated[User, Depends(authenticate)]):
        with connect() as db:
            authorize_locked(db, request, user, 'candidate')
            if not db.execute('SELECT id FROM applications WHERE id=%s AND candidate_id=%s FOR SHARE',
                              (application_id, user.id)).fetchone():
                raise HTTPException(status_code=404, detail='Application not found')
            feedback = db.execute('''SELECT assessment_event_id,source_digest,explanation,include_details
                FROM candidate_rubric_feedback WHERE application_id=%s AND recipient_id=%s FOR SHARE''',
                (application_id, user.id)).fetchone()
            if feedback is None:
                authorize_locked(db, request, user, 'candidate')
                return {'status': 'unavailable'}
            try:
                _, masked, digest, _ = _source(db, application_id)
            except HTTPException as error:
                if error.status_code not in (409, 422):
                    raise
                authorize_locked(db, request, user, 'candidate')
                return {'status': 'unavailable'}
            if feedback['source_digest'] != digest:
                authorize_locked(db, request, user, 'candidate')
                return {'status': 'unavailable'}
            review = current_review_record(db, application_id, feedback['assessment_event_id'], digest)
            if review is None:
                authorize_locked(db, request, user, 'candidate')
                return {'status': 'unavailable'}
            result = {'status': 'current',
                      'bounds': {'minimum': review['lower'], 'maximum': review['upper']},
                      'explanation': feedback['explanation'],
                      'notice': 'HR-reviewed assessment; scores do not verify qualifications or determine the hiring decision.'}
            if feedback['include_details']:
                shared_preview = candidate_preview(review)
                if shared_preview is not None:
                    result.update({key: shared_preview[key] for key in
                                   ('bounds', 'components', 'criteria', 'notice')})
                categories = []
                if review['version'] == 1:
                    for item in review['items']:
                        excerpt = None
                        if item.score is not None:
                            if item.end > len(masked) or not masked[item.start:item.end].strip():
                                authorize_locked(db, request, user, 'candidate')
                                return {'status': 'unavailable'}
                            excerpt = masked[item.start:item.end]
                        categories.append({'category': item.category, 'weight': WEIGHTS[item.category],
                                           'reviewer_score': item.score, 'evidence': excerpt})
                else:
                    criterion_labels = {criterion_ref(item): item['label'] for item in review['criteria']}
                    evidence_by_ref = {f"e-{item['id']}": item['excerpt'] for item in review['evidence']}
                    for component in review['result']['components']:
                        details = []
                        for claim in component['claims']:
                            details.append({'criterion': criterion_labels[claim['criterion_ref']],
                                'status': claim['status'],
                                'evidence': [evidence_by_ref[ref] for ref in claim['evidence_refs']]})
                        categories.append({'category': component['category'], 'weight': component['weight'],
                            'minimum_points': component['minimum_points'], 'maximum_points': component['maximum_points'],
                            'criteria': details})
                result['categories'] = categories
                result['notice'] = ('This is an HR-reviewed summary of available evidence, not verified ability or a hiring decision. '
                                    'Scores do not establish qualifications; an unknown score indicates insufficient evidence.')
            authorize_locked(db, request, user, 'candidate')
            return result

    @app.delete('/api/applications/{application_id}/candidate-feedback')
    def retract(application_id: int, request: Request, user: Annotated[User, Depends(authenticate)]):
        with connect() as db:
            authorize_locked(db, request, user, 'hr')
            if not db.execute('SELECT id FROM applications WHERE id=%s FOR UPDATE', (application_id,)).fetchone():
                raise HTTPException(status_code=404, detail='Application not found')
            removed = db.execute('DELETE FROM candidate_rubric_feedback WHERE application_id=%s RETURNING assessment_event_id',
                                 (application_id,)).fetchone()
            if removed:
                db.execute("INSERT INTO audit_events(application_id,actor_id,action,details) VALUES (%s,%s,'feedback_retracted',%s)",
                           (application_id,user.id,json.dumps({'assessment_event_id': removed['assessment_event_id']})))
                record_rubric_event(db, user.id, 'assessment_withdrawn', application_id=application_id,
                                    reference_id=removed['assessment_event_id'])
            authorize_locked(db, request, user, 'hr')
            return {'status': 'retracted' if removed else 'unavailable'}
