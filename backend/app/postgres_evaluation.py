"""Expose the recorded synthetic retrieval diagnostic to HR."""
import json
from pathlib import Path
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from app.auth import User

REPORT = Path(__file__).resolve().parents[2] / 'docs' / 'rag-pg-demo-evaluation-results-v2.json'
FIELDS = ('answerable_cases', 'expected_in_excerpts', 'unsupported_cases', 'unsupported_abstentions',
          'unsupported_with_suggestions', 'authorization_violations', 'filter_violations',
          'citation_violations', 'http_errors')


def _recorded_report():
    try:
        data = json.loads(REPORT.read_text(encoding='utf-8'))
        groups = {}
        for mode in ('lexical', 'hybrid'):
            source = data['summary'][mode]
            groups[mode] = {name: source[name] for name in FIELDS}
            if any(type(value) is not int or value < 0 for value in groups[mode].values()):
                raise ValueError('Invalid diagnostic count')
            if (source['expected_in_excerpts'] > source['answerable_cases'] or
                    source['unsupported_abstentions'] > source['unsupported_cases'] or
                    source['unsupported_with_suggestions'] > source['unsupported_cases']):
                raise ValueError('Inconsistent diagnostic count')
        created = data['created_utc']
        if (not isinstance(created, str) or len(created) > 64 or
                not isinstance(data['dataset'], str) or not 0 < len(data['dataset']) <= 200):
            raise ValueError('Invalid diagnostic date')
        return {'created_utc': created, 'dataset': data['dataset'], 'summary': groups,
                'notice': ('Historical synthetic development diagnostic on an earlier revision; '
                           'not a held-out benchmark, generated-answer accuracy, or a current evaluation.')}
    except (OSError, KeyError, TypeError, ValueError):
        raise HTTPException(status_code=503, detail='Recorded evaluation is unavailable') from None


def install_routes(app, connect, authenticate, authorize_locked):
    @app.get('/api/hr/evaluations/retrieval-recorded')
    def evaluation(request: Request, user: Annotated[User, Depends(authenticate)]):
        with connect() as db:
            authorize_locked(db, request, user, 'hr')
            report = _recorded_report()
            authorize_locked(db, request, user, 'hr')
            return report
