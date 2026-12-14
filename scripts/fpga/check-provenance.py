#!/usr/bin/env python3
"""Check that the FPGA HDL inputs have a known license (issue #78).

Rules:
  * configs/fpga.lock.json must not reference vendor or MicroPhase patches.
  * every file added by patches/fpga/*.patch must live under projects/e200/.
  * every added file must carry an allowed SPDX license identifier.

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

    added = 0
    for patch in patches:
        for path, lines in added_files(patch.read_text()):
            added += 1
            if not path.startswith(ALLOWED_PREFIX):
                problems.append(f"{patch.name}: unexpected path {path}")
            text = "\n".join(lines)
            match = SPDX_RE.search(text)
            if not match:
                problems.append(f"{patch.name}: {path} has no allowed SPDX header")
            elif not (path.endswith((".v", ".sv", ".tcl", ".xdc")) or path.endswith("/Makefile")):
                problems.append(f"{patch.name}: {path} has an unexpected file type")

    if added == 0:
        problems.append("the local patches add no files")

    return problems, added


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    problems, added = check(root)
    if problems:
        for problem in problems:
            print(f"provenance: {problem}", file=sys.stderr)
        return 1
    print(f"provenance: {added} HDL files, licenses ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
