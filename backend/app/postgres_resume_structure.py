"""HR-only, extractive résumé sections for the synthetic PostgreSQL demo."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request

from app.auth import User
from app.postgres_resume_mask import masked_source
from app.resume_fields import MAX_SOURCE_CHARS, resume_fields_for_display
from app.resume_structure import extract_skill_candidates, structure_resume


def install_routes(app, connect, authenticate, authorize_locked):
    def source_for_hr(db, request, user, application_id):
        authorize_locked(db, request, user, 'hr')
        row = db.execute('SELECT id FROM applications WHERE id=%s FOR SHARE', (application_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail='Application not found')
        return masked_source(db, application_id)

    @app.get('/api/applications/{application_id}/resume/fields')
    def resume_fields(application_id: int, request: Request,
                      user: Annotated[User, Depends(authenticate)]):
        with connect() as db:
            source = source_for_hr(db, request, user, application_id)
            result = resume_fields_for_display(source['text'])
            authorize_locked(db, request, user, 'hr')
            return result

    @app.get('/api/applications/{application_id}/resume/structured')
    def structured_resume(application_id: int, request: Request,
                          user: Annotated[User, Depends(authenticate)]):
        with connect() as db:
            source = source_for_hr(db, request, user, application_id)
            if len(source['text']) > MAX_SOURCE_CHARS:
                raise HTTPException(status_code=422, detail='Redacted resume exceeds the structured extraction limit')
            result = structure_resume(source['text'])
            result['skill_candidates'] = extract_skill_candidates(source['text'], result)
            result['source_context'] = source['context_sha256']
            result['source_revision'] = source['source_revision']
            result['mask_revision'] = source['mask_revision']
            result['mask_review_status'] = source['status']
            authorize_locked(db, request, user, 'hr')
            return result
