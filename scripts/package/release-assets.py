#!/usr/bin/env python3
"""Prepare review-only SD release assets from one build and its source inventory."""
import argparse
import hashlib
import importlib.util
import json
import lzma
from pathlib import Path
import re
import shutil
import tarfile

ROOT = Path(__file__).resolve().parents[2]
MAX_ASSET_BYTES = 2 * 1024**3 - 1
ASSEMBLER = Path(__file__).with_name('e200-sd-assemble.py')
_spec = importlib.util.spec_from_file_location('e200_sd_assemble', ASSEMBLER)
assembler = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(assembler)
# MicroPhase files that stay out of published assets, with their names in work/vendor.
VENDOR_FILES = {'build_sdimg/BOOT.bin': 'BOOT.BIN', 'build/system_top.bit': 'system_top.bit'}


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


def vendor_free(image, blobs):
    """Zero each vendor file inside the image; each must appear exactly once."""
    redacted = bytearray(image)
    places = {}
    for member, data in blobs.items():
        start = image.find(data)
        if start < 0 or image.find(data, start + 1) >= 0:
            raise ValueError('Vendor file must appear exactly once in the SD image: ' + member)
        places[member] = start
        redacted[start:start + len(data)] = bytes(len(data))
    return bytes(redacted), places


def assembly_plan(work, image, lock):
    """Return the vendor-free image and the plan to restore it to the tested bytes."""
    records = {entry['path']: entry for entry in lock['files']}
    blobs = {}
    for member, name in VENDOR_FILES.items():
        data = (work / 'vendor' / name).read_bytes()
        if len(data) != records[member]['size'] or assembler.sha256(data) != records[member]['sha256']:
            raise ValueError('Vendor file does not match its lock: ' + member)
        blobs[member] = data
    redacted, places = vendor_free(image, blobs)
    plan = {'image': {'bytes': len(image), 'sha256': assembler.sha256(image)},
            'redacted_sha256': assembler.sha256(redacted),
            'vendor': {'release': lock['release'], 'source_url': lock['source_url'],
                       'archive_sha256': lock['archive_sha256'],
                       'files': [{'member': member, 'size': len(data), 'sha256': assembler.sha256(data),
                                  'offset': places[member]} for member, data in blobs.items()]}}
    if assembler.assemble(redacted, plan, blobs) != image:
        raise ValueError('Vendor-free image does not reassemble to the SD image')
    return redacted, plan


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
    # fetch-release.py records the vendor lock it verified the files against.
    lock = json.loads((work / 'vendor/provenance.json').read_text())
    redacted, plan = assembly_plan(work, image.read_bytes(), lock)
    output.mkdir(parents=True)
    with lzma.open(output / 'e200-sd-novendor.img.xz', 'wb', preset=6) as dst:
        dst.write(redacted)
    (output / 'e200-sd-assembly.json').write_text(json.dumps(plan, indent=2) + '\n')
    shutil.copy2(ASSEMBLER, output / 'e200-sd-assemble.py')
    with tarfile.open(output / 'source-materials.tar.gz', 'w:gz') as archive:
        archive.add(sources, arcname='source-materials')
    for source, name in [(package / 'build-manifest.json', 'build-manifest.json'),
                         (package / 'sd/manifest.json', 'sd-manifest.json')]:
        shutil.copy2(source, output / name)
    quick = f'''# E200 quick start — {tag}

Source commit: `{commit}`. Use these steps only for a published release whose
notes identify its exact-image hardware tests and distribution review.

1. Download `e200-sd-novendor.img.xz`, `e200-sd-assembly.json`,
   `e200-sd-assemble.py` and `SHA256SUMS` from the same release into one folder.
   Verify them with `sha256sum -c --ignore-missing SHA256SUMS` on Linux, or
   `shasum -a 256 -c --ignore-missing SHA256SUMS` on macOS.
2. Run `python3 e200-sd-assemble.py` in that folder (Python 3.8 or newer).
   It downloads the official MicroPhase v0.39 `e200.zip`, checks its SHA256,
   adds MicroPhase's `BOOT.bin` and FPGA bitstream, and writes `e200-sd.img`.
   It stops unless the result is byte-identical to the tested image
   (SHA256 `{recorded['sha256']}`). Without Internet access, download
   `e200.zip` yourself and pass `--vendor-zip e200.zip`.
   These MicroPhase files are not redistributed by this project.
3. Write `e200-sd.img` to the whole microSD card with an image-writing
   application. This erases the selected card. Keep your original recovery
   card, insert the new card and boot the E200.
4. Connect Ethernet and configure the PC on the same subnet, for example
   `192.168.1.11/24`. The default board address is `192.168.1.10`;
   SSH uses `root` / `analog`, and the IIO service uses port 30431.

The default credentials and unauthenticated IIO service are for a trusted lab LAN.
Authenticate SSH before a 24 MS/s capture and reuse that connection for light
commands; new SSH connections during RX can cause DMA overflow. TX, dual RX
and QSPI flashing are outside this preview's qualification scope.
'''
    (output / 'QUICKSTART.md').write_text(quick)
    notes = f'''# E200 {tag} — draft review package

Commit: `{commit}`. This exact image has not been hardware-qualified by this
workflow. Historical lab-image results do not qualify this new build.

Hardware tests, cold boot and the runtime license and notice review remain to
be completed before publication. MicroPhase's BOOT.bin (FSBL, U-Boot) and FPGA
bitstream are not redistributed: users fetch them from MicroPhase. The source
collection is review material, not distribution clearance. Update these
notes with the exact image hash and completed checks before publishing.

The SD image SHA256 before compression is `{recorded['sha256']}`.
The attached `e200-sd-novendor.img.xz` is that image with MicroPhase's
`BOOT.bin` and FPGA bitstream zeroed; `e200-sd-assemble.py` restores them from
the official v0.39 archive and checks the result against this hash.
`SHA256SUMS` covers the attached files; `source-materials.tar.gz` includes the
collected source/configuration/notices inventory. QSPI byproducts are excluded.
See `QUICKSTART.md` for the install flow after this draft is ready for publication.
'''
    (output / 'RELEASE.md').write_text(notes)
    status = {'tag': tag, 'source_commit': commit, 'status': 'DRAFT; REVIEW REQUIRED',
              'hardware_validated': False, 'redistribution_review_complete': False,
              'image': recorded, 'published_image': 'vendor-free; see e200-sd-assembly.json',
              'source_inventory_sha256': digest(sources / 'inventory.json')}
    (output / 'release-manifest.json').write_text(json.dumps(status, indent=2) + '\n')
    checksum = digest(output / 'e200-sd-novendor.img.xz') + '  e200-sd-novendor.img.xz\n'
    (output / 'e200-sd-novendor.img.xz.sha256').write_text(checksum)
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
