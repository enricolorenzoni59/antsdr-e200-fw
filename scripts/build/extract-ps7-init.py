#!/usr/bin/env python3
"""Extract or check the Zynq board init (ps7_init_gpl.c/.h) used by U-Boot SPL.

The files come unmodified from the E200 hardware description (XSA) inside
MicroPhase's v0.39 archive. Every hash is checked against
board/antsdr-e200/u-boot/ps7_init.json.

  extract-ps7-init.py e200.zip            check the committed files against the archive
  extract-ps7-init.py e200.zip --write    (re)write the committed files from the archive
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
BOARD = ROOT / 'board/antsdr-e200/u-boot'


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def extract(archive, record):
    """Return {name: bytes} for the recorded files, checking every hash on the way."""
    if sha256(Path(archive).read_bytes()) != record['archive_sha256']:
        raise ValueError('Not the recorded vendor archive')
    with zipfile.ZipFile(archive) as z:
        member = record['xsa_member']
        matches = [n for n in z.namelist() if n == member or n.endswith('/' + member)]
        if len(matches) != 1:
            raise ValueError(f'Expected one {member} in the archive; found {len(matches)}')
        xsa = z.read(matches[0])
    if sha256(xsa) != record['xsa_sha256']:
        raise ValueError('XSA does not match the recorded SHA256')
    files = {}
    with zipfile.ZipFile(io.BytesIO(xsa)) as x:
        for entry in record['files']:
            data = x.read(entry['name'])
            if sha256(data) != entry['sha256']:
                raise ValueError(f"{entry['name']} does not match the recorded SHA256")
            files[entry['name']] = data
    return files


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('archive', type=Path)
    p.add_argument('--board', type=Path, default=BOARD)
    p.add_argument('--write', action='store_true')
    a = p.parse_args()
    record = json.loads((a.board / 'ps7_init.json').read_text())
    for name, data in extract(a.archive, record).items():
        target = a.board / name
        if a.write:
            target.write_bytes(data)
        elif target.read_bytes() != data:
            raise ValueError(f'{target} differs from the archive')
    print('ps7_init files match the vendor archive')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
        sys.exit(f'error: {error}')
