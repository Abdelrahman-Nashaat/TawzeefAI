"""Human adjudication must remain separate from retrieval and service status."""

import copy
import json
import subprocess
import sys

import pytest
from pypdf import PdfReader, PdfWriter

from review_policy_answers import (
    DEFAULT_RUN,
    NAMES,
    SAMPLES,
    apply_pdf_fields,
    consensus_report,
    import_pdf_review,
    prepare,
    report,
)


@pytest.fixture
def study():
    run = json.loads(DEFAULT_RUN.read_text(encoding='utf-8'))
    inputs = {name: (SAMPLES / name).read_bytes() for name in NAMES}
    packet, manifest = prepare(run, inputs, seed=123)
    return run, inputs, packet, manifest


def completed(packet):
    result = copy.deepcopy(packet)
    result['reviewer'] = {'name': 'Synthetic reviewer', 'independent_of_system_output': True}
    for item in result['judgments']:
        item.update(verdict='uncertain', rationale='A synthetic test judgment.')
    return result


def test_packet_is_blind_but_contains_complete_source_and_role_context(study):
    _, _, packet, manifest = study
    text = json.dumps(packet, ensure_ascii=False)
    assert len(packet['cases']) == 34
    assert len(packet['sources']) == 15
    for hidden in ('draft_expected_answer', 'expected_ids', 'expected_source_returned',
                   'call_error', 'case_kind', 'human_correctness', 'cap-qa-'):
        assert hidden not in text
    assert all(source['text_en'] and source['text_ar'] and source['audience'] for source in packet['sources'])
    assert all('question' in case and 'answer' in case and 'role' in case for case in packet['cases'])
    assert len(manifest['cases']) == 34


def test_prepare_rejects_inconsistent_run_and_preserves_randomization(study):
    run, inputs, packet, manifest = study
    assert prepare(run, inputs, seed=123) == (packet, manifest)
    handbook_crlf = inputs['handbook.json'].replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')
    assert prepare(run, {**inputs, 'handbook.json': handbook_crlf}, seed=123) == (packet, manifest)
    assert prepare(run, inputs, seed=124)[0]['study_id'] != packet['study_id']
    altered = copy.deepcopy(run)
    altered['cases'][0]['expected_ids'] = ['db-doc-999-p1']
    with pytest.raises(ValueError, match='source mapping'):
        prepare(altered, inputs, seed=123)
    altered = copy.deepcopy(run)
    altered['cases'][0]['question'] = 'A different question'
    with pytest.raises(ValueError, match='question or role'):
        prepare(altered, inputs, seed=123)


def test_report_records_human_verdicts_and_separates_service_errors(study):
    run, inputs, packet, manifest = study
    packet = completed(packet)
    indexed = {item['review_id']: item for item in manifest['cases']}
    with_error = next(item for item in packet['judgments'] if indexed[item['review_id']]['call_error'])
    clean = next(item for item in packet['judgments'] if not indexed[item['review_id']]['call_error'])
    with_error['verdict'] = 'incorrect'
    clean['verdict'] = 'appropriate_abstention'
    result = report(packet, manifest, run, inputs)
    assert result['total_cases'] == 34
    assert result['verdict_counts'] == {'incorrect': 1, 'appropriate_abstention': 1, 'uncertain': 32}
    assert result['with_recorded_call_error']['incorrect'] == 1
    assert result['without_recorded_call_error']['appropriate_abstention'] == 1
    assert 'accuracy' not in result


@pytest.mark.parametrize('corruption', ['packet', 'source', 'manifest', 'run', 'dataset', 'duplicate', 'missing', 'attestation'])
def test_rejects_changes_and_incomplete_judgments(study, corruption):
    run, inputs, packet, manifest = study
    packet = completed(packet)
    if corruption == 'packet':
        packet['cases'][0]['answer'] += ' changed'
    elif corruption == 'source':
        packet['sources'][0]['text_en'] += ' changed'
    elif corruption == 'manifest':
        manifest['cases'][0]['call_error'] = not manifest['cases'][0]['call_error']
    elif corruption == 'run':
        run['cases'][0]['answer'] += ' changed'
    elif corruption == 'dataset':
        handbook = json.loads(inputs['handbook.json'])
        handbook['_test_change'] = True
        inputs['handbook.json'] = json.dumps(handbook, ensure_ascii=False).encode('utf-8')
    elif corruption == 'duplicate':
        packet['judgments'][1]['review_id'] = packet['judgments'][0]['review_id']
    elif corruption == 'missing':
        packet['judgments'].pop()
    else:
        packet['reviewer']['independent_of_system_output'] = False
    with pytest.raises(ValueError):
        report(packet, manifest, run, inputs)


def test_cli_does_not_invent_review(tmp_path):
    packet_path, manifest_path = tmp_path / 'packet.json', tmp_path / 'manifest.json'
    command = [sys.executable, 'review_policy_answers.py']
    subprocess.run([*command, 'prepare', '--packet', str(packet_path), '--manifest', str(manifest_path),
                    '--seed', '1'], check=True, capture_output=True, text=True)
    failed = subprocess.run([*command, 'report', '--packet', str(packet_path), '--manifest', str(manifest_path)],
                            check=False, capture_output=True, text=True)
    assert failed.returncode != 0
    packet = completed(json.loads(packet_path.read_text(encoding='utf-8')))
    packet_path.write_text(json.dumps(packet, ensure_ascii=False), encoding='utf-8')
    reviewed = subprocess.run([*command, 'report', '--packet', str(packet_path), '--manifest', str(manifest_path)],
                              check=True, capture_output=True, text=True)
    assert json.loads(reviewed.stdout)['verdict_counts'] == {'uncertain': 34}


def test_pdf_renderer_imports_blinded_answers_without_labels(tmp_path, study):
    _, _, packet, _ = study
    root = SAMPLES.parent.parent
    packet_path = tmp_path / 'policy-review.json'
    blank_pdf = tmp_path / 'policy-review.pdf'
    completed_pdf = tmp_path / 'policy-review-completed.pdf'
    packet_path.write_text(json.dumps(packet, ensure_ascii=False), encoding='utf-8')
    renderer = root / 'scripts' / 'render_policy_review_packet.py'
    subprocess.run([sys.executable, str(renderer), '--packet', str(packet_path), '--output', str(blank_pdf)],
                   check=True, capture_output=True, text=True)

    reader = PdfReader(blank_pdf)
    fields = reader.get_fields() or {}
    assert len(reader.pages) == 40
    assert len(fields) == 70
    assert all(str(field.get('/V', '')) in ('', '/Off') for field in fields.values())
    pdf_text = '\n'.join(page.extract_text() or '' for page in reader.pages)
    assert 'cap-qa-' not in pdf_text
    for hidden in ('expected_source_returned', 'call_error', 'provider mode', 'case_kind'):
        assert hidden not in pdf_text

    values = {'reviewer_name': 'Synthetic Reviewer', 'independent_of_system_output': '/Yes'}
    for item in packet['judgments']:
        values[f"verdict_{item['review_id']}"] = 'correct'
        values[f"rationale_{item['review_id']}"] = 'The answer is supported for this fictional role.'
    writer = PdfWriter()
    writer.append(reader)
    writer.update_page_form_field_values(None, values, auto_regenerate=False)
    with completed_pdf.open('wb') as output:
        writer.write(output)

    imported = import_pdf_review(packet, completed_pdf)
    assert packet['reviewer']['name'] == ''
    assert imported['reviewer'] == {
        'name': 'Synthetic Reviewer', 'independent_of_system_output': True,
    }
    assert all(item['verdict'] == 'correct' for item in imported['judgments'])
    assert all(item['rationale'] == 'The answer is supported for this fictional role.'
               for item in imported['judgments'])


def test_pdf_field_validation_requires_every_judgment_and_attestation(study):
    _, _, packet, _ = study
    fields = {
        'reviewer_name': {'/V': 'Synthetic Reviewer'},
        'independent_of_system_output': {'/V': '/Yes'},
    }
    for item in packet['judgments']:
        fields[f"verdict_{item['review_id']}"] = {'/V': 'appropriate abstention'}
        fields[f"rationale_{item['review_id']}"] = {'/V': 'The case has no eligible evidence.'}
    imported = apply_pdf_fields(packet, fields)
    assert all(item['verdict'] == 'appropriate_abstention' for item in imported['judgments'])
    fields['independent_of_system_output'] = {'/V': '/Off'}
    with pytest.raises(ValueError, match='attestation'):
        apply_pdf_fields(packet, fields)
    fields['independent_of_system_output'] = {'/V': '/Yes'}
    fields[f"verdict_{packet['judgments'][0]['review_id']}"] = {'/V': ''}
    with pytest.raises(ValueError, match='verdict'):
        apply_pdf_fields(packet, fields)


def test_two_reviewer_consensus_uses_canonical_cases_and_keeps_dissent_unresolved(study):
    run, inputs, _, _ = study

    def reviewed(seed, name, *, dissent=False):
        packet, manifest = prepare(run, inputs, seed=seed)
        packet['reviewer'] = {'name': name, 'independent_of_system_output': True}
        private = {item['review_id']: item for item in manifest['cases']}
        for judgment in packet['judgments']:
            case_id = private[judgment['review_id']]['case_id']
            verdict = 'correct'
            if case_id == 'cap-qa-02' and dissent:
                verdict = 'incorrect'
            if case_id == 'cap-qa-01' and name == 'Reviewer A':
                verdict = 'uncertain'
            if case_id == 'cap-qa-01' and name == 'Reviewer B':
                verdict = 'uncertain'
            judgment.update(verdict=verdict, rationale='A synthetic test rationale.')
        return packet, manifest

    packet_a, manifest_a = reviewed(7001, 'Reviewer A')
    packet_b, manifest_b = reviewed(7002, 'Reviewer B', dissent=True)
    result = consensus_report(packet_a, manifest_a, packet_b, manifest_b, run, inputs)
    assert result['total_cases'] == 34
    assert result['interreview_agreements'] == 33
    assert result['resolved_consensus_cases'] == 32
    assert result['unresolved_cases'] == 2
    assert result['consensus_verdict_counts'] == {'correct': 32}
    assert 'accuracy' not in result
