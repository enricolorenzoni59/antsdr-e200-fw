import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/fpga/check-provenance.py"

ADDED_PATH = "projects/e200/system_top.v"


def run(root):
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(root)],
        capture_output=True,
        text=True,
    )


def manifest(*entries):
    return {"note": "test", "files": list(entries)}


def entry(path, license="GPL-3.0-or-later", origin="ours"):
    return {"path": path, "origin": origin, "license": license}


def make_tree(tmp_path, lock, patch, provenance=None):
    (tmp_path / "configs").mkdir()
    (tmp_path / "patches/fpga").mkdir(parents=True)
    (tmp_path / "configs/fpga.lock.json").write_text(json.dumps(lock))
    (tmp_path / "patches/fpga/0001-test.patch").write_text(patch)
    if provenance is None:
        provenance = manifest(entry(ADDED_PATH))
    (tmp_path / "configs/hdl-provenance.json").write_text(json.dumps(provenance))
    return tmp_path


NEW_FILE = """diff --git a/projects/e200/system_top.v b/projects/e200/system_top.v
new file mode 100644
--- /dev/null
+++ b/projects/e200/system_top.v
@@ -0,0 +1,2 @@
+{spdx}
+module system_top;
+"""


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


def test_missing_manifest_is_rejected(tmp_path):
    root = make_tree(
        tmp_path,
        {"patches": []},
        NEW_FILE.format(spdx="// SPDX-License-Identifier: GPL-3.0-or-later"),
    )
    (root / "configs/hdl-provenance.json").unlink()
    result = run(root)
    assert result.returncode == 1
    assert "missing manifest" in result.stderr


def test_adi_origin_is_accepted(tmp_path):
    provenance = manifest(
        entry(ADDED_PATH, license="ADIBSD", origin="adi:projects/pluto/system_top.v@" + "0" * 40)
    )
    root = make_tree(
        tmp_path,
        {"patches": []},
        NEW_FILE.format(spdx="// SPDX-License-Identifier: ADIBSD"),
        provenance,
    )
    result = run(root)
    assert result.returncode == 0, result.stderr


def test_missing_manifest_entry_is_rejected(tmp_path):
    root = make_tree(
        tmp_path,
        {"patches": []},
        NEW_FILE.format(spdx="// SPDX-License-Identifier: GPL-3.0-or-later"),
        manifest(),
    )
    result = run(root)
    assert result.returncode == 1
    assert f"missing entry for {ADDED_PATH}" in result.stderr


def test_stale_manifest_entry_is_rejected(tmp_path):
    provenance = manifest(entry(ADDED_PATH), entry("projects/e200/old_top.v"))
    root = make_tree(
        tmp_path,
        {"patches": []},
        NEW_FILE.format(spdx="// SPDX-License-Identifier: GPL-3.0-or-later"),
        provenance,
    )
    result = run(root)
    assert result.returncode == 1
    assert "projects/e200/old_top.v is not added by any patch" in result.stderr


def test_bad_manifest_license_is_rejected(tmp_path):
    provenance = manifest(entry(ADDED_PATH, license="Apache-2.0"))
    root = make_tree(
        tmp_path,
        {"patches": []},
        NEW_FILE.format(spdx="// SPDX-License-Identifier: GPL-3.0-or-later"),
        provenance,
    )
    result = run(root)
    assert result.returncode == 1
    assert "disallowed license" in result.stderr
