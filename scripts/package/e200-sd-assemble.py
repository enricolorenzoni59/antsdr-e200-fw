#!/usr/bin/env python3
"""Complete the E200 microSD image with the official MicroPhase boot files.

The published image omits MicroPhase's BOOT.bin and FPGA bitstream: their
bytes are zeroed. This script takes them from the official MicroPhase v0.39
archive (downloaded, or given with --vendor-zip), checks every SHA256 and
writes them back. The result must match the hardware-tested image exactly.

Usage:
  python3 e200-sd-assemble.py [--vendor-zip e200.zip] [--output e200-sd.img]

Run it in the folder with e200-sd-novendor.img.xz and e200-sd-assembly.json.
Needs only Python 3.8 or newer.
"""
import argparse
import hashlib
import json
import lzma
from pathlib import Path
import shutil
import sys
import urllib.request
import zipfile

CHUNK = 1024 * 1024


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(CHUNK), b''):
            h.update(block)
    return h.hexdigest()


def download(url, target):
    partial = target.with_name(target.name + '.partial')
    print('Downloading ' + url)
    with urllib.request.urlopen(url, timeout=120) as response, open(partial, 'wb') as out:
        shutil.copyfileobj(response, out, CHUNK)
    partial.replace(target)


def vendor_member(archive, member, size, digest):
    """Read one archive member, accepting a single top-level folder prefix."""
    with zipfile.ZipFile(archive) as z:
        matches = [n for n in z.namelist() if n == member or n.endswith('/' + member)]
        if len(matches) != 1:
            raise ValueError('Expected one %s in the vendor archive, found %d' % (member, len(matches)))
        data = z.read(matches[0])
    if len(data) != size or sha256(data) != digest:
        raise ValueError('Vendor file does not match the expected SHA256: ' + member)
    return data


def assemble(redacted, plan, blobs):
    """Return the complete image from the zeroed image and the vendor files."""
    image = bytearray(redacted)
    if len(image) != plan['image']['bytes'] or sha256(image) != plan['redacted_sha256']:
        raise ValueError('The vendor-free image does not match e200-sd-assembly.json')
    for entry in plan['vendor']['files']:
        data = blobs[entry['member']]
        start, end = entry['offset'], entry['offset'] + entry['size']
        if end > len(image) or any(image[start:end]):
            raise ValueError('Unexpected data at the place of ' + entry['member'])
        image[start:end] = data
    if sha256(image) != plan['image']['sha256']:
        raise ValueError('The assembled image differs from the tested image')
    return bytes(image)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--plan', type=Path, default=Path('e200-sd-assembly.json'))
    p.add_argument('--image', type=Path, default=Path('e200-sd-novendor.img.xz'))
    p.add_argument('--vendor-zip', type=Path,
                   help='official e200.zip already downloaded; otherwise it is downloaded next to the output')
    p.add_argument('--output', type=Path, default=Path('e200-sd.img'))
    a = p.parse_args()
    if a.output.exists():
        p.error('%s already exists; choose another --output' % a.output)
    plan = json.loads(a.plan.read_text())
    vendor = plan['vendor']
    archive = a.vendor_zip
    if archive is None:
        archive = a.output.with_name('e200.zip')
        if not archive.exists():
            download(vendor['source_url'], archive)
    if file_sha256(archive) != vendor['archive_sha256']:
        raise ValueError('%s is not the official MicroPhase %s archive' % (archive, vendor['release']))
    blobs = {e['member']: vendor_member(archive, e['member'], e['size'], e['sha256'])
             for e in vendor['files']}
    with lzma.open(a.image) as f:
        redacted = f.read()
    image = assemble(redacted, plan, blobs)
    partial = a.output.with_name(a.output.name + '.partial')
    partial.write_bytes(image)
    partial.replace(a.output)
    print('%s: SHA256 %s (matches the tested image)' % (a.output, plan['image']['sha256']))
    print('Write it to the whole microSD card with an image-writing application.')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, zipfile.BadZipFile, lzma.LZMAError) as error:
        sys.exit('error: %s' % error)
