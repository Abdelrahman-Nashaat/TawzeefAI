"""HR-only, bounded audit metadata for an application in the synthetic demo."""
import json
from hashlib import sha256
from typing import Annotated

from fastapi import Depends, HTTPException, Query, Request

from app.auth import User


def _summary(action: str, details: str) -> dict:
    """Expose only allowlisted, bounded fields from recruitment audit records."""
    try:
        data = json.loads(details)
    except (TypeError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    if action == 'decision':
        decision = data.get('decision')
        return {'decision': decision} if decision in ('advance', 'reject', 'hire') else {}
    if action != 'screened':
        return {}
    result = {}
    if data.get('method') == 'keyword_mentions_v1':
        result['method'] = 'keyword_mentions_v1'
    if data.get('evidence_status') in ('limited', 'insufficient'):
        result['evidence_status'] = data['evidence_status']
    for key in ('score', 'required_mentioned', 'required_total', 'preferred_mentioned', 'preferred_total'):
        value = data.get(key)
        maximum = 100 if key == 'score' else 10_000
        if type(value) is int and 0 <= value <= maximum:
            result[key] = value
    return result


def install_routes(app, connect, authenticate, authorize_locked):
    @app.get('/api/audit')
    def audit(request: Request, user: Annotated[User, Depends(authenticate)]):
        """Preserve the primary app's HR-only full audit export for compatibility."""
        with connect() as db:
            db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            authorize_locked(db, request, user, 'hr')
            rows = db.execute('''SELECT id,application_id,actor_id,action,details,created_at
                FROM audit_events ORDER BY id DESC''').fetchall()
            authorize_locked(db, request, user, 'hr')
            return [dict(row) for row in rows]

    @app.get('/api/audit/timeline')
    def audit_timeline(request: Request, user: Annotated[User, Depends(authenticate)],
                       limit: int = Query(default=20, ge=1, le=100),
                       before: int | None = Query(default=None, ge=1, le=9223372036854775807),
                       application_id: int | None = Query(default=None, ge=1),
                       job_id: str | None = Query(default=None, min_length=1, max_length=128),
                       action: str | None = Query(default=None, min_length=1, max_length=100)):
        """Read filtered recruitment audit metadata, never free-text details."""
        with connect() as db:
            db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
            authorize_locked(db, request, user, 'hr')
            rows = db.execute('''SELECT e.id,e.application_id,a.job_id,e.actor_id,e.action,
                    e.details,e.created_at
                FROM audit_events e JOIN applications a ON a.id=e.application_id
                WHERE (%s::bigint IS NULL OR e.id < %s)
                  AND (%s::bigint IS NULL OR e.application_id = %s)
                  AND (%s::text IS NULL OR a.job_id = %s)
                  AND (%s::text IS NULL OR e.action = %s)
                ORDER BY e.id DESC LIMIT %s''',
                (before, before, application_id, application_id, job_id, job_id,
                 action, action, limit + 1)).fetchall()
            more = len(rows) > limit
            events = [
                {key: row[key] for key in
                 ('id', 'application_id', 'job_id', 'actor_id', 'action', 'created_at')}
                | {'summary': _summary(row['action'], row['details'])}
                for row in rows[:limit]
            ]
            authorize_locked(db, request, user, 'hr')
            return {'events': events,
                    'next_before': rows[limit - 1]['id'] if more else None,
                    'notice': 'Recruitment audit events only. Free-text notes and résumé excerpts are excluded; '
                              'other audit categories have separate records.'}

    @app.get('/api/applications/{application_id}/screening-history')
    def screening_history(application_id: int, request: Request,
                          user: Annotated[User, Depends(authenticate)],
                          limit: int = Query(default=20, ge=1, le=100),
                          before: int | None = Query(default=None, ge=1, le=9223372036854775807)):
        """Return HR-only historical screens after verifying each stored snapshot."""
        with connect() as db:
            authorize_locked(db, request, user, 'hr')
            if not db.execute('SELECT id FROM applications WHERE id=%s FOR SHARE',
                              (application_id,)).fetchone():
                raise HTTPException(status_code=404, detail='Application not found')
            rows = db.execute('''SELECT a.id,a.actor_id,a.created_at,a.details,h.score_json
                FROM audit_events a LEFT JOIN screening_history h ON h.audit_event_id=a.id
                WHERE a.application_id=%s AND a.action='screened' AND (%s::bigint IS NULL OR a.id<%s)
                ORDER BY a.id DESC LIMIT %s''',
                (application_id, before, before, limit + 1)).fetchall()
            entries = []
            for row in rows[:limit]:
                status, result = 'legacy_unavailable', None
                if row['score_json'] is not None:
                    status = 'integrity_error'
                    try:
                        expected = json.loads(row['details'])['result_sha256']
                        decoded = json.loads(row['score_json'])
                        if (isinstance(decoded, dict) and isinstance(expected, str)
                                and sha256(row['score_json'].encode('utf-8')).hexdigest() == expected):
                            status, result = 'available', decoded
                    except (TypeError, ValueError, KeyError):
                        pass
                entries.append({'audit_event_id': row['id'], 'actor_id': row['actor_id'],
                                'created_at': row['created_at'], 'status': status, 'result': result})
            authorize_locked(db, request, user, 'hr')
            return {'entries': entries,
                    'next_before': rows[limit - 1]['id'] if len(rows) > limit else None,
                    'notice': 'Historical keyword screening results may contain partially redacted résumé excerpts. '
                              'They are not verified qualifications or hiring decisions.'}

    @app.get('/api/applications/{application_id}/audit')
    def application_audit(application_id: int, request: Request, user: Annotated[User, Depends(authenticate)],
                          before: int | None = Query(default=None, ge=1, le=9223372036854775807),
                          limit: int = Query(default=20, ge=1, le=100)):
        with connect() as db:
            authorize_locked(db, request, user, 'hr')
            if not db.execute('SELECT id FROM applications WHERE id=%s FOR SHARE', (application_id,)).fetchone():
                raise HTTPException(status_code=404, detail='Application not found')
            rows = db.execute('''SELECT id,actor_id,action,details,created_at FROM audit_events
                WHERE application_id=%s AND (%s::bigint IS NULL OR id<%s)
                ORDER BY id DESC LIMIT %s FOR SHARE''',
                (application_id, before, before, limit + 1)).fetchall()
            more = len(rows) > limit
            items = []
            for row in rows[:limit]:
                decision = None
                if row['action'] == 'decision':
                    try:
                        details = json.loads(row['details'])
                        value = details.get('decision') if isinstance(details, dict) else None
                        if value in ('advance', 'hire', 'reject'):
                            decision = value
                    except (TypeError, ValueError):
                        pass
                items.append({'id': row['id'], 'actor_id': row['actor_id'], 'action': row['action'],
                              'decision': decision, 'created_at': row['created_at']})
            authorize_locked(db, request, user, 'hr')
            return {'items': items, 'next_before': items[-1]['id'] if more else None,
                    'notice': 'Audit metadata only; event details and assessment contents are not displayed.'}
