#!/usr/bin/env python3
"""Prepare review-only SD release assets from one build and its source inventory."""
import argparse
import csv
import hashlib
import io
import importlib.util
import json
import lzma
from pathlib import Path
import re
import shutil
import tarfile

ROOT = Path(__file__).resolve().parents[2]
MAX_ASSET_BYTES = 2 * 1024**3 - 1
def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def validate_identity(tag, commit):
    if (not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}', tag)
            or '..' in tag or tag.endswith(('.', '.lock'))):
        raise ValueError('Use a new release tag containing letters, digits, dots, underscores or hyphens')
    if not re.fullmatch(r'[0-9a-f]{40}', commit):
        raise ValueError('Expected the full 40-character source commit')


def checked_files(folder, inventory):
    if folder.is_symlink():
        raise ValueError('Source bundle must not contain symlinks')
    actual = set()
    for path in folder.rglob('*'):
        if path.is_symlink():
            raise ValueError('Source bundle must not contain symlinks')
        if path.is_file() and path != folder / 'inventory.json':
            actual.add(path.relative_to(folder).as_posix())
    if not inventory or actual != set(inventory):
        raise ValueError('Source inventory does not cover exactly the collected files')
    for name, expected in inventory.items():
        if digest(folder / name) != expected:
            raise ValueError('Source checksum mismatch: ' + name)


# License texts of shipped components that Buildroot legal-info does not cover:
# (archive pattern, member inside the archive, destination in the notices bundle).
NOTICE_MEMBERS = [
    (r'kernel\.tar\.gz', 'kernel/COPYING', 'linux/COPYING'),
    (r'kernel\.tar\.gz', 'kernel/LICENSES/preferred/GPL-2.0', 'linux/GPL-2.0'),
    (r'kernel\.tar\.gz', 'kernel/LICENSES/exceptions/Linux-syscall-note', 'linux/Linux-syscall-note'),
    (r'libiio-prepared\.tar\.gz', 'libiio-prepared/COPYING.txt', 'libiio-iiod/COPYING.txt'),
    (r'libiio-prepared\.tar\.gz', 'libiio-prepared/COPYING_GPL.txt', 'libiio-iiod/COPYING_GPL.txt'),
    (r'libiio-prepared\.tar\.gz', 'libiio-prepared/COPYING_MIT.txt', 'libiio-iiod/COPYING_MIT.txt'),
    (r'libiio-prepared\.tar\.gz', 'libiio-prepared/deps/libini/LICENSE.txt', 'libiio-iiod/libini-LICENSE.txt'),
    (r'project\.tar\.gz', 'project/LICENSE', 'e200-firmware/LICENSE'),
    (r'project\.tar\.gz', 'project/LICENSING.md', 'e200-firmware/LICENSING.md'),
    (r'buildroot-\d{4}\.\d{2}(\.\d+)?\.tar\.gz', '*/COPYING', 'buildroot-skeleton/COPYING'),
    (r'arm-gnu-toolchain-src-snapshot-.*\.tar\.xz', 'glibc/COPYING.LIB', 'arm-toolchain-runtime/glibc/COPYING.LIB'),
    (r'arm-gnu-toolchain-src-snapshot-.*\.tar\.xz', 'glibc/COPYING', 'arm-toolchain-runtime/glibc/COPYING'),
    (r'arm-gnu-toolchain-src-snapshot-.*\.tar\.xz', 'glibc/LICENSES', 'arm-toolchain-runtime/glibc/LICENSES'),
    (r'arm-gnu-toolchain-src-snapshot-.*\.tar\.xz', 'gcc/COPYING3', 'arm-toolchain-runtime/gcc/COPYING3'),
    (r'arm-gnu-toolchain-src-snapshot-.*\.tar\.xz', 'gcc/COPYING.RUNTIME', 'arm-toolchain-runtime/gcc/COPYING.RUNTIME'),
    (r'u-boot\.tar\.gz', 'u-boot/Licenses/README', 'u-boot/README'),
    (r'u-boot\.tar\.gz', 'u-boot/Licenses/gpl-2.0.txt', 'u-boot/gpl-2.0.txt'),
    (r'u-boot\.tar\.gz', 'u-boot/Licenses/bsd-2-clause.txt', 'u-boot/bsd-2-clause.txt'),
    (r'u-boot\.tar\.gz', 'u-boot/Licenses/bsd-3-clause.txt', 'u-boot/bsd-3-clause.txt'),
    (r'u-boot\.tar\.gz', 'u-boot/Licenses/isc.txt', 'u-boot/isc.txt'),
    (r'u-boot\.tar\.gz', 'u-boot/Licenses/mit.txt', 'u-boot/mit.txt'),
    (r'u-boot\.tar\.gz', 'u-boot/Licenses/x11.txt', 'u-boot/x11.txt'),
    (r'hdl-adi\.tar\.gz', 'hdl-adi/LICENSE', 'adi-hdl/LICENSE'),
    (r'hdl-adi\.tar\.gz', 'hdl-adi/LICENSE_ADIBSD', 'adi-hdl/LICENSE_ADIBSD'),
    (r'hdl-adi\.tar\.gz', 'hdl-adi/LICENSE_GPL2', 'adi-hdl/LICENSE_GPL2'),
    (r'hdl-adi\.tar\.gz', 'hdl-adi/LICENSE_BSD-1-Clause', 'adi-hdl/LICENSE_BSD-1-Clause'),
    (r'hdl-adi\.tar\.gz', 'hdl-adi/README.md', 'adi-hdl/README.md'),
]
NOTICE_OUTSIDE_BUILDROOT = [
    ('U-Boot SPL and U-Boot 2026.10 (BOOT.bin, u-boot.img) with the E200 board files',
     'GPL-2.0+ with file-level SPDX notices (some files BSD, ISC, MIT or X11; see README); '
     'E200 ps7_init_gpl.c/.h GPL-2.0-or-later (Xilinx)',
     'u-boot.tar.gz, project.tar.gz (board/antsdr-e200/u-boot)', 'u-boot/'),
    ('Linux kernel and device tree', 'GPL-2.0 (file-level licenses in the source)',
     'kernel.tar.gz, kernel.patch', 'linux/'),
    ('libiio library and iiod with the E200 patches',
     'library LGPL-2.1+; iiod and iio_* tools GPL-2.0+; some files MIT; libini LGPL-2.1; '
     'GPL-3.0-or-later project helpers linked into iiod',
     'libiio-prepared.tar.gz, libiio-upstream.*', 'libiio-iiod/, e200-firmware/'),
    ('glibc, libgcc_s, libstdc++, libatomic, libgomp, libgfortran (Arm GNU Toolchain runtime)',
     'glibc LGPL-2.1+ (details in LICENSES); GCC runtime GPL-3.0+ with the GCC Runtime Library Exception',
     'arm-gnu-toolchain-src-snapshot-*.tar.xz', 'arm-toolchain-runtime/'),
    ('Buildroot skeleton and init scripts', 'GPL-2.0+', 'buildroot-*.tar.gz', 'buildroot-skeleton/'),
    ('E200 FPGA bitstream: project-owned projects/e200 on ADI HDL',
     'ADI HDL modules ADIBSD (dual GPL-2.0/ADIBSD, distributed under ADIBSD); project-owned HDL files '
     'GPL-3.0-or-later; built with Vivado 2023.2 (the tool and generated IP are not distributed)',
     'hdl-adi.tar.gz, project.tar.gz (patches/fpga, configs/fpga.lock.json, configs/adi-hdl-files.json, scripts/fpga)',
     'adi-hdl/, e200-firmware/'),
    ('E200 firmware scripts, self-test and configuration', 'GPL-3.0-or-later', 'project.tar.gz',
     'e200-firmware/'),
]
NOTICE_README = """# Third-party notices for the E200 SD image

The SD image distributes the components below. Each keeps its own license;
the license texts are in this archive. The complete corresponding source,
build configuration and scripts for every component are in
`source-materials.tar.gz`, attached to the same release.

The FPGA bitstream is built from this project's own HDL project on ADI HDL;
no MicroPhase HDL is included. ADI HDL license texts and the audited file list
are in `adi-hdl/` and `configs/adi-hdl-files.json`.

## Built by Buildroot

{buildroot}

## Built outside Buildroot or taken from the toolchain

{outside}
"""


def archive_member(archive, member):
    """Return one member's bytes; a leading '*/' matches the archive's top-level folder."""
    with tarfile.open(archive) as tar:
        for info in tar:
            name = info.name[2:] if info.name.startswith('./') else info.name
            top, _, rest = name.partition('/')
            if info.isfile() and (name == member or (member.startswith('*/') and top and rest == member[2:])):
                return tar.extractfile(info).read()
    raise ValueError(f'{archive.name} has no {member}')


def notices(sources):
    """Return a tar.gz of the license texts of every shipped component, with a summary."""
    files = {}
    legal = sources / 'buildroot-legal-info'
    for path in sorted((legal / 'licenses').rglob('*')):
        if path.is_file():
            files['buildroot-packages/' + path.relative_to(legal / 'licenses').as_posix()] = path.read_bytes()
    files['arm-toolchain-runtime/arm-license.txt'] = (sources / 'arm-license.txt').read_bytes()
    names = sorted(p.name for p in sources.iterdir() if p.is_file())
    for pattern, member, target in NOTICE_MEMBERS:
        matches = [n for n in names if re.fullmatch(pattern, n)]
        if len(matches) != 1:
            raise ValueError(f'Expected one source archive matching {pattern}; found {len(matches)}')
        files[target] = archive_member(sources / matches[0], member)
    rows = ['| Component | Version | License | Notices |', '| --- | --- | --- | --- |']
    with (legal / 'manifest.csv').open(newline='') as manifest:
        for row in csv.DictReader(manifest):
            if row['PACKAGE'].startswith('toolchain-external'):
                continue  # Its runtime is listed with the components outside Buildroot.
            folder = f"buildroot-packages/{row['PACKAGE']}-{row['VERSION']}/"
            if not any(name.startswith(folder) for name in files):
                raise ValueError('No license text collected for ' + row['PACKAGE'])
            rows.append(f"| {row['PACKAGE']} | {row['VERSION']} | {row['LICENSE']} | {folder} |")
    outside = ['| Component | License | Source in source-materials.tar.gz | Notices |',
               '| --- | --- | --- | --- |']
    outside += [f'| {a} | {b} | {c} | {d} |' for a, b, c, d in NOTICE_OUTSIDE_BUILDROOT]
    files['README.md'] = NOTICE_README.format(buildroot='\n'.join(rows), outside='\n'.join(outside)).encode()
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w:gz') as bundle:
        for name, data in sorted(files.items()):
            info = tarfile.TarInfo('third-party-notices/' + name)
            info.size, info.mode = len(data), 0o644
            bundle.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def prepare(work, output, tag, commit):
    validate_identity(tag, commit)
    if output.exists():
        raise ValueError('Release output already exists; use a fresh output directory')
    package = work / 'package'
    sd = json.loads((package / 'sd/manifest.json').read_text())
    image = package / 'sd/e200-sd.img'
    recorded = sd['artifacts']['e200-sd.img']
    if image.stat().st_size != recorded['bytes'] or digest(image) != recorded['sha256']:
        raise ValueError('SD image does not match its build manifest')
    build = json.loads((package / 'build-manifest.json').read_text())
    required = {'scripts/package/release-package.py', 'configs/release.lock.json'}
    if not required <= set(build['source_files']):
        raise ValueError('Build manifest is missing source identities')
    for name, expected in build['source_files'].items():
        source = (ROOT / name).resolve()
        if not source.is_relative_to(ROOT) or digest(source) != expected:
            raise ValueError('Build source does not match this checkout: ' + name)
    sources = package / 'source-materials'
    inventory = json.loads((sources / 'inventory.json').read_text())
    if inventory['project_commit'] != commit:
        raise ValueError('Sources and requested release commit differ')
    checked_files(sources, inventory['files'])
    notice_bundle = notices(sources)
    output.mkdir(parents=True)
    with lzma.open(output / 'e200-sd.img.xz', 'wb', preset=6) as dst:
        with image.open('rb') as src:
            shutil.copyfileobj(src, dst, 1024 * 1024)
    shutil.copy2(ROOT / 'scripts/flash/e200-flash.py', output / 'e200-flash.py')
    shutil.copy2(work / 'own-fpga/system_top.bit', output / 'e200-system_top.bit')
    (output / 'THIRD-PARTY-NOTICES.tar.gz').write_bytes(notice_bundle)
    with tarfile.open(output / 'source-materials.tar.gz', 'w:gz') as archive:
        archive.add(sources, arcname='source-materials')
    for source, name in [(package / 'build-manifest.json', 'build-manifest.json'),
                         (package / 'sd/manifest.json', 'sd-manifest.json')]:
        shutil.copy2(source, output / name)
    quick = f'''# E200 quick start — {tag}

Source commit: `{commit}`. Use these steps only for a published release whose
notes identify its exact-image hardware tests and distribution review.

1. Download `e200-sd.img.xz`, `e200-flash.py` and `SHA256SUMS` from the same
   release into one folder. Verify them with
   `sha256sum -c --ignore-missing SHA256SUMS` on Linux or
   `shasum -a 256 -c --ignore-missing SHA256SUMS` on macOS.
2. Flash the whole microSD card (not a partition). This erases the selected
   card; keep your original recovery card:
   `sudo python3 e200-flash.py --image e200-sd.img.xz --target /dev/sdX --configuration 1r1t`
   On macOS the target is `/dev/diskN` (a 2 GB card is usually `/dev/disk19`).
   Use `--dry-run` first and `--configuration 2r2t` for dual RX. The tool
   verifies the readback and writes `/e200.cfg` (`e200_2r2t=0` or `1`).
   Alternatively decompress with `xz -dc e200-sd.img.xz > e200-sd.img` and
   write it with balenaEtcher or dd.
3. Change mode later by editing `e200_2r2t=0` or `1` in `/e200.cfg` on the
   `E200BOOT` volume and rebooting; no reflash is needed. The driver reads the
   mode at probe time, so there is no runtime switch.
4. Insert the card and boot. The image is self-contained: this project's
   U-Boot SPL and U-Boot 2026.10, Linux 6.12 and the project-owned FPGA
   bitstream built from `projects/e200` on ADI HDL.
5. Connect Ethernet and configure the PC on the same subnet, for example
   `192.168.1.11/24`. The default board address is `192.168.1.10`;
   SSH uses `root` / `analog`, and the IIO service uses port 30431.

The default credentials and unauthenticated IIO service are for a trusted lab LAN.
Authenticate SSH before a 24 MS/s capture and reuse that connection for light
commands; new SSH connections during RX can cause DMA overflow. The published
image has been qualified only as documented in its release notes.
'''
    (output / 'QUICKSTART.md').write_text(quick)
    notes = f'''# E200 {tag} — draft review package

Commit: `{commit}`. This exact image has not been hardware-qualified by this
workflow. Historical lab-image results do not qualify this new build.

Record the hardware tests and cold boot of this exact image before publication.
The boot loader is this project's U-Boot SPL and U-Boot 2026.10; the FPGA
bitstream is built from the project-owned HDL project (`projects/e200`,
GPL-3.0-or-later) on ADI HDL (`ADIBSD`); no MicroPhase HDL is included.
`THIRD-PARTY-NOTICES.tar.gz` holds the license texts of every shipped
component and a summary table; the corresponding source, including the ADI HDL
source archive and the project patch series, is in `source-materials.tar.gz`.
Update these notes with the exact image hash and completed checks before
publishing.

The SD image SHA256 before compression is `{recorded['sha256']}`.
The attached `e200-sd.img.xz` is that exact image compressed; `e200-flash.py`
writes it to a card and sets `/e200.cfg` for single RX (1R1T) or dual RX
(2R2T). `e200-system_top.bit` is the exact FPGA bitstream inside the image, for
source builds that cannot run Vivado locally. `SHA256SUMS` covers the attached
files; QSPI byproducts are excluded.
See `QUICKSTART.md` for the install flow after this draft is ready for publication.
'''
    (output / 'RELEASE.md').write_text(notes)
    status = {'tag': tag, 'source_commit': commit, 'status': 'DRAFT; REVIEW REQUIRED',
              'hardware_validated': False, 'redistribution_review_complete': False,
              'image': recorded, 'published_image': 'e200-sd.img.xz (own FPGA bitstream; no vendor redaction)',
              'fpga': {'source': sd.get('fpga_source', 'own-fpga'),
                       'sha256': digest(work / 'own-fpga/system_top.bit'),
                       'audit': 'configs/adi-hdl-files.json'},
              'source_inventory_sha256': digest(sources / 'inventory.json')}
    (output / 'release-manifest.json').write_text(json.dumps(status, indent=2) + '\n')
    checksum = digest(output / 'e200-sd.img.xz') + '  e200-sd.img.xz\n'
    (output / 'e200-sd.img.xz.sha256').write_text(checksum)
    assets = sorted(output.iterdir())
    if any(path.stat().st_size > MAX_ASSET_BYTES for path in assets):
        raise ValueError('A release asset exceeds the GitHub limit; split the source bundle before retrying')
    (output / 'SHA256SUMS').write_text(''.join(f'{digest(path)}  {path.name}\n' for path in assets))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--tag', required=True)
    parser.add_argument('--commit', required=True)
    args = parser.parse_args()
    prepare(args.work.resolve(), args.output.resolve(), args.tag, args.commit)
