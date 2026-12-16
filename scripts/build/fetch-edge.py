#!/usr/bin/env python3
"""Fetch an immutable experimental ADI component and apply only its local series."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def git(path, *args):
    return subprocess.run(['git', '-C', str(path), *args], check=True,
                          stdout=subprocess.PIPE, text=True).stdout.strip()


def apply_series(dest, patches):
    """Apply a patch series once to a clean tree, or accept a fully applied tree.

    Later patches may modify files created by earlier ones, so both checks apply
    the series sequentially (to a temporary index) instead of asking git apply
    to check all files against the same starting state.
    """
    if not patches:
        return
    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, 'GIT_INDEX_FILE': str(Path(tmp) / 'index')}
        subprocess.run(['git', '-C', str(dest), 'read-tree', 'HEAD'], env=env, check=True)
        forward_error = ''
        for patch in patches:
            result = subprocess.run(['git', '-C', str(dest), 'apply', '--cached', str(patch)],
                                    env=env, capture_output=True)
            if result.returncode:
                forward_error = result.stderr.decode()
                break
        else:
            subprocess.run(['git', '-C', str(dest), 'update-index', '--refresh'],
                           env=env, capture_output=True)
            if subprocess.run(['git', '-C', str(dest), 'diff-files', '--quiet'],
                              env=env).returncode == 0:
                return
    clean = subprocess.run(['git', '-C', str(dest), 'diff', '--quiet', 'HEAD', '--']).returncode == 0
    if not clean:
        detail = forward_error or 'the working tree has other local changes'
        raise SystemExit('Patch state differs from the recorded series; no reset performed:\n' + detail)
    for patch in patches:
        result = subprocess.run(['git', '-C', str(dest), 'apply', str(patch)], capture_output=True)
        if result.returncode:
            raise SystemExit('Patch series does not apply; no reset performed:\n' + result.stderr.decode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('component', choices=['linux', 'buildroot', 'br2-external'])
    parser.add_argument('--destination', type=Path)
    args = parser.parse_args()
    lock = json.loads((ROOT / 'configs/edge.lock.json').read_text())
    entry = lock['components'][args.component]
    dest = args.destination or ROOT / 'work/upstream' / ('modern-' + args.component)
    if not dest.exists():
        dest.mkdir(parents=True)
        git(dest, 'init')
        git(dest, 'remote', 'add', 'origin', entry['repo'])
        git(dest, 'fetch', '--depth', '1', 'origin', entry['commit'])
        git(dest, 'checkout', '--detach', 'FETCH_HEAD')
    actual = git(dest, 'rev-parse', 'HEAD')
    if actual != entry['commit']:
        raise SystemExit(f'Unexpected revision {actual}; no reset performed')
    series = ROOT / 'patches' / args.component / 'series'
    patches = []
    if series.exists():
        for line in series.read_text().splitlines():
            if line.strip() and not line.startswith('#'):
                path = series.parent / line.strip()
                patches.append(path)
        apply_series(dest, patches)
    report = {'component': args.component, **entry, 'patches': {
        str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in patches},
        'status': 'SOURCE PREPARATION ONLY', 'hardware_validated': False}
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
