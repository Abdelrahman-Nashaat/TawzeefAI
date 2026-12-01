"""Run the capstone policy set through the PostgreSQL demo API.

Requires an operator-provisioned disposable pgvector database and the pinned
local E5 model. Only the synthetic capstone handbook and questions are loaded.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from app import rag_pg_demo_evaluation

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / 'data' / 'capstone_samples'
MODEL_DIR = ROOT.parent / '.tooling' / 'multilingual-e5-small'


def capstone_fixture() -> dict:
    handbook = json.loads((SAMPLES / 'handbook.json').read_text(encoding='utf-8'))
    policy = json.loads((SAMPLES / 'policy-qa.json').read_text(encoding='utf-8'))
    negative = json.loads((SAMPLES / 'negative-qa.json').read_text(encoding='utf-8'))
    sections = handbook['sections']
    pages = [''] * max(section['logical_page'] for section in sections)
    for section in sections:
        page = section['logical_page']
        if page < 1 or pages[page - 1]:
            raise ValueError('Capstone handbook pages must be unique positive integers')
        pages[page - 1] = '\n'.join((section['title'], section['title_ar'],
                                     section['text_en'], section['text_ar']))
    if any(not page for page in pages):
        raise ValueError('Capstone handbook page sequence must be complete')

    cases = []
    for item in policy['cases']:
        expected_ids = item['expected_section_ids']
        if len(expected_ids) != 1:
            raise ValueError(f"Expected exactly one source section for {item['id']}")
        section = next((row for row in sections if row['id'] == expected_ids[0]), None)
        if section is None:
            raise ValueError(f"Unknown expected section for {item['id']}")
        cases.append({
            'id': item['id'], 'role': item['role'], 'language': item['language'],
            'question': item['question'],
            'expected': {'title': 'Synthetic Capstone Handbook', 'page': section['logical_page']},
            'collection': 'handbook',
        })
    for item in negative['cases']:
        cases.append({
            'id': item['id'], 'role': item['role'], 'language': 'ar' if 'ar' in item['id'] else 'en',
            'question': item['question'], 'expected': None, 'collection': 'handbook',
        })

    return {
        'version': 'capstone-handbook-retrieval-v1',
        'documents': [{
            'title': 'Synthetic Capstone Handbook', 'pages': pages, 'active': True,
            'audience': 'staff', 'collection': 'handbook',
        }],
        'cases': cases,
    }


def run(dsn: str, model_dir: str | Path = MODEL_DIR) -> dict:
    if os.environ.get('TAWZEEF_TEST_POSTGRES') != '1':
        raise RuntimeError('Set TAWZEEF_TEST_POSTGRES=1 for a disposable database')
    fixture = capstone_fixture()
    raw = json.dumps(fixture, ensure_ascii=False, sort_keys=True).encode('utf-8')
    adapter_hash = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with tempfile.TemporaryDirectory(prefix='tawzeef-capstone-pg-eval-') as directory:
        fixture_path = Path(directory) / 'capstone-fixture.json'
        fixture_path.write_bytes(raw)
        with patch.object(rag_pg_demo_evaluation, 'DATASET', fixture_path):
            result = rag_pg_demo_evaluation.run(dsn, model_dir)
    result['adapter_sha256'] = adapter_hash
    result['dataset'] = fixture['version']
    result['notice'] = (
        'Synthetic retrieval diagnostic using the authenticated PostgreSQL demo API. '
        'Source matches do not establish answer correctness; labels are unreviewed; '
        'no Groq, email, calendar, or candidate data is used.'
    )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model-dir', type=Path, default=MODEL_DIR)
    args = parser.parse_args()
    dsn = os.environ.get('TAWZEEF_TEST_POSTGRES_DSN', '')
    if not dsn:
        raise RuntimeError('Set TAWZEEF_TEST_POSTGRES_DSN for a disposable pgvector database')
    print(json.dumps(run(dsn, args.model_dir), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
