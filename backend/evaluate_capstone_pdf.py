"""Check extraction, source retrieval, and printed-page citations from the sample handbook PDF."""

import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from app.document_text import extract_pdf_pages
from app.knowledge import answer_question

SAMPLES = Path(__file__).resolve().parent.parent / 'data' / 'capstone_samples'
HANDBOOK_PDF = SAMPLES / 'fictional_employee_handbook.pdf'


def evaluate() -> dict:
    handbook = json.loads((SAMPLES / 'handbook.json').read_text(encoding='utf-8'))
    questions = json.loads((SAMPLES / 'policy-qa.json').read_text(encoding='utf-8'))['cases']
    negatives = json.loads((SAMPLES / 'negative-qa.json').read_text(encoding='utf-8'))['cases']
    sections = handbook['sections']
    pages = extract_pdf_pages(HANDBOOK_PDF.name, HANDBOOK_PDF.read_bytes())
    if len(pages) != len(sections):
        raise ValueError('The sample PDF page count does not match its handbook sections.')

    documents = []
    for section, page in zip(sections, pages, strict=True):
        if page['page'] != section['logical_page']:
            raise ValueError(f"Physical page does not match logical mapping: {section['id']}")
        normalized_page_text = ' '.join(page['text'].split())
        for expected in (section['title'], section['title_ar'], section['text_en'], section['text_ar']):
            if ' '.join(expected.split()) not in normalized_page_text:
                raise ValueError(f"PDF text extraction lost expected section content: {section['id']}")
        documents.append({
            'id': section['id'],
            'title': f"{section['title']} {section['title_ar']}",
            'text': page['text'],
            'audience': section['audience'],
            'page': page['page'],
        })

    records = []
    denied = []
    with TemporaryDirectory(prefix='tawzeef-capstone-pdf-eval-') as temp:
        fixture_dir = Path(temp)
        (fixture_dir / 'policies.json').write_text(json.dumps({
            'documents': documents, 'hire_patterns': [],
        }, ensure_ascii=False), encoding='utf-8')
        (fixture_dir / 'jobs.json').write_text(json.dumps({'jobs': []}), encoding='utf-8')
        for case in questions:
            result = answer_question(case['question'], case['role'], fixture_dir=fixture_dir, enable_groq=False)
            expected = set(case['expected_section_ids'])
            sources = result.sources
            selected = next((source for source in sources if source.id in expected), None)
            expected_page = case['expected_logical_page']
            records.append({
                'id': case['id'],
                'language': case['language'],
                'mode': result.mode,
                'expected_section_ids': sorted(expected),
                'returned_section_ids': [source.id for source in sources],
                'returned_pages': [source.page for source in sources],
                'source_recall_at_3': any(source.id in expected for source in sources),
                'source_match_at_1': bool(sources and sources[0].id in expected),
                'expected_page_match': bool(selected and selected.page == expected_page),
            })

        all_section_ids = {section['id'] for section in sections}
        for case in negatives:
            result = answer_question(case['question'], case['role'], fixture_dir=fixture_dir, enable_groq=False)
            forbidden = set(case['forbidden_section_ids'])
            if not forbidden.issubset(all_section_ids):
                raise ValueError(f"Unknown forbidden section in {case['id']}")
            returned = {source.id for source in result.sources}
            denied.append({
                'id': case['id'],
                'mode': result.mode,
                'returned_section_ids': sorted(returned),
                'forbidden_returned': sorted(forbidden.intersection(returned)),
                'passed': result.mode == 'abstain' and not forbidden.intersection(returned),
            })

    by_language = {}
    for language in sorted({item['language'] for item in records}):
        group = [item for item in records if item['language'] == language]
        by_language[language] = {
            'total': len(group),
            'source_match_at_1': sum(item['source_match_at_1'] for item in group),
            'expected_page_match': sum(item['expected_page_match'] for item in group),
        }
    return {
        'disclaimer': 'Synthetic draft references; PDF extraction, source retrieval, and page mapping only. This is not answer correctness, fairness, or hiring accuracy.',
        'settings': {
            'pdf': HANDBOOK_PDF.name,
            'physical_pages': len(pages),
            'provider_calls': 0,
            'retrieval': 'lexical, maximum three sources',
            'labels': 'synthetic, not independently reviewed',
        },
        'summary': {
            'pdf_pages': len(pages),
            'supported_total': len(records),
            'source_recall_at_3': sum(item['source_recall_at_3'] for item in records),
            'source_match_at_1': sum(item['source_match_at_1'] for item in records),
            'expected_page_match': sum(item['expected_page_match'] for item in records),
            'negative_passed': sum(item['passed'] for item in denied),
            'negative_total': len(denied),
            'by_language': by_language,
            'result_modes': dict(Counter(item['mode'] for item in records)),
        },
        'retrieval': records,
        'negative_checks': denied,
    }


if __name__ == '__main__':
    print(json.dumps(evaluate(), ensure_ascii=False, indent=2))
