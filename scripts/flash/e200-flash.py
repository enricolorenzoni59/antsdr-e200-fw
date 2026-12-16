#!/usr/bin/env python3
"""Flash an E200 SD image and select the RX configuration.

Usage:
    sudo ./e200-flash.py --image e200-sd.img.xz --target /dev/sdc --configuration 2r2t

The tool refuses partitions, the disk that hosts the running system, and
non-removable media unless --force is given. It writes the image, verifies the
readback, and sets e200_2r2t in /e200.cfg on the FAT partition. Changing the
configuration later only needs editing that one-line file and rebooting.
"""

import argparse
import hashlib
import json
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

FAT_OFFSET = 1 << 20          # the image puts the FAT partition at 1 MiB
CHUNK = 4 << 20
CONFIGURATIONS = {'1r1t': ('e200_2r2t=0\n', 'single RX (1R1T)'),
                  '2r2t': ('e200_2r2t=1\n', 'dual RX (2R2T)')}


def e200_cfg_text(configuration):
    return CONFIGURATIONS[configuration][0]


def sha256_file(path, limit=None):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        remaining = limit
        while True:
            size = CHUNK if remaining is None else min(CHUNK, remaining)
            if size == 0:
                break
            data = handle.read(size)
            if not data:
                break
            digest.update(data)
            if remaining is not None:
                remaining -= len(data)
    return digest.hexdigest()


def decompress_image(image, workdir):
    """Return (path, bytes) of an uncompressed image, verifying a .sha256 if present."""
    image = Path(image)
    input_digest = sha256_file(image)
    if image.suffix == '.xz':
        target = Path(workdir) / 'e200-sd.img'
        with target.open('wb') as handle:
            subprocess.run(['xz', '-dc', str(image)], stdout=handle, check=True)
        path = target
    else:
        path = image
    expected = image.with_suffix(image.suffix + '.sha256')
    if expected.is_file():
        wanted = expected.read_text().split()[0]
        if input_digest != wanted:
            raise SystemExit(f'image SHA256 {input_digest} does not match {expected}')
    return path, sha256_file(path)


def macos_info(target):
    out = subprocess.run(['diskutil', 'info', '-plist', target],
                         capture_output=True, check=True).stdout
    info = plistlib.loads(out)
    whole = info.get('WholeDisk', False) or info.get('Whole', False)
    removable = info.get('RemovableMedia', False) or info.get('Ejectable', False)
    model = info.get('MediaName') or info.get('DeviceModel') or 'unknown'
    size = info.get('TotalSize') or info.get('Size') or 0
    mount = info.get('MountPoint') or ''
    return {'whole': whole, 'removable': removable, 'model': model,
            'size': size, 'mount': mount}


def walk_blocks(nodes):
    for node in nodes:
        yield node
        yield from walk_blocks(node.get('children') or [])


def linux_info_from_tree(devices, target):
    """Describe the target and refuse disks that host the running system."""
    nodes = list(walk_blocks(devices))
    by_name = {node.get('name'): node for node in nodes}
    for node in nodes:
        if '/dev/' + str(node.get('name')) != target:
            continue
        target_name = node.get('name')
        root_hosted = any(child.get('mountpoint') == '/' for child in walk_blocks([node]))
        if not root_hosted:
            for other in nodes:
                if other.get('mountpoint') != '/':
                    continue
                name = other.get('name')
                seen = set()
                while name and name not in seen:
                    seen.add(name)
                    if name == target_name:
                        root_hosted = True
                        break
                    parent = (by_name.get(name) or {}).get('pkname') or ''
                    name = parent.split('/')[-1] or parent or None
                if root_hosted:
                    break
        return {'whole': node.get('type') == 'disk',
                'removable': bool(node.get('rm')) or node.get('tran') in ('usb', 'mmc'),
                'model': ' '.join(filter(None, [node.get('model'), node.get('serial')])).strip() or 'unknown',
                'size': int(node.get('size') or 0),
                'mount': '/' if root_hosted else (node.get('mountpoint') or '')}
    raise SystemExit(f'{target} is not a block device known to lsblk')


def linux_info(target):
    out = subprocess.run(['lsblk', '-J', '-b', '-o',
                          'NAME,TYPE,RM,TRAN,PKNAME,MOUNTPOINT,SIZE,MODEL,SERIAL'],
                         capture_output=True, check=True, text=True).stdout
    return linux_info_from_tree(json.loads(out)['blockdevices'], target)


def target_info(target):
    if sys.platform == 'darwin':
        return macos_info(target)
    if sys.platform.startswith('linux'):
        return linux_info(target)
    raise SystemExit('Only Linux and macOS are supported by this tool')


def raw_device(target):
    if sys.platform == 'darwin':
        return target.replace('/dev/disk', '/dev/rdisk')
    return target


def unmount(target):
    if sys.platform == 'darwin':
        disk = target.replace('/dev/rdisk', '/dev/disk')
        subprocess.run(['diskutil', 'unmountDisk', disk], check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        out = subprocess.run(['lsblk', '-J', '-o', 'NAME,MOUNTPOINT', target],
                             capture_output=True, text=True, check=False).stdout
        try:
            devices = json.loads(out)['blockdevices']
        except (KeyError, json.JSONDecodeError):
            devices = []

        def walk(nodes):
            for node in nodes:
                yield node
                yield from walk(node.get('children') or [])

        for node in walk(devices):
            if node.get('mountpoint'):
                subprocess.run(['umount', '/dev/' + node['name']], check=False)


def write_image(image, target):
    with open(image, 'rb') as source, open(target, 'wb') as dest:
        total = os.path.getsize(image)
        done = 0
        while True:
            data = source.read(CHUNK)
            if not data:
                break
            dest.write(data)
            done += len(data)
            if total:
                print(f'\rwriting {done * 100 // total:3d}%', end='', flush=True)
        dest.flush()
        os.fsync(dest.fileno())
    print()


def verify(target, image, digest):
    actual = sha256_file(target, limit=os.path.getsize(image))
    if actual != digest:
        raise SystemExit(f'readback SHA256 {actual} does not match the image {digest}')


def write_config(target, configuration):
    text = e200_cfg_text(configuration)
    with tempfile.NamedTemporaryFile('w', delete=False) as handle:
        handle.write(text)
        name = handle.name
    try:
        if shutil.which('mcopy'):
            try:
                subprocess.run(['mcopy', '-o', '-i', f'{target}@@{FAT_OFFSET}', name,
                                '::/e200.cfg'], check=True,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return
            except subprocess.CalledProcessError:
                pass
        if sys.platform == 'darwin':
            disk = target.replace('/dev/rdisk', '/dev/disk')
            partition = disk + 's1'
            subprocess.run(['diskutil', 'mount', partition], check=True,
                           stdout=subprocess.DEVNULL)
            info = plistlib.loads(subprocess.run(
                ['diskutil', 'info', '-plist', partition],
                capture_output=True, check=True).stdout)
            mount = info.get('MountPoint') or ''
            if not mount or not Path(mount).is_dir():
                raise SystemExit(f'mounted partition not found for {partition}')
            (Path(mount) / 'e200.cfg').write_text(text)
            return
        out = subprocess.run(['lsblk', '-J', '-o', 'NAME,TYPE', target],
                             capture_output=True, text=True, check=True).stdout
        devices = json.loads(out)['blockdevices']
        children = devices[0].get('children') or []
        if not children:
            raise SystemExit('no partition found on the target')
        partition = '/dev/' + children[0]['name']
        mount = tempfile.mkdtemp(prefix='e200-fat-')
        try:
            subprocess.run(['mount', partition, mount], check=True)
            (Path(mount) / 'e200.cfg').write_text(text)
        finally:
            subprocess.run(['umount', mount], check=False)
            os.rmdir(mount)
    finally:
        os.unlink(name)


def eject(target):
    if sys.platform == 'darwin':
        disk = target.replace('/dev/rdisk', '/dev/disk')
        subprocess.run(['diskutil', 'eject', disk], check=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', required=True, type=Path)
    parser.add_argument('--target', required=True)
    parser.add_argument('--configuration', required=True, choices=sorted(CONFIGURATIONS))
    parser.add_argument('--yes', action='store_true', help='skip the confirmation prompt')
    parser.add_argument('--force', action='store_true',
                        help='allow a non-removable target (dangerous)')
    parser.add_argument('--dry-run', action='store_true',
                        help='check the inputs and print the plan; write nothing')
    args = parser.parse_args()

    if not args.image.is_file():
        raise SystemExit(f'image not found: {args.image}')
    info = target_info(args.target)
    if not info['whole']:
        raise SystemExit(f'{args.target} is a partition; pass the whole disk')
    if not info['removable'] and not args.force:
        raise SystemExit(f'{args.target} is not removable; pass --force only if you are sure')
    if info['mount'] == '/':
        raise SystemExit(f'{args.target} hosts the running system')

    work = tempfile.mkdtemp(prefix='e200-flash-', dir=str(args.image.parent))
    try:
        image, digest = decompress_image(args.image, work)
        print(f'target     : {args.target}')
        print(f'model      : {info["model"]}')
        print(f'size       : {info["size"] / (1 << 30):.1f} GiB')
        print(f'image      : {args.image} ({os.path.getsize(image)} bytes)')
        print(f'sha256     : {digest}')
        print(f'config     : {args.configuration} ({CONFIGURATIONS[args.configuration][1]})')
        if args.dry_run:
            print('dry run: nothing written')
            return
        if not args.yes:
            answer = input('type WRITE to overwrite the target: ')
            if answer != 'WRITE':
                raise SystemExit('aborted')
        target = raw_device(args.target)
        stop = threading.Event()

        def unmount_loop():
            # macOS mounts the new FAT as soon as it appears and writes its
            # metadata; keep it unmounted while writing and verifying.
            while not stop.is_set():
                unmount(target)
                time.sleep(0.2)

        helper = threading.Thread(target=unmount_loop, daemon=True)
        if sys.platform == 'darwin':
            helper.start()
        try:
            unmount(target)
            write_image(image, target)
            verify(target, image, digest)
        finally:
            stop.set()
        write_config(target, args.configuration)
        eject(args.target)
        print(f'flashed; e200.cfg set to {CONFIGURATIONS[args.configuration][1]}')
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == '__main__':
    main()
