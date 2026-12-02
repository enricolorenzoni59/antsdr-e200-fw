"""Offline checks for the automated upstream bump helper."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('upstream_bump', ROOT / 'scripts/ci/upstream_bump.py')
bump = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bump)


def test_lock_names_the_adi_release_branch():
    kernel = json.loads((ROOT / 'configs/modernization.lock.json').read_text())['kernel']
    assert kernel['adi_branch'].startswith('xlnx/release/')
    edge = json.loads((ROOT / 'configs/edge.lock.json').read_text())
    assert edge['components']['linux']['commit'] == kernel['adi_base_commit']


def test_libiio_pins_agree_across_files():
    commit = json.loads((ROOT / 'configs/modernization.lock.json').read_text())['libiio']['commit']
    assert f'LIBIIO_VERSION = {commit}' in bump.LIBIIO_MK.read_text()
    assert f'libiio-{commit}.tar.gz' in bump.LIBIIO_HASH.read_text()
    for path in bump.LIBIIO_PIN_FILES:
        assert commit in path.read_text(), path


def test_render_lists_notes_packages_commits_and_checks():
    summary = {'component': 'buildroot', 'current': '2026.08.2', 'latest': '2026.11',
               'notes': ['New feature release'], 'packages': {'zstd': ['1.5.7', '1.6.0']},
               'commits': ['one change']}
    body = bump.render(summary, ['host checks dispatched'])
    assert '`2026.08.2` → `2026.11`' in body
    assert '| zstd | `1.5.7` | `1.6.0` |' in body
    assert '- one change' in body and '- host checks dispatched' in body
    assert '- [ ] Hardware validation' in body


def test_replace_once_refuses_ambiguous_edits(tmp_path):
    path = tmp_path / 'file'
    path.write_text('a a')
    try:
        bump.replace_once(path, 'a', 'b')
    except SystemExit:
        pass
    else:
        raise AssertionError('ambiguous replacement accepted')
