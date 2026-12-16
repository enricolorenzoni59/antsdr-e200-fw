"""Fetch stage: local git revisions only; no vendor archive is used."""
import importlib.util
from pathlib import Path
import subprocess

import pytest

spec = importlib.util.spec_from_file_location(
    'release_fetch', Path(__file__).resolve().parents[2] / 'scripts/build/fetch-release.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def make_repo(tmp_path):
    repo = tmp_path / 'src'
    repo.mkdir()
    subprocess.run(['git', 'init', '-q', str(repo)], check=True)
    subprocess.run(['git', '-C', str(repo), 'config', 'user.email', 't@example.invalid'], check=True)
    subprocess.run(['git', '-C', str(repo), 'config', 'user.name', 't'], check=True)
    (repo / 'file').write_text('x\n')
    subprocess.run(['git', '-C', str(repo), 'add', 'file'], check=True)
    subprocess.run(['git', '-C', str(repo), 'commit', '-q', '-m', 'one'], check=True)
    commit = subprocess.check_output(['git', '-C', str(repo), 'rev-parse', 'HEAD'], text=True).strip()
    return repo, commit


def test_checkout_pins_the_commit_and_is_idempotent(tmp_path):
    repo, commit = make_repo(tmp_path)
    dest = tmp_path / 'dest'
    module.checkout(dest, str(repo), commit)
    assert (dest / 'file').read_text() == 'x\n'
    module.checkout(dest, str(repo), commit)


def test_wrong_commit_is_rejected(tmp_path):
    repo, _ = make_repo(tmp_path)
    dest = tmp_path / 'dest'
    with pytest.raises(Exception):
        module.checkout(dest, str(repo), '0' * 40)


def test_no_vendor_code_remains():
    text = Path(module.__file__).read_text()
    assert 'vendor-v039' not in text and 'system_top.bit' not in text
