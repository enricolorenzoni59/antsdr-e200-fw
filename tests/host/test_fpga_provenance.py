import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/fpga/check-provenance.py"


def run(root):
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(root)],
        capture_output=True,
        text=True,
    )


def make_tree(tmp_path, lock, patch):
    (tmp_path / "configs").mkdir()
    (tmp_path / "patches/fpga").mkdir(parents=True)
    (tmp_path / "configs/fpga.lock.json").write_text(json.dumps(lock))
    (tmp_path / "patches/fpga/0001-test.patch").write_text(patch)
    return tmp_path


NEW_FILE = """diff --git a/projects/e200/system_top.v b/projects/e200/system_top.v
new file mode 100644
--- /dev/null
+++ b/projects/e200/system_top.v
@@ -0,0 +1,2 @@
{spdx}
module system_top;
"""


def test_repository_is_clean():
    result = run(ROOT)
    assert result.returncode == 0, result.stderr


def test_missing_spdx_is_rejected(tmp_path):
    root = make_tree(tmp_path, {"patches": []}, NEW_FILE.format(spdx="// no license"))
    result = run(root)
    assert result.returncode == 1
    assert "no allowed SPDX" in result.stderr


def test_allowed_spdx_is_accepted(tmp_path):
    root = make_tree(
        tmp_path,
        {"patches": []},
        NEW_FILE.format(spdx="// SPDX-License-Identifier: GPL-3.0-or-later"),
    )
    result = run(root)
    assert result.returncode == 0, result.stderr


def test_vendor_patch_is_rejected(tmp_path):
    lock = {"patches": [{"url": "https://example/MicroPhase/antsdr-fw-patch/x.patch"}]}
    root = make_tree(
        tmp_path,
        lock,
        NEW_FILE.format(spdx="// SPDX-License-Identifier: GPL-3.0-or-later"),
    )
    result = run(root)
    assert result.returncode == 1
    assert "vendor patch" in result.stderr
