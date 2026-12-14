#!/usr/bin/env python3
"""Check that the FPGA HDL inputs have a known license (issue #78).

Rules:
  * configs/fpga.lock.json must not reference vendor or MicroPhase patches.
  * every file added by patches/fpga/*.patch must live under projects/e200/.
  * every added file must carry an allowed SPDX license identifier.
  * configs/hdl-provenance.json must list every added file exactly once,
    must not list files the patches do not add, and every entry must use
    an allowed license and a valid origin.

Exit status 0 when the tree is clean, 1 otherwise.
"""

import json
import re
import sys
from pathlib import Path

ALLOWED_SPDX = (
    "ADIBSD",
    "GPL-2.0-or-later",
    "GPL-3.0-or-later",
    "MIT",
)
SPDX_RE = re.compile(
    r"SPDX-License-Identifier:\s*(" + "|".join(re.escape(s) for s in ALLOWED_SPDX) + r")\b"
)
ALLOWED_PREFIX = "projects/e200/"
MANIFEST = "configs/hdl-provenance.json"
ORIGIN_OURS = "ours"
ORIGIN_ADI_RE = re.compile(r"^adi:\S+@[0-9a-f]{40}$")


def added_files(patch_text):
    """Yield (path, added_lines) for each file created by a patch."""
    current = None
    is_new = False
    lines = []
    for line in patch_text.splitlines():
        if line.startswith("diff --git "):
            if current is not None and is_new:
                yield current, lines
            parts = line.split()
            current = parts[3][2:] if len(parts) >= 4 else None
            is_new = False
            lines = []
            continue
        if current is None:
            continue
        if line.startswith("new file mode"):
            is_new = True
        elif line.startswith("+++ "):
            continue
        elif line.startswith("+"):
            lines.append(line[1:])
    if current is not None and is_new:
        yield current, lines


def check_manifest(root, added_paths):
    """Compare the provenance manifest with the files the patches add."""
    problems = []
    manifest_path = root / MANIFEST
    if not manifest_path.is_file():
        return [f"missing manifest {MANIFEST}"]
    try:
        manifest = json.loads(manifest_path.read_text())
    except json.JSONDecodeError as exc:
        return [f"{MANIFEST} is not valid JSON: {exc}"]

    entries = manifest.get("files")
    if not isinstance(entries, list):
        return [f"{MANIFEST} has no files list"]

    seen = {}
    for entry in entries:
        if not isinstance(entry, dict):
            problems.append(f"{MANIFEST}: entry is not an object")
            continue
        path = entry.get("path")
        if not path:
            problems.append(f"{MANIFEST}: entry without a path")
            continue
        if path in seen:
            problems.append(f"{MANIFEST}: duplicate entry for {path}")
        seen[path] = entry

        license_id = entry.get("license")
        if license_id not in ALLOWED_SPDX:
            problems.append(f"{MANIFEST}: {path} has a disallowed license {license_id!r}")

        origin = entry.get("origin", "")
        if origin != ORIGIN_OURS and not ORIGIN_ADI_RE.match(origin):
            problems.append(f"{MANIFEST}: {path} has an invalid origin {origin!r}")

    for path in added_paths:
        if path not in seen:
            problems.append(f"{MANIFEST}: missing entry for {path}")
    for path in seen:
        if path not in added_paths:
            problems.append(f"{MANIFEST}: entry for {path} is not added by any patch")

    return problems


def check(root):
    root = Path(root)
    problems = []

    lock = json.loads((root / "configs/fpga.lock.json").read_text())
    for patch in lock.get("patches", []):
        url = patch.get("url", "")
        if "MicroPhase" in url or "antsdr-fw-patch" in url:
            problems.append(f"lock references a vendor patch: {url}")

    patches = sorted((root / "patches/fpga").glob("*.patch"))
    if not patches:
        problems.append("no local HDL patch found in patches/fpga")

    added_paths = []
    for patch in patches:
        for path, lines in added_files(patch.read_text()):
            added_paths.append(path)
            if not path.startswith(ALLOWED_PREFIX):
                problems.append(f"{patch.name}: unexpected path {path}")
            text = "\n".join(lines)
            match = SPDX_RE.search(text)
            if not match:
                problems.append(f"{patch.name}: {path} has no allowed SPDX header")
            elif not (path.endswith((".v", ".sv", ".tcl", ".xdc")) or path.endswith("/Makefile")):
                problems.append(f"{patch.name}: {path} has an unexpected file type")

    if not added_paths:
        problems.append("the local patches add no files")
    else:
        problems.extend(check_manifest(root, added_paths))

    return problems, len(added_paths)


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    problems, added = check(root)
    if problems:
        for problem in problems:
            print(f"provenance: {problem}", file=sys.stderr)
        return 1
    print(f"provenance: {added} HDL files, licenses and manifest ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
