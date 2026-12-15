#!/usr/bin/env python3
"""Assemble newly built inputs; structural validity is not hardware qualification."""
import argparse
import importlib.util
import os
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('ram', Path(__file__).with_name('image-format.py'))
ram = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ram)


def prepare_dtb(original, bootargs):
    """Apply the RAM-boot transform to one device tree and verify it."""
    text = subprocess.check_output(['dtc', '-I', 'dtb', '-O', 'dts'], input=original).decode()
    for path in ram.DISABLED:
        text += '\n&{' + path + '} { status = "disabled"; };\n'
    text += '\n&{/chosen} { bootargs = "' + bootargs + '"; };\n'
    dtb = subprocess.check_output(['dtc', '-I', 'dts', '-O', 'dtb'], input=text.encode())
    nodes, props, reservations = ram.fdt_properties(original)
    for path in ram.DISABLED:
        props[(path, 'status')] = b'disabled\0'
    props[('/chosen', 'bootargs')] = bootargs.encode() + b'\0'
    if ram.fdt_properties(dtb) != (nodes, props, reservations):
        raise ValueError('Unexpected DT changes')
    return dtb


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('kernel', 'rootfs', 'fpga', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--fpga-sha256', default='c73eb2787b0afbe8af1081be4cd4ff6d676789e91dd8f3fdd83158f58f86d423',
                   help='expected system_top.bit SHA256 (default: vendor v0.39)')
    a = p.parse_args()
    boot = a.kernel / 'arch/arm/boot'
    original = (boot / 'dts/xilinx/zynq-e200.dtb').read_bytes()
    dual_original = (boot / 'dts/xilinx/zynq-e200-dual-rx.dtb').read_bytes()
    baseline = json.loads((ROOT / 'configs/board.lock.json').read_text())
    if ram.sha(original) != baseline['dtb_sha256']:
        raise ValueError('Hardware description changed; review required: '
                         f'zynq-e200.dtb sha256 {ram.sha(original)}')
    dual_expected = baseline.get('dual_dtb_sha256')
    if dual_expected and ram.sha(dual_original) != dual_expected:
        raise ValueError('Dual-RX device tree changed; review required: '
                         f'zynq-e200-dual-rx.dtb sha256 {ram.sha(dual_original)}')
    fpga = ram.checked_file(a.fpga, a.fpga_sha256)
    data = {'uImage': (boot / 'uImage').read_bytes(),
            'rootfs.cpio.uboot': (a.rootfs / 'rootfs.cpio.uboot').read_bytes(),
            'system_top.bit': fpga}
    header = ram.uimage(data['uImage'], 2)
    ram.uimage(data['rootfs.cpio.uboot'], 3)
    if (header['load_address'], header['entry']) != ('0x8000', '0x8000'):
        raise ValueError('Unexpected kernel execution address')
    if data['uImage'][64:] != (boot / 'zImage').read_bytes():
        raise ValueError('Kernel wrapper mismatch')
    if data['rootfs.cpio.uboot'][64:] != (a.rootfs / 'rootfs.cpio.gz').read_bytes():
        raise ValueError('Rootfs wrapper mismatch')
    data['zynq-e200-ram.dtb'] = prepare_dtb(original, ram.BOOTARGS)
    data['zynq-e200-dual-rx-ram.dtb'] = prepare_dtb(dual_original, ram.BOOTARGS)
    ram.check_ranges(data)
    a.output.mkdir(parents=True, exist_ok=False)
    for name, payload in data.items():
        (a.output / name).write_bytes(payload)
    manifest = {'status': 'BUILT; HARDWARE UNTESTED', 'hardware_validated': False,
                'profile': 'E200 single RX by default, dual-RX device tree included; Linux 6.12.120; BR2026.11 SDK14 Bash; iiod1; I16/Q16',
                'dual_rx_dtb_verified': bool(dual_expected),
                'fpga_sha256': a.fpga_sha256,
                'fpga_is_vendor_v039': a.fpga_sha256 == 'c73eb2787b0afbe8af1081be4cd4ff6d676789e91dd8f3fdd83158f58f86d423',
                'artifacts': {name: {'sha256': ram.sha(payload), 'bytes': len(payload)}
                              for name, payload in data.items()}}
    (a.output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')


if __name__ == '__main__':
    main()
