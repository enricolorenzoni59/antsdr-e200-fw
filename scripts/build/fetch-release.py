#!/usr/bin/env python3
"""Fetch the public, immutable inputs for a fresh release build."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def checkout(path, repo, commit):
    path.mkdir(parents=True, exist_ok=True)
    if not (path / '.git').exists():
        subprocess.run(['git', 'init', str(path)], check=True)
        subprocess.run(['git', '-C', str(path), 'fetch', '--depth=1', repo, commit], check=True)
        subprocess.run(['git', '-C', str(path), 'checkout', '--detach', 'FETCH_HEAD'], check=True)
    actual = subprocess.check_output(['git', '-C', str(path), 'rev-parse', 'HEAD'], text=True).strip()
    if actual != commit:
        raise ValueError(f'Unexpected source revision in {path}; refusing reset')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('work', type=Path)
    a = p.parse_args()
    edge = json.loads((ROOT / 'configs/edge.lock.json').read_text())
    modern = json.loads((ROOT / 'configs/modernization.lock.json').read_text())
    for component in ('buildroot', 'br2-external', 'linux'):
        subprocess.run(['python3', str(ROOT / 'scripts/build/fetch-edge.py'), component,
                        '--destination', str(a.work / 'baseline' / ('modern-' + component))], check=True)
    checkout(a.work / 'bash/modern-buildroot', modern['buildroot']['repo'], modern['buildroot']['commit'])
    checkout(a.work / 'next/libiio-1.0', modern['libiio']['repo'], modern['libiio']['commit'])
    uboot = json.loads((ROOT / 'configs/u-boot.lock.json').read_text())
    checkout(a.work / 'next/u-boot', uboot['repo'], uboot['commit'])
    hdl = json.loads((ROOT / 'configs/fpga.lock.json').read_text())['hdl']
    checkout(a.work / 'baseline/hdl-adi', hdl['repo'], hdl['commit'])


if __name__ == '__main__':
    main()
