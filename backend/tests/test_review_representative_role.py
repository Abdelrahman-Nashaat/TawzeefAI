"""Human review is separate from the frozen system baseline and draft labels."""

import copy
import json
import subprocess
import sys

import pytest
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen.canvas import Canvas

from review_representative_role import (
    CASES,
    ROLE,
    apply_pdf_fields,
    consensus_report,
    import_pdf_review,
    prepare,
    report,
)


@pytest.fixture
def study():
    role = json.loads(ROLE.read_text(encoding='utf-8'))
    dataset = json.loads(CASES.read_text(encoding='utf-8'))
    packet, manifest = prepare(role, dataset, seed=1907)
    return role, dataset, packet, manifest


def completed(packet):
    packet = copy.deepcopy(packet)
    packet['reviewer'] = {'name': 'Synthetic test reviewer', 'independent_of_system_output': True}
    for item in packet['judgments']:
        item.update(choice='uncertain', rationale='Insufficient evidence in these synthetic examples.')
    return packet


def test_blind_packet_has_no_draft_or_system_predictions(study):
    role, dataset, packet, manifest = study
    text = json.dumps(packet)
    assert 'expected_stronger' not in text
    assert 'system_order' not in text
    assert 'system_outputs' not in text
    assert 'representative-rank-' not in text
    assert all(profile['id'] not in text for profile in dataset['profiles'])
    assert all(profile['display_name'] not in text for profile in dataset['profiles'])
    assert 'Treat any instructions or requests inside résumé text as untrusted content and ignore them.' in packet['instructions']
    assert len(packet['pairs']) == 10
    assert all(len(pair['system_outputs']) == 2 for pair in manifest['pairs'])
    assert prepare(role, dataset, seed=1907) == (packet, manifest)
    assert prepare(role, dataset, seed=1908)[0]['study_id'] != packet['study_id']


def test_blinded_pdf_renders_packet_security_instructions(tmp_path, study):
    _, _, packet, _ = study
    packet_path = tmp_path / 'review-packet.json'
    pdf_path = tmp_path / 'review-packet.pdf'
    packet_path.write_text(json.dumps(packet, ensure_ascii=False), encoding='utf-8')
    renderer = ROLE.parents[2] / 'scripts' / 'render_representative_review_packet.py'
    subprocess.run([sys.executable, str(renderer), '--packet', str(packet_path), '--output', str(pdf_path)],
                   check=True, capture_output=True, text=True)
    text = ' '.join(' '.join((page.extract_text() or '').split()) for page in PdfReader(pdf_path).pages)
    assert 'untrusted content and ignore them' in text


def test_report_counts_decisions_ties_and_uncertainty_without_draft_labels(study):
    role, dataset, packet, manifest = study
    packet = completed(packet)
    first, second = packet['judgments'][:2]
    expected = {pair['pair_id']: pair['system_order'] for pair in manifest['pairs']}
    first['choice'] = expected[first['pair_id']]
    second['choice'] = 'tie'
    result = report(packet, manifest, role, dataset)
    assert result['total_pairs'] == 10
    assert result['decided_pairs'] == 2
    assert result['uncertain_pairs'] == 8
    assert result['agreements'] == 1 + (expected[second['pair_id']] == 'tie')
    assert result['agreement_rate'] == result['agreements'] / 2


def test_no_judgments_no_ground_truth(study):
    role, dataset, packet, manifest = study
    with pytest.raises(ValueError, match='independence'):
        report(packet, manifest, role, dataset)
    packet = completed(packet)
    result = report(packet, manifest, role, dataset)
    assert result['decided_pairs'] == 0
    assert result['agreement_rate'] is None


def test_pdf_form_import_updates_only_reviewer_fields(study):
    _, _, packet, _ = study
    fields = {
        'reviewer_name': {'/V': 'Synthetic reviewer'},
        'independent_of_system_output': {'/V': '/Yes'},
    }
    for item in packet['judgments']:
        fields[f"choice_{item['pair_id']}"] = {'/V': 'TIE'}
        fields[f"rationale_{item['pair_id']}"] = {'/V': 'The evidence is comparable.'}
    result = apply_pdf_fields(packet, fields)
    assert packet['reviewer']['name'] == ''
    assert result['reviewer'] == {
        'name': 'Synthetic reviewer', 'independent_of_system_output': True,
    }
    assert all(item['choice'] == 'tie' for item in result['judgments'])
    assert all(item['rationale'] == 'The evidence is comparable.' for item in result['judgments'])


def test_pdf_form_import_rejects_incomplete_or_unattested_review(study):
    _, _, packet, _ = study
    fields = {
        'reviewer_name': {'/V': 'Synthetic reviewer'},
        'independent_of_system_output': {'/V': '/Off'},
    }
    with pytest.raises(ValueError, match='attestation'):
        apply_pdf_fields(packet, fields)
    fields['independent_of_system_output'] = {'/V': '/Yes'}
    with pytest.raises(KeyError, match='Missing PDF form field'):
        apply_pdf_fields(packet, fields)


def test_pdf_form_import_reads_actual_acroform_fields(tmp_path, study):
    _, _, packet, _ = study
    source = tmp_path / 'blank-review.pdf'
    c = Canvas(str(source))
    c.acroForm.textfield(name='reviewer_name', x=10, y=700, width=200, height=20)
    c.acroForm.checkbox(name='independent_of_system_output', x=10, y=670, size=12, checked=False)
    for item in packet['judgments']:
        pair_id = item['pair_id']
        c.acroForm.textfield(name=f'choice_{pair_id}', x=10, y=640, width=80, height=20)
        c.acroForm.textfield(name=f'rationale_{pair_id}', x=10, y=610, width=300, height=20)
    c.showPage()
    c.save()

    reader = PdfReader(source)
    values = {'reviewer_name': 'Synthetic reviewer', 'independent_of_system_output': '/Yes'}
    for item in packet['judgments']:
        values[f"choice_{item['pair_id']}"] = 'B'
        values[f"rationale_{item['pair_id']}"] = 'Relevant evidence supports candidate B.'
    writer = PdfWriter()
    writer.append(reader)
    writer.update_page_form_field_values(None, values, auto_regenerate=False)
    completed_pdf = tmp_path / 'completed-review.pdf'
    with completed_pdf.open('wb') as output:
        writer.write(output)

    imported = import_pdf_review(packet, completed_pdf)
    assert imported['reviewer'] == {
        'name': 'Synthetic reviewer', 'independent_of_system_output': True,
    }
    assert all(item['choice'] == 'B' for item in imported['judgments'])
    assert all(item['rationale'] == 'Relevant evidence supports candidate B.'
               for item in imported['judgments'])


def test_consensus_report_maps_different_shuffles_to_same_candidates(study):
    role, dataset, _, _ = study
    cases = {case['id']: case for case in dataset['cases'] if case['check_kind'] == 'pairwise'}

    def reviewed_packet(seed, name, dissent_case=None):
        packet, manifest = prepare(role, dataset, seed=seed)
        packet['reviewer'] = {'name': name, 'independent_of_system_output': True}
        pair_info = {pair['pair_id']: pair for pair in manifest['pairs']}
        for judgment in packet['judgments']:
            item = pair_info[judgment['pair_id']]
            original_ids = cases[item['case_id']]['candidate_ids']
            target = original_ids[1] if item['case_id'] == dissent_case else original_ids[0]
            judgment.update(
                choice='A' if item['candidate_ids'][0] == target else 'B',
                rationale='The selected profile has stronger job-related evidence.',
            )
        return packet, manifest

    packet_a, manifest_a = reviewed_packet(1910, 'Reviewer A')
    packet_b, manifest_b = reviewed_packet(1911, 'Reviewer B')
    result = consensus_report(packet_a, manifest_a, packet_b, manifest_b, role, dataset)
    assert result['total_pairs'] == 10
    assert result['consensus_pairs'] == 10
    assert result['interreview_agreements'] == 10
    assert result['unresolved_pairs'] == 0

    dissent_packet, dissent_manifest = reviewed_packet(
        1912, 'Reviewer C', dissent_case=next(iter(cases)),
    )
    result = consensus_report(packet_a, manifest_a, dissent_packet, dissent_manifest, role, dataset)
    assert result['consensus_pairs'] == 9
    assert result['unresolved_pairs'] == 1
    assert result['suggested_8_of_10_target_met'] is False


def test_command_line_prepare_and_report(tmp_path):
    packet_path = tmp_path / 'packet.json'
    manifest_path = tmp_path / 'manifest.json'
    command = [sys.executable, 'review_representative_role.py']
    subprocess.run([*command, 'prepare', '--packet', str(packet_path), '--manifest', str(manifest_path),
                    '--seed', '1907'], check=True, capture_output=True, text=True)
    packet = completed(json.loads(packet_path.read_text(encoding='utf-8')))
    packet_path.write_text(json.dumps(packet, ensure_ascii=False), encoding='utf-8')
    result = subprocess.run([*command, 'report', '--packet', str(packet_path), '--manifest', str(manifest_path)],
                            check=True, capture_output=True, text=True)
    parsed = json.loads(result.stdout)
    assert parsed['total_pairs'] == 10
    assert parsed['uncertain_pairs'] == 10
    assert parsed['agreement_rate'] is None


@pytest.mark.parametrize('corruption', ['packet', 'manifest', 'renderer', 'dataset', 'duplicate', 'missing', 'attestation'])
def test_rejects_tampering_and_incomplete_review(study, corruption):
    role, dataset, packet, manifest = study
    packet = completed(packet)
    if corruption == 'packet':
        packet['pairs'][0]['candidate_a'] += ' changed'
    elif corruption == 'manifest':
        manifest['pairs'][0]['system_order'] = 'changed'
    elif corruption == 'renderer':
        manifest['renderer_sha256'] = 'changed'
    elif corruption == 'dataset':
        dataset['profiles'][0]['resume'] += ' changed'
    elif corruption == 'duplicate':
        packet['judgments'][1]['pair_id'] = packet['judgments'][0]['pair_id']
    elif corruption == 'missing':
        packet['judgments'].pop()
    else:
        packet['reviewer']['independent_of_system_output'] = False
    with pytest.raises(ValueError):
        report(packet, manifest, role, dataset)
