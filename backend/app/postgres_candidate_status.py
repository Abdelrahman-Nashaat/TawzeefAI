"""Owner-visible candidate stage from PostgreSQL recruitment records."""

from fastapi import HTTPException


def candidate_stage(db, application_id: int, candidate_id: int) -> dict:
    application = db.execute('''SELECT status,score_json FROM applications
        WHERE id=%s AND candidate_id=%s FOR SHARE''', (application_id, candidate_id)).fetchone()
    if application is None:
        raise HTTPException(status_code=404, detail='Application not found')

    status = application['status']
    if status in ('hired', 'offered'):
        offer = db.execute('''SELECT 1 FROM job_offers WHERE application_id=%s AND recipient_id=%s
            AND (status='accepted' OR (status='presented' AND %s='offered')) LIMIT 1''',
            (application_id, candidate_id, status)).fetchone()
        stage = status if offer else 'unavailable'
    elif status in ('rejected', 'withdrawn'):
        stage = status
    else:
        interview = db.execute('''SELECT completed FROM interviews WHERE application_id=%s
            AND candidate_id=%s AND status='scheduled' ORDER BY id DESC LIMIT 1''',
            (application_id, candidate_id)).fetchone()
        if interview:
            stage = 'interviewed' if interview['completed'] else 'interview_scheduled'
        elif status == 'advanced':
            stage = 'shortlisted'
        elif application['score_json'] is not None:
            stage = 'screened'
        else:
            stage = 'applied'
    return {'application_id': application_id, 'stage': stage}


def candidate_stage_label(stage: str) -> str:
    return {
        'applied': 'submitted for HR review',
        'screened': 'screening completed',
        'shortlisted': 'moved to the next stage',
        'interview_scheduled': 'interview scheduled',
        'interviewed': 'interview completed',
        'offered': 'offer available',
        'hired': 'hired',
        'rejected': 'closed by HR',
        'withdrawn': 'withdrawn',
        'unavailable': 'not currently available',
    }.get(stage, 'not currently available')
