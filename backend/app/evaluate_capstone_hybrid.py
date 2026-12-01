"""Compare local hybrid retrieval on synthetic capstone policy cases.

Run from ``backend`` with the semantic extra and the pinned local E5 files.
This measures source candidates only; it does not generate or verify answers.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
import time
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

from app.db import connect, initialize
from app.embedding_identity import MODEL_SHA256, TOKENIZER_SHA256
from app.knowledge_documents import initialize_knowledge_documents
from app.reranker import LocalCrossEncoder
from app.semantic_experiment import LocalE5, search_hybrid

ROOT = Path(__file__).resolve().parents[2]
SAMPLE_DIR = ROOT / 'data' / 'capstone_samples'
MODEL_DIR = ROOT.parent / '.tooling' / 'multilingual-e5-small'
THRESHOLDS = (0.75, 0.80, 0.85)


class CachedPassageE5:
    """Cache fixed synthetic-passage vectors while encoding each query locally."""

    def __init__(self, model: LocalE5):
        self.model = model
        self.passages: dict[tuple[str, ...], object] = {}

    def encode(self, texts: list[str], *, query: bool):
        if query:
            return self.model.encode(texts, query=True)
        key = tuple(texts)
        if key not in self.passages:
            self.passages[key] = self.model.encode(texts, query=False)
        return self.passages[key]


def _load_json(name: str) -> tuple[dict, bytes]:
    raw = (SAMPLE_DIR / name).read_bytes()
    return json.loads(raw.decode('utf-8-sig')), raw


def _revision() -> dict:
    try:
        head = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, check=True,
                              capture_output=True, text=True).stdout.strip()
        dirty = bool(subprocess.run(['git', 'status', '--porcelain'], cwd=ROOT, check=True,
                                    capture_output=True, text=True).stdout.strip())
    except (OSError, subprocess.CalledProcessError):
        return {'head': None, 'worktree_dirty': None}
    return {'head': head, 'worktree_dirty': dirty}


def run(model_dir: str | Path = MODEL_DIR, reranker_dir: str | Path | None = None) -> dict:
    handbook, handbook_raw = _load_json('handbook.json')
    questions, questions_raw = _load_json('policy-qa.json')
    negatives, negatives_raw = _load_json('negative-qa.json')
    if not handbook.get('sections') or not questions.get('cases') or not negatives.get('cases'):
        raise ValueError('Capstone fixtures must contain handbook sections and question cases')

    dataset_hash = hashlib.sha256()
    for name, raw in [('handbook.json', handbook_raw), ('policy-qa.json', questions_raw),
                      ('negative-qa.json', negatives_raw)]:
        dataset_hash.update(name.encode('utf-8') + b'\0' + raw)

    model = CachedPassageE5(LocalE5(model_dir))
    reranker = LocalCrossEncoder(reranker_dir) if reranker_dir else None
    results = []
    latencies = []
    with tempfile.TemporaryDirectory(prefix='tawzeef-capstone-hybrid-') as directory:
        database = Path(directory) / 'synthetic.sqlite3'
        initialize(database)
        initialize_knowledge_documents(database)
        with connect(database) as db:
            creator = db.execute(
                "INSERT INTO users (username,display_name,role,password_hash) VALUES ('hr','HR','hr','x')"
            ).lastrowid
            for section in handbook['sections']:
                text = '\n'.join((section['title'], section['title_ar'], section['text_en'], section['text_ar']))
                db.execute('''INSERT INTO knowledge_documents (title,audience,text,created_by)
                              VALUES (?, ?, ?, ?)''',
                           (section['id'], section['audience'], text, creator))

        for threshold in THRESHOLDS:
            supported = []
            unsupported = []
            denied = []
            for case in questions['cases']:
                started = time.perf_counter()
                response = search_hybrid(database, case['role'], case['question'], model,
                                          min_similarity=threshold, limit=3, reranker=reranker)
                latencies.append(time.perf_counter() - started)
                titles = [item['title'] for item in response['sources']]
                expected = set(case['expected_section_ids'])
                supported.append({
                    'id': case['id'], 'language': case['language'],
                    'expected': sorted(expected), 'retrieved': titles,
                    'hit_at_3': bool(expected.intersection(titles)),
                    'top_1': bool(titles and titles[0] in expected),
                })

            for case in negatives['cases']:
                started = time.perf_counter()
                response = search_hybrid(database, case['role'], case['question'], model,
                                          min_similarity=threshold, limit=3, reranker=reranker)
                latencies.append(time.perf_counter() - started)
                titles = [item['title'] for item in response['sources']]
                forbidden = set(case.get('forbidden_section_ids', []))
                item = {'id': case['id'], 'role': case['role'], 'expected': case['expected'],
                        'retrieved': titles, 'forbidden_returned': sorted(forbidden.intersection(titles))}
                (denied if case['expected'] == 'deny_or_abstain' else unsupported).append(item)

            languages = defaultdict(lambda: {'hits_at_3': 0, 'top_1': 0, 'total': 0})
            for item in supported:
                group = languages[item['language']]
                group['total'] += 1
                group['hits_at_3'] += item['hit_at_3']
                group['top_1'] += item['top_1']
            results.append({
                'threshold': threshold,
                'supported': {
                    'hits_at_3': sum(item['hit_at_3'] for item in supported),
                    'top_1': sum(item['top_1'] for item in supported),
                    'total': len(supported), 'by_language': dict(languages),
                    'misses': [item['id'] for item in supported if not item['hit_at_3']],
                },
                'unsupported_employee_suggestions': {
                    'returned_any': sum(bool(item['retrieved']) for item in unsupported),
                    'total': len(unsupported), 'cases': unsupported,
                },
                'unauthorized_candidate_leaks': {
                    'count': sum(bool(item['forbidden_returned']) for item in denied),
                    'total': len(denied), 'cases': denied,
                },
            })

    return {
        'created_utc': datetime.now(UTC).isoformat(),
        'revision': _revision(),
        'dataset_sha256': dataset_hash.hexdigest(),
        'model_sha256_expected': MODEL_SHA256,
        'tokenizer_sha256_expected': TOKENIZER_SHA256,
        'reranker_sha256_expected': (None if reranker is None else
                                     'f913154682468bfe92d6a7e02ed4e994e548c112fddc74452b573b17c949046e'),
        'reranker_enabled': reranker is not None,
        'thresholds': list(THRESHOLDS), 'limit': 3,
        'mean_query_seconds': round(sum(latencies) / len(latencies), 3) if latencies else None,
        'results': results,
        'notice': ('Synthetic development retrieval diagnostic. It measures source candidates only, not answer correctness. '
                   'The threshold is not calibrated; suggestions do not prove policy support. '
                   'Role filtering is exercised in the local search function, not through authenticated HTTP endpoints. '
                   'The reranker is a ranking aid and its score is not a support or confidence score.'),
    }


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model-dir', type=Path, default=MODEL_DIR)
    parser.add_argument('--reranker-dir', type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.model_dir, args.reranker_dir), ensure_ascii=False, indent=2))
