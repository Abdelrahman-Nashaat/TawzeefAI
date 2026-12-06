"""HR-only exact normalized extracted-text comparison for the synthetic demo."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request

from app.auth import User
from app.recruitment import normalize


def install_routes(app, connect, authenticate, authorize_locked):
    @app.get('/api/applications/{application_id}/duplicates')
    def duplicate_applications(application_id: int, request: Request,
                               user: Annotated[User, Depends(authenticate)]):
        with connect() as db:
            db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            authorize_locked(db, request, user, 'hr')
            source = db.execute('SELECT resume_text FROM applications WHERE id=%s FOR SHARE',
                                (application_id,)).fetchone()
            if source is None:
                raise HTTPException(status_code=404, detail='Application not found')
            matches = []
            target = normalize(source['resume_text'] or '')
            scanned = 0
            scan_truncated = False
            if target:
                # Match the SQLite demo's NFKC, casefold, and whitespace
                # normalization while keeping the scan bounded and consistent.
                candidates = db.execute('''SELECT id AS application_id, candidate_id, job_id,
                        status, created_at, resume_text
                    FROM applications WHERE id<>%s ORDER BY id DESC LIMIT 2001''',
                    (application_id,)).fetchall()
                scanned = min(len(candidates), 2000)
                scan_truncated = len(candidates) > 2000
                for candidate in candidates[:2000]:
                    if normalize(candidate['resume_text'] or '') == target:
                        matches.append({key: candidate[key] for key in
                                        ('application_id', 'candidate_id', 'job_id', 'status', 'created_at')})
            authorize_locked(db, request, user, 'hr')
            return {'application_id': application_id, 'match_type': 'exact_normalized_text',
                    'matches': matches[:50], 'scanned': scanned,
                    'truncated': len(matches) > 50, 'scan_truncated': scan_truncated}
