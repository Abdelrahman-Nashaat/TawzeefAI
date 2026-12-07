"""Run browser-interface interaction checks under the Node DOM harness."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_postgres_hr_workflow_status_ui():
    node = shutil.which('node')
    if node is None:
        pytest.skip('Node.js is required for the PostgreSQL demo interaction harness')

    for source in (ROOT / 'frontend' / 'postgres-demo' / 'app.js', ROOT / 'frontend' / 'i18n.js'):
        subprocess.run([node, '--check', str(source)], cwd=ROOT, check=True, capture_output=True, text=True)
    subprocess.run([node, str(ROOT / 'backend' / 'tests' / 'test_postgres_demo_stepwise.js')],
                   cwd=ROOT, check=True, capture_output=True, text=True)
