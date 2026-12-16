"""Patch-series application for pinned upstream component checkouts."""
import importlib.util
from pathlib import Path
import subprocess

import pytest

spec = importlib.util.spec_from_file_location(
    'fetch_edge', Path(__file__).resolve().parents[2] / 'scripts/build/fetch-edge.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

PATCH1 = """diff --git a/new.txt b/new.txt
new file mode 100644
--- /dev/null
+++ b/new.txt
@@ -0,0 +1,2 @@
+one
+two
"""
PATCH2 = """--- a/new.txt
+++ b/new.txt
@@ -1,2 +1,1 @@
 one
-two
"""


def make_repo(tmp_path):
    repo = tmp_path / 'repo'
    repo.mkdir()
    subprocess.run(['git', 'init', '-q', str(repo)], check=True)
    subprocess.run(['git', '-C', str(repo), 'config', 'user.email', 't@example.invalid'], check=True)
    subprocess.run(['git', '-C', str(repo), 'config', 'user.name', 't'], check=True)
    (repo / 'base').write_text('base\n')
    subprocess.run(['git', '-C', str(repo), 'add', 'base'], check=True)
    subprocess.run(['git', '-C', str(repo), 'commit', '-q', '-m', 'base'], check=True)
    p1, p2 = tmp_path / 'p1.patch', tmp_path / 'p2.patch'
    p1.write_text(PATCH1)
    p2.write_text(PATCH2)
    return repo, [p1, p2]


def test_series_creating_then_editing_a_file_applies_and_is_idempotent(tmp_path):
    repo, patches = make_repo(tmp_path)
    module.apply_series(repo, patches)
    assert (repo / 'new.txt').read_text() == 'one\n'
    module.apply_series(repo, patches)
    assert (repo / 'new.txt').read_text() == 'one\n'


def test_mixed_dirty_tree_is_rejected(tmp_path):
    repo, patches = make_repo(tmp_path)
    (repo / 'base').write_text('unexpected\n')
    with pytest.raises(SystemExit, match='Patch state differs'):
        module.apply_series(repo, patches)
    assert (repo / 'base').read_text() == 'unexpected\n'


def test_untracked_target_is_not_overwritten(tmp_path):
    repo, patches = make_repo(tmp_path)
    (repo / 'new.txt').write_text('unexpected\n')
    with pytest.raises(SystemExit, match='does not apply'):
        module.apply_series(repo, patches)
    assert (repo / 'new.txt').read_text() == 'unexpected\n'
