"""Prepare isolated local HR apps for the assisted arm of the synthetic time pilot."""

import argparse
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from docx import Document

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data' / 'capstone_samples'
REVIEWERS = ('R1', 'R2')


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def _sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _case_records():
    raw_cvs = (DATA / 'cvs.json').read_bytes()
    raw_jobs = (DATA / 'jobs.json').read_bytes()
    profiles = json.loads(raw_cvs)['profiles']
    jobs = {job['id']: job for job in json.loads(raw_jobs)['jobs']}
    if len(profiles) != 30 or len({profile['id'] for profile in profiles}) != 30:
        raise ValueError('The capstone time pilot requires 30 distinct source profiles.')
    if any(profile['role_id'] not in jobs for profile in profiles):
        raise ValueError('A source profile refers to a missing role.')
    cases = [{'case_id': profile['id'], 'role': {key: jobs[profile['role_id']][key] for key in
              ('id', 'title', 'required_skills', 'preferred_skills', 'responsibilities')},
              'resume': profile['resume']} for profile in profiles]
    return cases, profiles, jobs, {'cvs': raw_cvs, 'jobs': raw_jobs}


def _load_study(directory: Path):
    directory = directory.resolve()
    manifest = json.loads((directory / 'manifest.json').read_text(encoding='utf-8'))
    stored_hash = manifest.pop('sha256', None)
    if stored_hash != _sha256(_canonical(manifest)):
        raise ValueError('Study manifest fingerprint is invalid; prepare a new study.')
    cases, profiles, jobs, sources = _case_records()
    if manifest.get('source_sha256') != {name: _sha256(raw) for name, raw in sources.items()}:
        raise ValueError('Study source files changed; prepare a new study.')
    if manifest.get('cases') != cases:
        raise ValueError('Study cases do not match the checked-in synthetic sources.')
    if manifest.get('schema_version') != 1:
        raise ValueError('Unsupported study manifest version.')
    case_by_id = {case['case_id']: case for case in cases}
    schedules = manifest.get('schedule')
    if not isinstance(schedules, dict):
        raise TypeError('Study schedule must be an object.')
    for reviewer in REVIEWERS:
        schedule = schedules.get(reviewer)
        if not isinstance(schedule, list) or len(schedule) != 30:
            raise ValueError(f'{reviewer} needs exactly 30 assigned trials.')
        ids = [trial.get('case_id') for trial in schedule]
        modes = [trial.get('condition') for trial in schedule]
        if len(set(ids)) != 30 or set(ids) != set(case_by_id):
            raise ValueError(f'{reviewer} assignments do not cover the frozen cases once each.')
        if modes.count('manual') != 15 or modes.count('assisted') != 15:
            raise ValueError(f'{reviewer} must have 15 trials per condition.')
        packet = json.loads((directory / f'{reviewer}-packet.json').read_text(encoding='utf-8'))
        expected = [trial | case_by_id[trial['case_id']] for trial in schedule]
        if packet.get('study_id') != manifest.get('study_id') or packet.get('reviewer') != reviewer:
            raise ValueError(f'{reviewer} packet does not match the study manifest.')
        if packet.get('trials') != expected:
            raise ValueError(f'{reviewer} packet assignments or source text changed.')
    return manifest, case_by_id, profiles, jobs


def _docx(text: str) -> bytes:
    document = Document()
    for line in text.splitlines() or [text]:
        document.add_paragraph(line)
    content = io.BytesIO()
    document.save(content)
    return content.getvalue()


def _seed_reviewer(output: Path, reviewer: str, schedule: list, cases: dict,
                   profiles: dict, jobs: dict) -> dict:
    database = output / f'{reviewer}-assisted-app.sqlite3'
    resume_dir = output / f'{reviewer}-resumes'
    if database.exists() or resume_dir.exists():
        raise FileExistsError(f'Output for {reviewer} already exists; choose a new directory.')
    resume_dir.mkdir()

    os.environ['TAWZEEF_ENABLE_GOOGLE'] = '0'
    os.environ['TAWZEEF_ENABLE_GROQ'] = '0'
    os.environ['TAWZEEF_AUTO_PROVISIONAL'] = '0'
    os.environ.pop('GROQ_API_KEY', None)
    sys.path.insert(0, str(ROOT / 'backend'))
    from fastapi.testclient import TestClient

    from app.main import create_app

    application = create_app(database_path=database, seed_demo=True)
    assisted_trials = [trial for trial in schedule if trial['condition'] == 'assisted']
    crosswalk = []
    with TestClient(application) as candidate, TestClient(application) as hr:
        candidate_login = candidate.post('/api/auth/login', json={
            'username': 'candidate', 'password': 'candidate-demo-only'})
        hr_login = hr.post('/api/auth/login', json={'username': 'hr', 'password': 'hr-demo-only'})
        if candidate_login.status_code != 200 or hr_login.status_code != 200:
            raise RuntimeError('Synthetic demo account initialization failed.')
        for job in jobs.values():
            response = hr.post('/api/jobs', json={
                'id': job['id'], 'title': job['title'], 'location': 'Synthetic local study',
                'required_skills': job['required_skills'], 'preferred_skills': job['preferred_skills'],
                'responsibilities': job['responsibilities'],
            })
            if response.status_code != 201:
                raise RuntimeError(f"Could not initialize synthetic job {job['id']} ({response.status_code}).")
        for trial in assisted_trials:
            case = cases[trial['case_id']]
            profile = profiles[trial['case_id']]
            filename = f"{trial['case_id']}.docx"
            content = _docx(case['resume'])
            (resume_dir / filename).write_bytes(content)
            response = candidate.post('/api/applications', params={
                'job_id': profile['role_id'], 'filename': filename,
            }, content=content,
            headers={'content-type': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'})
            if response.status_code != 201:
                raise RuntimeError(f"Application import failed for {trial['case_id']} ({response.status_code}).")
            crosswalk.append({'case_id': trial['case_id'], 'application_id': response.json()['id'],
                              'job_id': profile['role_id'], 'filename': filename})
        applications = hr.get('/api/applications')
        if applications.status_code != 200 or len(applications.json()) != 15:
            raise RuntimeError(f'{reviewer} HR workspace does not contain exactly 15 applications.')
    (output / f'{reviewer}-applications.json').write_text(
        json.dumps(crosswalk, ensure_ascii=False, indent=2), encoding='utf-8')
    return {'reviewer': reviewer, 'applications': len(crosswalk), 'database': database.name,
            'resume_directory': resume_dir.name}


def _write_study_materials(study: Path, output: Path, run_directory: Path):
    guide = ROOT / 'docs' / 'screening-time-study.md'
    shutil.copyfile(guide, output / 'STUDY-GUIDE.md')
    for reviewer, port in (('R1', 18002), ('R2', 18003)):
        share = output / f'share-with-{reviewer}'
        share.mkdir()
        for name in (f'{reviewer}-packet.json', f'{reviewer}-observations.csv'):
            shutil.copyfile(study / name, share / name)
        shutil.copyfile(output / f'{reviewer}-applications.json', share / f'{reviewer}-applications.json')
        shutil.copyfile(guide, share / 'STUDY-GUIDE.md')
        (share / 'README.txt').write_text(
            f'''TawzeefAI Synthetic Screening-Time Pilot — {reviewer}

Use only your assigned packet, observation sheet, and app. Do not open the other reviewer's folder or app.

Your isolated HR app is available on this computer at http://127.0.0.1:{port}/. Sign in with username hr and password hr-demo-only. It contains only your 15 assisted cases. Follow the order and condition labels in your packet. For manual cases, do not open the app; use the résumé text in your packet. For assisted cases, use the application ID mapping and review the app output rather than accepting it automatically.

Do not enter names, contact details, demographic data, real applicant information, or free-text rationale in the observation CSV. Do not modify case IDs, assignments, or trial order. Keep outcomes and timings private until both reviewers finish.

These are fictional development samples. This two-person pilot is not representative evidence, hiring-accuracy validation, a causal estimate, or proof of fairness. Participation requires reading STUDY-GUIDE.md and completing its consent and training steps. The app is loopback-only and is not reachable from other computers.
''', encoding='utf-8')
    quoted_output = run_directory.as_posix().replace("'", "''")
    (output / 'README.txt').write_text(
        f'''TawzeefAI Assisted Screening-Time Pilot Workspaces

This private output contains two independent SQLite HR workspaces with only the assigned assisted cases: R1 has 15 applications, and R2 has 15 applications. All records and DOCX résumés are generated from the bundled fictional development dataset. The time-study CSVs remain blank. No human judgments, consent, or timings are created by this command.

Keep this entire directory outside the public repository. Do not share the root with either reviewer: it contains both app databases and both assignments. Use share-with-R1 or share-with-R2 for reviewer materials. The applications JSON maps the packet's case IDs to app application IDs without exposing system scores.

To run R1, open a PowerShell terminal in the repository's backend directory and use:
$appDirectory = '{quoted_output}'
$env:TAWZEEF_DATABASE = Join-Path $appDirectory 'R1-assisted-app.sqlite3'
$env:TAWZEEF_DEMO = '1'
$env:TAWZEEF_ENABLE_GOOGLE = '0'
$env:TAWZEEF_ENABLE_GROQ = '0'
$env:TAWZEEF_AUTO_PROVISIONAL = '0'
Remove-Item Env:GROQ_API_KEY -ErrorAction SilentlyContinue
uv run --locked uvicorn app.main:app --host 127.0.0.1 --port 18002 --no-proxy-headers

Run R2 in a separate terminal, changing the database to R2-assisted-app.sqlite3 and the port to 18003. The two URLs are http://127.0.0.1:18002/ and http://127.0.0.1:18003/. Sign in with the public synthetic demo HR account hr / hr-demo-only. Stop each server with Ctrl+C.

This is only a synthetic two-reviewer pilot. Read STUDY-GUIDE.md before conducting it. No measured result can be claimed until reviewers complete their independently assigned tasks.
''', encoding='utf-8')


def prepare(study_directory: Path, output_directory: Path):
    study = study_directory.resolve()
    output = output_directory.resolve()
    if study == ROOT or study.is_relative_to(ROOT):
        raise ValueError('The study packet must be outside the repository.')
    if output == ROOT or output.is_relative_to(ROOT):
        raise ValueError('Study apps must be outside the repository.')
    if (output == study or output.is_relative_to(study) or study.is_relative_to(output)):
        raise ValueError('Keep study packets and app databases in separate directories.')
    if not output.parent.is_dir() or output.exists():
        raise ValueError('Choose a new output directory beneath an existing parent.')
    manifest, cases, source_profiles, jobs = _load_study(study)
    profiles = {profile['id']: profile for profile in source_profiles}
    with tempfile.TemporaryDirectory(prefix=f'.{output.name}.', dir=output.parent) as staging_name:
        staging = Path(staging_name)
        result = [_seed_reviewer(staging, reviewer, manifest['schedule'][reviewer],
                                 cases, profiles, jobs) for reviewer in REVIEWERS]
        _write_study_materials(study, staging, output)
        staging.replace(output)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--study-directory', type=Path, required=True)
    parser.add_argument('--output-directory', type=Path, required=True)
    args = parser.parse_args()
    try:
        result = prepare(args.study_directory, args.output_directory)
    except (ValueError, OSError, KeyError, TypeError, json.JSONDecodeError, RuntimeError) as exc:
        parser.exit(2, f'Study app preparation failed: {exc}\n')
    print(json.dumps({'output_directory': str(args.output_directory.resolve()),
                      'reviewer_apps': result}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
