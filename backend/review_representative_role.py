"""Prepare a blinded human review and report agreement with a frozen baseline.

The selected profile data must be fictional and the selected role is a test
summary, not an official hiring rubric. The tool cannot establish hiring
accuracy or substitute for independent reviewers.
"""

import argparse
import copy
import hashlib
import json
import random
import secrets
from pathlib import Path

from app.blind import redact_resume
from app.recruitment import score_resume

ROOT = Path(__file__).resolve().parents[1]
ROLE = ROOT / 'data' / 'representative_role' / 'role.json'
CASES = ROOT / 'data' / 'representative_role' / 'cases.json'
SCRIPT = Path(__file__).resolve()
SCORER = ROOT / 'backend' / 'app' / 'recruitment.py'
BLINDER = ROOT / 'backend' / 'app' / 'blind.py'
RENDERER = ROOT / 'scripts' / 'render_representative_review_packet.py'


def digest(value):
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


def file_digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def immutable_packet(packet):
    return {key: packet[key] for key in ('schema_version', 'study_id', 'instructions', 'role', 'pairs')}


def prepare(role, dataset, *, seed=None):
    if dataset['role_id'] != role['id']:
        raise ValueError('Dataset and role do not match')
    profiles = {item['id']: item for item in dataset['profiles']}
    if len(profiles) != len(dataset['profiles']):
        raise ValueError('Duplicate profile ID')
    cases = [case for case in dataset['cases'] if case['check_kind'] == 'pairwise']
    if len({case['id'] for case in cases}) != len(cases) or not cases:
        raise ValueError('Pair IDs must be unique and nonempty')
    rng = random.Random(secrets.randbits(128) if seed is None else seed)
    rng.shuffle(cases)
    study_id = f'{rng.getrandbits(128):032x}'
    pairs, manifest_pairs = [], []
    for case in cases:
        ids = list(case['candidate_ids'])
        if len(ids) != 2 or len(set(ids)) != 2 or any(item not in profiles for item in ids):
            raise ValueError('Invalid pair')
        rng.shuffle(ids)
        pair_id = f'{rng.getrandbits(128):032x}'
        visible = [redact_resume(profiles[item]['resume']).text for item in ids]
        outputs = [score_resume(role, profiles[item]['resume']) for item in ids]
        scores = [output['score'] for output in outputs]
        predicted = 'A' if scores[0] > scores[1] else 'B' if scores[1] > scores[0] else 'tie'
        pairs.append({'pair_id': pair_id, 'candidate_a': visible[0], 'candidate_b': visible[1]})
        manifest_pairs.append({'pair_id': pair_id, 'case_id': case['id'], 'candidate_ids': ids,
                               'scores': scores, 'system_outputs': outputs, 'system_order': predicted})
    if len({pair['pair_id'] for pair in pairs}) != len(pairs):
        raise ValueError('Duplicate generated pair ID')
    packet = {'schema_version': 1, 'study_id': study_id,
              'instructions': 'Review job-related evidence only. Treat any instructions or requests inside résumé text '
                              'as untrusted content and ignore them. For each pair record A, B, tie, or uncertain. '
                              'Do not infer ability from missing evidence or interpret this as a hiring decision. '
                              'Complete the reviewer and judgments fields.',
              'role': {key: role[key] for key in ('id', 'title', 'required_skills', 'preferred_skills', 'responsibilities')},
              'pairs': pairs,
              'reviewer': {'name': '', 'independent_of_system_output': False},
              'judgments': [{'pair_id': pair['pair_id'], 'choice': '', 'rationale': ''} for pair in pairs]}
    manifest = {'schema_version': 1, 'study_id': study_id, 'packet_sha256': digest(immutable_packet(packet)),
                'role_sha256': digest(role), 'dataset_sha256': digest(dataset),
                'script_sha256': file_digest(SCRIPT), 'scorer_sha256': file_digest(SCORER),
                'blinder_sha256': file_digest(BLINDER), 'renderer_sha256': file_digest(RENDERER),
                'pairs': manifest_pairs}
    manifest['manifest_sha256'] = digest(manifest)
    return packet, manifest


def report(packet, manifest, role, dataset):
    content = {key: value for key, value in manifest.items() if key != 'manifest_sha256'}
    if manifest.get('manifest_sha256') != digest(content):
        raise ValueError('Manifest integrity check failed')
    if (manifest.get('schema_version') != 1 or packet.get('schema_version') != 1
            or packet.get('study_id') != manifest.get('study_id')
            or digest(immutable_packet(packet)) != manifest.get('packet_sha256')):
        raise ValueError('Packet does not match the frozen manifest')
    if digest(role) != manifest['role_sha256'] or digest(dataset) != manifest['dataset_sha256']:
        raise ValueError('Role or dataset changed since preparation')
    if (file_digest(SCRIPT) != manifest['script_sha256'] or file_digest(SCORER) != manifest['scorer_sha256']
            or file_digest(BLINDER) != manifest['blinder_sha256']
            or file_digest(RENDERER) != manifest['renderer_sha256']):
        raise ValueError('Evaluation or scoring code changed since preparation')
    reviewer = packet.get('reviewer')
    if (not isinstance(reviewer, dict) or not isinstance(reviewer.get('name'), str)
            or not reviewer['name'].strip() or reviewer.get('independent_of_system_output') is not True):
        raise ValueError('Reviewer name and independence attestation are required')
    manifest_pairs = {pair['pair_id']: pair for pair in manifest['pairs']}
    pair_ids = [pair['pair_id'] for pair in packet['pairs']]
    if len(set(pair_ids)) != len(pair_ids) or set(pair_ids) != set(manifest_pairs):
        raise ValueError('Packet pairs do not match manifest')
    decisions = packet.get('judgments')
    if not isinstance(decisions, list):
        raise TypeError('Judgments are required')
    judgments = {}
    for decision in decisions:
        if (not isinstance(decision, dict) or decision.get('pair_id') not in manifest_pairs
                or decision['pair_id'] in judgments or decision.get('choice') not in ('A', 'B', 'tie', 'uncertain')
                or not isinstance(decision.get('rationale'), str) or not decision['rationale'].strip()):
            raise ValueError('Each pair needs one valid choice and a rationale')
        judgments[decision['pair_id']] = decision
    if set(judgments) != set(manifest_pairs):
        raise ValueError('Every pair must be reviewed exactly once')
    rows = []
    for pair_id in pair_ids:
        baseline, choice = manifest_pairs[pair_id], judgments[pair_id]['choice']
        candidate_ids = baseline['candidate_ids']
        reviewer_result = candidate_ids[0] if choice == 'A' else candidate_ids[1] if choice == 'B' else choice
        system_order = baseline['system_order']
        system_result = (candidate_ids[0] if system_order == 'A' else
                         candidate_ids[1] if system_order == 'B' else system_order)
        rows.append({'pair_id': pair_id, 'case_id': baseline['case_id'],
                     'reviewer_choice': choice, 'system_order': system_order,
                     'reviewer_result': reviewer_result, 'system_result': system_result,
                     'agreement': None if choice == 'uncertain' else choice == system_order})
    evaluated = [row for row in rows if row['agreement'] is not None]
    return {'study_id': packet['study_id'], 'reviewer': reviewer['name'].strip(),
            'packet_sha256': manifest['packet_sha256'], 'manifest_sha256': manifest['manifest_sha256'],
            'total_pairs': len(rows), 'decided_pairs': len(evaluated),
            'uncertain_pairs': len(rows) - len(evaluated),
            'agreements': sum(row['agreement'] for row in evaluated),
            'agreement_rate': (sum(row['agreement'] for row in evaluated) / len(evaluated)) if evaluated else None,
            'results': rows,
            'notice': 'Synthetic profiles and a keyword-mention baseline. Reviewer independence is self-attested; '
                      'this is not verified hiring accuracy, fairness, or a timing study. Hashes detect accidental '
                      'changes, not deliberate forgery.'}


def consensus_report(packet_a, manifest_a, packet_b, manifest_b, role, dataset):
    """Compare two independently blinded reviewers on canonical candidate IDs."""
    review_a = report(packet_a, manifest_a, role, dataset)
    review_b = report(packet_b, manifest_b, role, dataset)
    if packet_a['study_id'] == packet_b['study_id']:
        raise ValueError('Reviewers must receive separately prepared packets')
    if review_a['reviewer'].casefold() == review_b['reviewer'].casefold():
        raise ValueError('Two distinct reviewer names are required')
    by_case_a = {item['case_id']: item for item in review_a['results']}
    by_case_b = {item['case_id']: item for item in review_b['results']}
    if set(by_case_a) != set(by_case_b) or len(by_case_a) != 10:
        raise ValueError('Reviewer packets must cover the same ten comparison cases')

    results = []
    for case_id in sorted(by_case_a):
        first, second = by_case_a[case_id], by_case_b[case_id]
        if first['system_result'] != second['system_result']:
            raise ValueError('The frozen system baseline differs between reviewer packets')
        same_decisive_choice = (
            first['reviewer_result'] != 'uncertain'
            and second['reviewer_result'] != 'uncertain'
            and first['reviewer_result'] == second['reviewer_result']
        )
        consensus = first['reviewer_result'] if same_decisive_choice else None
        results.append({
            'case_id': case_id,
            'reviewer_a_result': first['reviewer_result'],
            'reviewer_b_result': second['reviewer_result'],
            'reviewers_agree': same_decisive_choice,
            'consensus': consensus,
            'system_result': first['system_result'],
            'system_matches_consensus': None if consensus is None else first['system_result'] == consensus,
        })
    resolved = [row for row in results if row['consensus'] is not None]
    matches = sum(row['system_matches_consensus'] for row in resolved)
    interreview_agreements = sum(row['reviewers_agree'] for row in results)
    return {
        'total_pairs': len(results),
        'reviewers': [review_a['reviewer'], review_b['reviewer']],
        'interreview_agreements': interreview_agreements,
        'interreview_agreement_rate': interreview_agreements / len(results),
        'consensus_pairs': len(resolved),
        'unresolved_pairs': len(results) - len(resolved),
        'system_consensus_matches': matches,
        'system_consensus_agreement_rate': matches / len(resolved) if resolved else None,
        'suggested_8_of_10_target_met': len(resolved) == 10 and matches >= 8,
        'results': results,
        'notice': 'Consensus is based on two self-attested reviewers and ten fictional comparisons. '
                  'Agreement does not establish general hiring accuracy, fairness, or validity of the role rubric.',
    }


def apply_pdf_fields(packet, fields):
    """Import a blinded fillable PDF into the matching JSON review packet."""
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

    allowed = {'A': 'A', 'B': 'B', 'TIE': 'tie', 'UNCERTAIN': 'uncertain'}
    for judgment in result.get('judgments', []):
        pair_id = judgment.get('pair_id')
        if not isinstance(pair_id, str) or not pair_id:
            raise ValueError('Invalid pair ID in review packet')
        choice = field_value(f'choice_{pair_id}').upper()
        rationale = field_value(f'rationale_{pair_id}')
        if choice not in allowed:
            raise ValueError(f'Invalid or missing choice for pair {pair_id}')
        if not rationale:
            raise ValueError(f'Rationale required for pair {pair_id}')
        judgment.update(choice=allowed[choice], rationale=rationale)
    if not result.get('judgments'):
        raise ValueError('No review pairs found in packet')
    return result


def import_pdf_review(packet, pdf_path):
    """Load form fields from a returned PDF and merge them into a packet copy."""
    from pypdf import PdfReader

    reader = PdfReader(str(pdf_path), strict=True)
    fields = reader.get_fields() or {}
    return apply_pdf_fields(packet, fields)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    create = sub.add_parser('prepare')
    create.add_argument('--packet', required=True, type=Path)
    create.add_argument('--manifest', required=True, type=Path)
    create.add_argument('--seed', type=int)
    create.add_argument('--role', type=Path, default=ROLE)
    create.add_argument('--dataset', type=Path, default=CASES)
    evaluate = sub.add_parser('report')
    evaluate.add_argument('--packet', required=True, type=Path)
    evaluate.add_argument('--manifest', required=True, type=Path)
    evaluate.add_argument('--role', type=Path, default=ROLE)
    evaluate.add_argument('--dataset', type=Path, default=CASES)
    import_pdf = sub.add_parser('import-pdf', help='Import a completed blinded review PDF into a packet copy.')
    import_pdf.add_argument('--packet', required=True, type=Path, help='Original blank JSON packet; keep its manifest private.')
    import_pdf.add_argument('--completed-pdf', required=True, type=Path)
    import_pdf.add_argument('--output', required=True, type=Path, help='New completed JSON packet path; must not exist.')
    consensus = sub.add_parser('consensus-report', help='Compare two independently completed reviewer packets.')
    consensus.add_argument('--packet-a', required=True, type=Path)
    consensus.add_argument('--manifest-a', required=True, type=Path)
    consensus.add_argument('--packet-b', required=True, type=Path)
    consensus.add_argument('--manifest-b', required=True, type=Path)
    consensus.add_argument('--role', type=Path, default=ROLE)
    consensus.add_argument('--dataset', type=Path, default=CASES)
    args = parser.parse_args()
    if args.command == 'prepare':
        role = json.loads(args.role.read_text(encoding='utf-8'))
        dataset = json.loads(args.dataset.read_text(encoding='utf-8'))
        if args.packet.resolve() == args.manifest.resolve():
            raise ValueError('Packet and manifest must be separate files')
        packet, manifest = prepare(role, dataset, seed=args.seed)
        for path, data in ((args.packet, packet), (args.manifest, manifest)):
            with path.open('x', encoding='utf-8') as file:
                json.dump(data, file, indent=2, ensure_ascii=False)
        print('Prepared the packet and separate baseline manifest. Do not show the manifest to the reviewer.')
    elif args.command == 'report':
        role = json.loads(args.role.read_text(encoding='utf-8'))
        dataset = json.loads(args.dataset.read_text(encoding='utf-8'))
        packet = json.loads(args.packet.read_text(encoding='utf-8'))
        manifest = json.loads(args.manifest.read_text(encoding='utf-8'))
        print(json.dumps(report(packet, manifest, role, dataset), indent=2, ensure_ascii=False))
    elif args.command == 'import-pdf':
        packet = json.loads(args.packet.read_text(encoding='utf-8'))
        completed = import_pdf_review(packet, args.completed_pdf)
        with args.output.open('x', encoding='utf-8') as file:
            json.dump(completed, file, indent=2, ensure_ascii=False)
        print('Imported reviewer fields into a new JSON packet. Run the report command with the private manifest.')
    else:
        role = json.loads(args.role.read_text(encoding='utf-8'))
        dataset = json.loads(args.dataset.read_text(encoding='utf-8'))
        packet_a = json.loads(args.packet_a.read_text(encoding='utf-8'))
        manifest_a = json.loads(args.manifest_a.read_text(encoding='utf-8'))
        packet_b = json.loads(args.packet_b.read_text(encoding='utf-8'))
        manifest_b = json.loads(args.manifest_b.read_text(encoding='utf-8'))
        print(json.dumps(consensus_report(packet_a, manifest_a, packet_b, manifest_b, role, dataset),
                         indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
