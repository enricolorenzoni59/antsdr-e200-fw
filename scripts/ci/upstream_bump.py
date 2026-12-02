#!/usr/bin/env python3
"""Apply one upstream dependency bump to the working tree.

Used by .github/workflows/upstream-bump.yml, which turns each bump into a
draft pull request. Run locally with --dry-run to see what would change.

Components:
  libiio        upstream libiio `main` (iiod, library and board tools)
  buildroot     newest Buildroot stable release (YYYY.MM or YYYY.MM.N)
  linux-stable  newest Linux 6.12.y stable patch on top of the ADI base
  adi-kernel    newest commit on the ADI kernel release branch

The script edits pins only. Kernel bumps leave the prepared-source hashes to
the workflow, which recomputes them in the kernel builder container
(E200_KERNEL_RECORD_HASHES=1). It writes a JSON summary to --summary for the
pull request body.
"""
import argparse
import hashlib
import io
import json
import lzma
from pathlib import Path
import re
import sys
import tarfile
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import upstream_watch as watch  # noqa: E402

MOD_LOCK = ROOT / 'configs/modernization.lock.json'
REL_LOCK = ROOT / 'configs/release.lock.json'
EDGE_LOCK = ROOT / 'configs/edge.lock.json'
LIBIIO_MK = ROOT / 'profiles/native-iio/recipes/libiio.mk'
LIBIIO_HASH = ROOT / 'profiles/native-iio/recipes/libiio.hash'
LIBIIO_PIN_FILES = [ROOT / 'scripts/build/modernization-libiio.sh',
                    ROOT / 'scripts/build/performance-libiio1.sh']
LIBIIO_SO_FILES = [ROOT / 'scripts/build/performance-libiio1.sh',
                   ROOT / 'scripts/package/consolidated-rootfs.py',
                   ROOT / 'tests/host/test_native_iio.py',
                   ROOT / 'tests/host/test_native_rootfs.py']
BUILDROOT_NAME_FILES = [ROOT / 'scripts/package/release-ram.py',
                        ROOT / 'scripts/package/source-materials.py']
STABLE_URL = 'https://cdn.kernel.org/pub/linux/kernel/v6.x/incr/patch-6.12.{0}-{1}.xz'


def download(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'e200-upstream-bump'})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def shown(path):
    return path.relative_to(ROOT) if path.is_relative_to(ROOT) else path


def replace_once(path, old, new):
    text = path.read_text()
    if text.count(old) != 1:
        raise SystemExit(f'{shown(path)}: expected exactly one {old!r}')
    path.write_text(text.replace(old, new))


def replace_all(path, old, new):
    text = path.read_text()
    if old not in text:
        raise SystemExit(f'{shown(path)}: {old!r} not found')
    path.write_text(text.replace(old, new))


def load(path):
    return json.loads(path.read_text())


def save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')


def cmake_version(sha):
    text = download(f'https://raw.githubusercontent.com/analogdevicesinc/libiio/{sha}/CMakeLists.txt').decode()
    match = re.search(r'project\([^)]*?VERSION\s+(\d+\.\d+\.\d+)', text, re.S)
    if not match:
        raise SystemExit('Cannot read the libiio CMake version')
    return match.group(1)


def bump_libiio(apply):
    lock = load(MOD_LOCK)
    current = lock['libiio']['commit']
    head = watch.main_commit('analogdevicesinc/libiio')
    latest = head['sha']
    summary = {'component': 'libiio', 'current': current, 'latest': latest,
               'title': f'libiio: move to upstream main {latest[:8]}',
               'notes': []}
    if latest == current:
        return summary
    summary['changed'] = True
    compare = watch.gh_json('api', f'repos/analogdevicesinc/libiio/compare/{current}...{latest}')
    summary['notes'].append(f"{compare['ahead_by']} upstream commits: "
                            f"https://github.com/analogdevicesinc/libiio/compare/{current[:12]}...{latest[:12]}")
    summary['commits'] = [c['commit']['message'].splitlines()[0] for c in compare['commits']][-60:]
    old_version = lock['libiio'].get('version', '1.0.0')
    version = cmake_version(latest)
    archive = download(f'https://github.com/analogdevicesinc/libiio/archive/{latest}/libiio-{latest}.tar.gz')
    digest = hashlib.sha256(archive).hexdigest()
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        license_text = tar.extractfile(f'libiio-{latest}/COPYING.txt').read()
    license_digest = hashlib.sha256(license_text).hexdigest()
    if not apply:
        return summary
    lock['libiio']['commit'] = latest
    lock['libiio']['version'] = version
    save(MOD_LOCK, lock)
    replace_once(LIBIIO_MK, f'LIBIIO_VERSION = {current}', f'LIBIIO_VERSION = {latest}')
    hash_lines = []
    for line in LIBIIO_HASH.read_text().splitlines():
        if line.endswith('.tar.gz'):
            line = f'sha256  {digest}  libiio-{latest}.tar.gz'
        elif line.endswith('COPYING.txt'):
            if license_digest not in line:
                summary['notes'].append('**The libiio license file changed; review COPYING.txt.**')
            line = f'sha256  {license_digest}  COPYING.txt'
        hash_lines.append(line)
    LIBIIO_HASH.write_text('\n'.join(hash_lines) + '\n')
    for path in LIBIIO_PIN_FILES:
        replace_all(path, current, latest)
    if version != old_version:
        summary['notes'].append(f'CMake version {old_version} -> {version}: library file renamed.')
        for path in LIBIIO_SO_FILES:
            replace_all(path, f'libiio.so.{old_version}', f'libiio.so.{version}')
        rel = load(REL_LOCK)
        rel['iiod']['version'] = version
        save(REL_LOCK, rel)
    return summary


def bump_buildroot(apply):
    lock = load(MOD_LOCK)
    current = lock['buildroot']['tag']
    tags = watch.buildroot_stable_tags()
    latest = tags[-1] if tags else current
    summary = {'component': 'buildroot', 'current': current, 'latest': latest,
               'title': f'Buildroot {current} -> {latest}', 'notes': []}
    if not watch.is_newer(latest, current):
        return summary
    summary['changed'] = True
    old_pkgs = watch.package_versions(current)
    new_pkgs = watch.package_versions(latest)
    summary['packages'] = {name: [old_pkgs[name], new_pkgs[name]]
                           for name in old_pkgs if old_pkgs[name] != new_pkgs[name]}
    commit = watch.gh_json('api', f'repos/buildroot/buildroot/commits/{latest}')['sha']
    if not apply:
        return summary
    lock['buildroot']['tag'] = latest
    lock['buildroot']['commit'] = commit
    save(MOD_LOCK, lock)
    rel = load(REL_LOCK)
    rel['userspace']['buildroot'] = latest
    save(REL_LOCK, rel)
    for path in BUILDROOT_NAME_FILES:
        text = path.read_text()
        text = text.replace(f'BR{current}', f'BR{latest}').replace(f'buildroot-{current}', f'buildroot-{latest}')
        path.write_text(text)
    if current.split('.')[:2] != latest.split('.')[:2]:
        summary['notes'].append('New Buildroot feature release: check the toolchain, the package '
                                'patches in profiles/ and the userspace builder container.')
    return summary


def bump_linux_stable(apply):
    lock = load(MOD_LOCK)
    kernel = lock['kernel']
    current = kernel['stable_target']
    latest = watch.kernel_latest('6.12')
    summary = {'component': 'linux-stable', 'current': current, 'latest': latest,
               'title': f'Linux {current} -> {latest} (stable)', 'notes': []}
    if not watch.is_newer(latest, current):
        return summary
    summary['changed'] = True
    first = int(current.split('.')[-1])
    last = int(latest.split('.')[-1])
    summary['notes'].append(f'https://cdn.kernel.org/pub/linux/kernel/v6.x/ChangeLog-{latest}')
    if not apply:
        return summary
    for n in range(first, last):
        url = STABLE_URL.format(n, n + 1)
        data = download(url)
        lzma.decompress(data)  # refuse an incomplete or error download
        kernel['stable_patches'].append({'url': url, 'sha256': hashlib.sha256(data).hexdigest()})
    kernel['stable_target'] = latest
    save(MOD_LOCK, lock)
    replace_all(REL_LOCK, f'"version": "{current}"', f'"version": "{latest}"')
    summary['kernel_hashes'] = True
    return summary


def bump_adi_kernel(apply):
    lock = load(MOD_LOCK)
    kernel = lock['kernel']
    branch = kernel['adi_branch']
    current = kernel['adi_base_commit']
    head = watch.gh_json('api', f'repos/analogdevicesinc/linux/commits/{branch}')
    latest = head['sha']
    summary = {'component': 'adi-kernel', 'current': current, 'latest': latest,
               'title': f'ADI kernel: move to {branch} {latest[:12]}', 'notes': []}
    if latest == current:
        return summary
    compare = watch.gh_json('api', f'repos/analogdevicesinc/linux/compare/{current}...{latest}')
    if compare['behind_by']:
        summary['notes'].append(f'**{branch} no longer contains the pinned base '
                                f'({compare["behind_by"]} commits behind); review before moving.**')
    summary['changed'] = True
    summary['commits'] = [c['commit']['message'].splitlines()[0] for c in compare['commits']][-60:]
    summary['notes'].append(f'https://github.com/analogdevicesinc/linux/compare/{current[:12]}...{latest[:12]}')
    makefile = download(f'https://raw.githubusercontent.com/analogdevicesinc/linux/{latest}/Makefile').decode()
    sublevel = re.search(r'^SUBLEVEL = (\d+)$', makefile, re.M).group(1)
    if f'6.12.{sublevel}' != kernel['stable_from']:
        summary['notes'].append(f'**The ADI branch is now based on 6.12.{sublevel}, not '
                                f"{kernel['stable_from']}: stable_from and the stable patch list "
                                'need adjusting by hand.**')
    if not apply:
        return summary
    kernel['adi_base_commit'] = latest
    save(MOD_LOCK, lock)
    edge = load(EDGE_LOCK)
    edge['components']['linux']['commit'] = latest
    save(EDGE_LOCK, edge)
    summary['kernel_hashes'] = True
    summary['notes'].append('The E200 kernel patches name the base commit in their headers; '
                            'update those headers if the patches are refreshed.')
    return summary


BUMPS = {'libiio': bump_libiio, 'buildroot': bump_buildroot,
         'linux-stable': bump_linux_stable, 'adi-kernel': bump_adi_kernel}


def render(summary, checks):
    """Markdown body for the draft pull request."""
    lines = [f"Automated bump of **{summary['component']}**: "
             f"`{summary['current']}` → `{summary['latest']}`.", '']
    for note in summary['notes']:
        lines.append(f'- {note}')
    if summary.get('packages'):
        lines += ['', '| Package | Current | New |', '| --- | --- | --- |']
        lines += [f'| {name} | `{old}` | `{new}` |' for name, (old, new) in summary['packages'].items()]
    if summary.get('commits'):
        lines += ['', '<details><summary>Upstream commits</summary>', '']
        lines += [f'- {message}' for message in summary['commits']]
        lines += ['', '</details>']
    lines += ['', '## Automated checks', '']
    lines += [f'- {check}' for check in checks] or ['- none']
    lines += ['', '## Before merging', '',
              '- [ ] Host checks and the candidate build (dispatched by the bump workflow) pass.',
              '- [ ] Hardware validation on the E200: RX 24 MS/s, TX native and legacy, self-test.',
              '', 'Opened by `.github/workflows/upstream-bump.yml`; it updates this pull '
              'request when upstream moves again.']
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('component', choices=sorted(BUMPS) + ['render'])
    parser.add_argument('--dry-run', action='store_true', help='report only; change no files')
    parser.add_argument('--summary', type=Path, help='write (or, with render, read) the JSON summary')
    parser.add_argument('--check', action='append', default=[], help='render: one automated check result')
    args = parser.parse_args()
    if args.component == 'render':
        print(render(json.loads(args.summary.read_text()), args.check), end='')
        return
    summary = BUMPS[args.component](apply=not args.dry_run)
    summary.setdefault('changed', False)
    text = json.dumps(summary, indent=2)
    if args.summary:
        args.summary.write_text(text + '\n')
    print(text)


if __name__ == '__main__':
    main()
