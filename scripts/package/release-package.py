#!/usr/bin/env python3
"""Package a fresh public-source build and record its exact input identities."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def main():
    work = Path(sys.argv[1])
    output = work / 'package'
    bash = work / 'bash/edge-userspace-output/images'
    stage = work / 'perf/libiio1-stage'
    spec = importlib.util.spec_from_file_location('overlay', ROOT / 'scripts/package/consolidated-rootfs.py')
    overlay = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(overlay)
    pins = {name: hashlib.sha256(((bash if name.startswith('rootfs.') else stage) / name).read_bytes()).hexdigest()
            for name in overlay.INPUT_NAMES}
    output.mkdir(exist_ok=True)
    pinfile = output / 'new-build-inputs.json'
    pinfile.write_text(json.dumps(pins, indent=2) + '\n')
    def run(script, *args):
        subprocess.run(['python3', str(ROOT / 'scripts/package' / script), *map(str, args)], check=True)
    run('consolidated-rootfs.py', '--bash-images', bash, '--iiod-stage', stage,
        '--build-inputs', pinfile, '--output', output / 'rootfs')
    own_fpga = work / 'own-fpga/system_top.bit'
    fpga = own_fpga if own_fpga.is_file() else work / 'vendor/system_top.bit'
    fpga_args = ['--fpga-sha256', hashlib.sha256(fpga.read_bytes()).hexdigest()] if own_fpga.is_file() else []
    run('release-ram.py', '--kernel', work / 'next/kernel612/edge-kernel-output',
        '--rootfs', output / 'rootfs', '--fpga', fpga, *fpga_args, '--output', output / 'ram')
    run('storage-images.py', '--ram-package', output / 'ram', '--input-manifest', output / 'ram/manifest.json',
        '--u-boot', work / 'next/u-boot-out', '--tools', '/usr/bin', '--dtc', '/usr/bin/dtc',
        '--profile', 'iq24', '--output', output / 'sd')
    manifest = {'status': 'BUILT; HARDWARE UNTESTED; REDISTRIBUTION REVIEW PENDING',
                'iio_runtime': 'native libiio 1.0; no v0 ABI shim',
                'boot': ('U-Boot SPL and U-Boot 2026.10 (configs/u-boot.lock.json); own license-clean FPGA bitstream'
                         if own_fpga.is_file() else
                         'U-Boot SPL and U-Boot 2026.10 (configs/u-boot.lock.json); MicroPhase supplies only the FPGA bitstream'),
                'fpga_source': 'own-fpga' if own_fpga.is_file() else 'vendor-v039',
                'fpga_sha256': hashlib.sha256(fpga.read_bytes()).hexdigest(),
                'locks': {}, 'source_files': {}}
    for folder in ('configs', 'patches', 'profiles', 'board', 'scripts', 'containers', 'tests'):
        for path in sorted((ROOT / folder).rglob('*')):
            if path.is_file() and '__pycache__' not in path.parts:
                manifest['source_files'][str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    for path in sorted((ROOT / 'configs').glob('*.json')):
        manifest['locks'][path.name] = json.loads(path.read_text())
    (output / 'build-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')


if __name__ == '__main__':
    main()
