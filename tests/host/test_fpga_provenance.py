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


ADI_COMMIT = "0" * 40
ADI_MANIFEST = {"commit": ADI_COMMIT, "files": {"library/axi_test.v": "ADIBSD"}}


def make_tree(tmp_path, lock, patch, provenance=None, adi=None):
    (tmp_path / "configs").mkdir()
    (tmp_path / "patches/fpga").mkdir(parents=True)
    lock = dict(lock)
    lock.setdefault("hdl", {"commit": ADI_COMMIT})
    (tmp_path / "configs/fpga.lock.json").write_text(json.dumps(lock))
    (tmp_path / "patches/fpga/0001-test.patch").write_text(patch)
    if provenance is None:
        provenance = manifest(entry(ADDED_PATH))
    (tmp_path / "configs/hdl-provenance.json").write_text(json.dumps(provenance))
    (tmp_path / "configs/adi-hdl-files.json").write_text(json.dumps(adi or ADI_MANIFEST))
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


def test_missing_adi_manifest_is_rejected(tmp_path):
    root = make_tree(tmp_path, {"patches": []},
                     NEW_FILE.format(spdx="// SPDX-License-Identifier: GPL-3.0-or-later"))
    (root / "configs/adi-hdl-files.json").unlink()
    result = run(root)
    assert result.returncode == 1
    assert "missing manifest configs/adi-hdl-files.json" in result.stderr


def test_adi_manifest_pin_mismatch_is_rejected(tmp_path):
    bad = {"commit": "f" * 40, "files": {"library/axi_test.v": "ADIBSD"}}
    root = make_tree(tmp_path, {"patches": []},
                     NEW_FILE.format(spdx="// SPDX-License-Identifier: GPL-3.0-or-later"), adi=bad)
    result = run(root)
    assert result.returncode == 1
    assert "does not match configs/fpga.lock.json" in result.stderr


def test_adi_manifest_disallowed_license_is_rejected(tmp_path):
    bad = {"commit": ADI_COMMIT, "files": {"library/axi_test.v": "GPL-3.0-only"}}
    root = make_tree(tmp_path, {"patches": []},
                     NEW_FILE.format(spdx="// SPDX-License-Identifier: GPL-3.0-or-later"), adi=bad)
    result = run(root)
    assert result.returncode == 1
    assert "disallowed license" in result.stderr


def test_adi_hdl_headers_are_checked_when_a_tree_is_given(tmp_path):
    root = make_tree(tmp_path, {"patches": []},
                     NEW_FILE.format(spdx="// SPDX-License-Identifier: GPL-3.0-or-later"))
    hdl = tmp_path / "hdl"
    (hdl / "library").mkdir(parents=True)
    (hdl / "library/axi_test.v").write_text("// SPDX short identifier: ADIBSD\nmodule axi_test;\n")
    for name in ("LICENSE_ADIBSD", "LICENSE_GPL2", "LICENSE", "LICENSE_BSD-1-Clause"):
        (hdl / name).write_text("license")
    ok = subprocess.run([sys.executable, str(SCRIPT), str(root), "--hdl-tree", str(hdl)],
                        capture_output=True, text=True)
    assert ok.returncode == 0, ok.stderr
    (hdl / "library/axi_test.v").write_text("module unlicensed;\n")
    bad = subprocess.run([sys.executable, str(SCRIPT), str(root), "--hdl-tree", str(hdl)],
                         capture_output=True, text=True)
    assert bad.returncode == 1
    assert "no allowed ADIBSD/GPL-2.0 header" in bad.stderr


def test_published_bitstream_pin_is_wellformed():
    pin = json.loads((ROOT / "configs/fpga.lock.json").read_text())["bitstream"]
    assert pin["release"] and pin["asset"] == "e200-system_top.bit"
    assert len(pin["sha256"]) == 64 and set(pin["sha256"]) <= set("0123456789abcdef")
