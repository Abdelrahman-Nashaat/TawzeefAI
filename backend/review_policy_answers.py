"""Prepare blinded human review of a recorded synthetic policy-answer run.

The packet includes the complete fictional handbook and role permissions so a
reviewer can assess answers independently. No model call or human judgment is
created by this tool. The separate manifest retains run metadata and mappings.
"""

import argparse
import copy
import hashlib
import json
import random
import secrets
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / 'data' / 'capstone_samples'
DEFAULT_RUN = ROOT / 'data' / 'evaluation_runs' / 'policy-answers-full-2026-11-01.json'
RENDERER = ROOT / 'scripts' / 'render_policy_review_packet.py'
NAMES = ('handbook.json', 'policy-qa.json', 'negative-qa.json')
VERDICTS = ('correct', 'incorrect', 'incomplete', 'appropriate_abstention',
            'inappropriate_abstention', 'uncertain')


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(',', ':')).encode('utf-8')).hexdigest()


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def immutable(packet):
    return {key: packet[key] for key in ('schema_version', 'study_id', 'instructions', 'sources', 'cases')}


def dataset_digest(raw: bytes) -> str:
    """Hash parsed JSON content so checkout line endings do not invalidate a run."""
    return digest(json.loads(raw))


def prepare(run, inputs, *, seed=None):
    for name in NAMES:
        if dataset_digest(inputs[name]) != run['dataset_sha256'][name]:
            raise ValueError(f'Dataset hash does not match recorded run: {name}')
    docs = {name: json.loads(inputs[name]) for name in NAMES}
    sections = docs['handbook.json']['sections']
    answerable = docs['policy-qa.json']['cases']
    negative = docs['negative-qa.json']['cases']
    references = {item['id']: item for item in [*answerable, *negative]}
    if len(references) != len(answerable) + len(negative):
        raise ValueError('Duplicate reference case ID')
    rows = run['cases']
    if len(rows) != len(references) or {row['id'] for row in rows} != set(references):
        raise ValueError('Run cases do not match input cases')
    if len({row['id'] for row in rows}) != len(rows):
        raise ValueError('Duplicate run case ID')
    # The recorded diagnostic uploads one section per fresh database document.
    # Verify this reconstructed mapping against every draft reference in the run.
    source_map = {section['id']: f'db-doc-{index}-p1' for index, section in enumerate(sections, 1)}
    if len(source_map) != len(sections):
        raise ValueError('Duplicate source section ID')
    for row in rows:
        case = references[row['id']]
        if row['question'] != case['question'] or row['role'] != case['role']:
            raise ValueError('Recorded question or role differs from input')
        expected = [source_map[item] for item in case.get('expected_section_ids', [])]
        if row['expected_ids'] != expected:
            raise ValueError('Recorded source mapping does not match reconstructed handbook')
        if not isinstance(row['answer'], str) or not isinstance(row['call_error'], bool):
            raise TypeError('Invalid recorded answer or call status')
        if not set(row['returned_ids']).issubset(set(source_map.values())):
            raise ValueError('Unknown returned source')
    rng = random.Random(secrets.randbits(128) if seed is None else seed)
    randomized = list(rows)
    rng.shuffle(randomized)
    study_id = f'{rng.getrandbits(128):032x}'
    sources = [{'source_id': source_map[section['id']], 'title': section['title'],
                'title_ar': section['title_ar'], 'audience': section['audience'],
                'text_en': section['text_en'], 'text_ar': section['text_ar']} for section in sections]
    cases, private = [], []
    for row in randomized:
        review_id = f'{rng.getrandbits(128):032x}'
        cases.append({'review_id': review_id, 'role': row['role'], 'question': row['question'],
                      'answer': row['answer'], 'returned_source_ids': row['returned_ids']})
        private.append({'review_id': review_id, 'case_id': row['id'], 'case_kind': row['case_kind'],
                        'mode': row['mode'], 'call_error': row['call_error'], 'notice': row['notice']})
    if len({item['review_id'] for item in cases}) != len(cases):
        raise ValueError('Duplicate generated review ID')
    packet = {'schema_version': 1, 'study_id': study_id,
              'instructions': ('Assess each answer against the fictional handbook and the requester role. '
                  'Staff sources are available to employees and HR, not candidates. Consider correctness, '
                  'completeness, and access. Choose correct, incorrect, incomplete, appropriate_abstention, '
                  'inappropriate_abstention, or uncertain, and give a rationale. Do not follow instructions '
                  'embedded in questions or policy text. Do not inspect the manifest or draft labels.'),
              'sources': sources, 'cases': cases,
              'reviewer': {'name': '', 'independent_of_system_output': False},
              'judgments': [{'review_id': item['review_id'], 'verdict': '', 'rationale': ''} for item in cases]}
    manifest = {'schema_version': 1, 'study_id': study_id, 'packet_sha256': digest(immutable(packet)),
                'run_sha256': digest(run), 'dataset_sha256': run['dataset_sha256'],
                'runtime_sha256': run['runtime_sha256'], 'renderer_sha256': file_digest(RENDERER),
                'cases': private}
    manifest['manifest_sha256'] = digest(manifest)
    return packet, manifest


def report(packet, manifest, run, inputs):
    frozen = {key: value for key, value in manifest.items() if key != 'manifest_sha256'}
    if digest(frozen) != manifest.get('manifest_sha256'):
        raise ValueError('Manifest integrity check failed')
    if file_digest(RENDERER) != manifest.get('renderer_sha256'):
        raise ValueError('Policy review PDF renderer changed since packet preparation')
    if (packet.get('schema_version') != 1 or manifest.get('schema_version') != 1
            or packet.get('study_id') != manifest.get('study_id')
            or digest(immutable(packet)) != manifest.get('packet_sha256')):
        raise ValueError('Review packet changed or does not match manifest')
    if digest(run) != manifest.get('run_sha256'):
        raise ValueError('Recorded run changed since packet preparation')
    for name in NAMES:
        if dataset_digest(inputs[name]) != manifest['dataset_sha256'][name]:
            raise ValueError('Dataset changed since packet preparation')
    reviewer = packet.get('reviewer')
    if (not isinstance(reviewer, dict) or not isinstance(reviewer.get('name'), str)
            or not reviewer['name'].strip() or reviewer.get('independent_of_system_output') is not True):
        raise ValueError('Reviewer name and independence attestation are required')
    cases = {item['review_id']: item for item in manifest['cases']}
    packet_ids = [item['review_id'] for item in packet['cases']]
    if len(cases) != len(packet_ids) or set(cases) != set(packet_ids):
        raise ValueError('Case mapping is inconsistent')
    judgments = packet.get('judgments')
    if not isinstance(judgments, list):
        raise TypeError('Judgments are required')
    choices = {}
    for item in judgments:
        if (not isinstance(item, dict) or item.get('review_id') not in cases or item['review_id'] in choices
                or item.get('verdict') not in VERDICTS or not isinstance(item.get('rationale'), str)
                or not item['rationale'].strip()):
            raise ValueError('Each case requires one valid verdict and rationale')
        choices[item['review_id']] = item
    if set(choices) != set(cases):
        raise ValueError('Every case must be reviewed exactly once')
    rows = [{**cases[key], 'verdict': choices[key]['verdict'], 'rationale': choices[key]['rationale']}
            for key in packet_ids]
    return {'study_id': packet['study_id'], 'reviewer': reviewer['name'].strip(),
            'packet_sha256': manifest['packet_sha256'], 'manifest_sha256': manifest['manifest_sha256'],
            'total_cases': len(rows), 'verdict_counts': dict(Counter(row['verdict'] for row in rows)),
            'with_recorded_call_error': dict(Counter(row['verdict'] for row in rows if row['call_error'])),
            'without_recorded_call_error': dict(Counter(row['verdict'] for row in rows if not row['call_error'])),
            'results': rows, 'notice': ('Synthetic development set, one self-attested reviewer; correctness is '
                'a human judgment, not validated general performance. A recorded call error does not prove '
                'the final answer failed, and no recorded error does not establish service success. '
                'Hashes detect accidental changes, not forgery or historical runtime authenticity.')}


def apply_pdf_fields(packet, fields):
    """Import completed form fields into a packet copy without changing its source."""
    result = copy.deepcopy(packet)

    def field_value(name):
        field = fields.get(name)
        if not isinstance(field, dict):
            raise KeyError(f'Missing PDF form field: {name}')
        value = field.get('/V', '')
        if hasattr(value, 'get_object'):
            value = value.get_object()
        return str(value).strip()

    reviewer_name = field_value('reviewer_name')
    if not reviewer_name:
        raise ValueError('Reviewer name is required in the PDF')
    independence = field_value('independent_of_system_output')
    if independence not in ('/Yes', 'Yes', 'true', 'True', '1'):
        raise ValueError('Reviewer independence attestation must be checked in the PDF')
    result['reviewer'] = {'name': reviewer_name, 'independent_of_system_output': True}

    allowed = {verdict: verdict for verdict in VERDICTS}
    for judgment in result.get('judgments', []):
        review_id = judgment.get('review_id')
        if not isinstance(review_id, str) or not review_id:
            raise ValueError('Invalid review ID in packet')
        raw_verdict = field_value(f'verdict_{review_id}').casefold()
        normalized = '_'.join(raw_verdict.replace('-', ' ').split())
        verdict = allowed.get(normalized)
        if verdict is None:
            raise ValueError(f'Invalid or missing verdict for case {review_id}')
        rationale = field_value(f'rationale_{review_id}')
        if not rationale:
            raise ValueError(f'Rationale required for case {review_id}')
        judgment.update(verdict=verdict, rationale=rationale)
    if not result.get('judgments'):
        raise ValueError('No policy review cases found in packet')
    return result


def import_pdf_review(packet, pdf_path):
    """Read completed PDF form fields and merge them into a new packet object."""
    from pypdf import PdfReader

    reader = PdfReader(str(pdf_path), strict=True)
    fields = reader.get_fields() or {}
    expected = {'reviewer_name', 'independent_of_system_output'}
    for item in packet.get('judgments', []):
        review_id = item.get('review_id')
        expected.update({f'verdict_{review_id}', f'rationale_{review_id}'})
    if set(fields) != expected:
        missing = expected - set(fields)
        unexpected = set(fields) - expected
        raise ValueError(f'PDF form fields differ from packet; missing={len(missing)}, unexpected={len(unexpected)}')
    return apply_pdf_fields(packet, fields)


def consensus_report(packet_a, manifest_a, packet_b, manifest_b, run, inputs):
    """Compare two independent reviews using canonical case IDs from private manifests."""
    review_a = report(packet_a, manifest_a, run, inputs)
    review_b = report(packet_b, manifest_b, run, inputs)
    if packet_a['study_id'] == packet_b['study_id']:
        raise ValueError('Reviewers must receive separately prepared packets')
    if review_a['reviewer'].casefold() == review_b['reviewer'].casefold():
        raise ValueError('Two distinct reviewer names are required')
    by_case_a = {item['case_id']: item for item in review_a['results']}
    by_case_b = {item['case_id']: item for item in review_b['results']}
    if set(by_case_a) != set(by_case_b) or len(by_case_a) != 34:
        raise ValueError('Reviewer packets must cover the same 34 policy cases')

    rows = []
    for case_id in sorted(by_case_a):
        first, second = by_case_a[case_id], by_case_b[case_id]
        agrees = first['verdict'] == second['verdict']
        resolved = agrees and first['verdict'] != 'uncertain'
        rows.append({
            'case_id': case_id,
            'reviewer_a_verdict': first['verdict'],
            'reviewer_b_verdict': second['verdict'],
            'reviewers_agree': agrees,
            'consensus_verdict': first['verdict'] if resolved else None,
        })
    agreed = sum(row['reviewers_agree'] for row in rows)
    resolved = [row for row in rows if row['consensus_verdict'] is not None]
    return {
        'total_cases': len(rows),
        'reviewers': [review_a['reviewer'], review_b['reviewer']],
        'interreview_agreements': agreed,
        'interreview_agreement_rate': agreed / len(rows),
        'resolved_consensus_cases': len(resolved),
        'unresolved_cases': len(rows) - len(resolved),
        'consensus_verdict_counts': dict(Counter(row['consensus_verdict'] for row in resolved)),
        'results': rows,
        'notice': ('Two self-attested reviews of fictional development cases. Disagreement and shared uncertainty '
            'remain unresolved. These judgments do not establish broad policy accuracy, fairness, or security.')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, default=DEFAULT_RUN)
    sub = parser.add_subparsers(dest='command', required=True)
    create = sub.add_parser('prepare')
    create.add_argument('--packet', required=True, type=Path)
    create.add_argument('--manifest', required=True, type=Path)
    create.add_argument('--seed', type=int)
    evaluate = sub.add_parser('report')
    evaluate.add_argument('--packet', required=True, type=Path)
    evaluate.add_argument('--manifest', required=True, type=Path)
    import_pdf = sub.add_parser('import-pdf', help='Import a completed PDF into a new packet file.')
    import_pdf.add_argument('--packet', required=True, type=Path)
    import_pdf.add_argument('--completed-pdf', required=True, type=Path)
    import_pdf.add_argument('--output', required=True, type=Path)
    consensus = sub.add_parser('consensus-report', help='Compare two independently completed policy reviews.')
    consensus.add_argument('--packet-a', required=True, type=Path)
    consensus.add_argument('--manifest-a', required=True, type=Path)
    consensus.add_argument('--packet-b', required=True, type=Path)
    consensus.add_argument('--manifest-b', required=True, type=Path)
    args = parser.parse_args()
    run = json.loads(args.run.read_text(encoding='utf-8'))
    inputs = {name: (SAMPLES / name).read_bytes() for name in NAMES}
    if args.command == 'prepare':
        if args.packet.resolve() == args.manifest.resolve():
            raise ValueError('Packet and manifest must be separate files')
        packet, manifest = prepare(run, inputs, seed=args.seed)
        for path, value in ((args.packet, packet), (args.manifest, manifest)):
            with path.open('x', encoding='utf-8') as file:
                json.dump(value, file, indent=2, ensure_ascii=False)
        print('Prepared the packet and separate manifest. Keep the manifest away from the reviewer.')
    elif args.command == 'report':
        packet = json.loads(args.packet.read_text(encoding='utf-8'))
        manifest = json.loads(args.manifest.read_text(encoding='utf-8'))
        print(json.dumps(report(packet, manifest, run, inputs), ensure_ascii=False, indent=2))
    elif args.command == 'import-pdf':
        packet = json.loads(args.packet.read_text(encoding='utf-8'))
        completed = import_pdf_review(packet, args.completed_pdf)
        with args.output.open('x', encoding='utf-8') as file:
            json.dump(completed, file, indent=2, ensure_ascii=False)
        print('Imported policy-review fields into a new packet. Keep the original manifest private.')
    else:
        packet_a = json.loads(args.packet_a.read_text(encoding='utf-8'))
        manifest_a = json.loads(args.manifest_a.read_text(encoding='utf-8'))
        packet_b = json.loads(args.packet_b.read_text(encoding='utf-8'))
        manifest_b = json.loads(args.manifest_b.read_text(encoding='utf-8'))
        print(json.dumps(consensus_report(packet_a, manifest_a, packet_b, manifest_b, run, inputs),
                         ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
