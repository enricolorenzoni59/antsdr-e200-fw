#!/usr/bin/env python3
"""Check a new release identity, upload verified assets to an unpublished draft,
or re-verify an existing draft without changing it."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('assets', ROOT / 'scripts/package/release-assets.py')
assets = importlib.util.module_from_spec(spec)
spec.loader.exec_module(assets)
NAMES = {'e200-sd-novendor.img.xz', 'e200-sd-novendor.img.xz.sha256', 'e200-sd-assembly.json',
         'e200-sd-assemble.py', 'source-materials.tar.gz', 'THIRD-PARTY-NOTICES.tar.gz',
         'build-manifest.json', 'sd-manifest.json', 'release-manifest.json',
         'QUICKSTART.md', 'RELEASE.md', 'SHA256SUMS'}
# The release list can lag behind a just-created draft; poll before failing.
VERIFY_DELAYS = (2, 4, 8, 15, 30)
sleep = time.sleep


def gh(*args):
    return subprocess.check_output(['gh', *args], text=True)


def optional(endpoint):
    result = subprocess.run(['gh', 'api', endpoint], capture_output=True, text=True)
    if result.returncode == 0:
        return json.loads(result.stdout)
    if '(HTTP 404)' in result.stderr:
        return None
    raise RuntimeError('GitHub API check failed: ' + result.stderr.strip())


def release_for_tag(repo, tag):
    # /releases/tags/{tag} omits unpublished drafts without a Git tag.
    pages = json.loads(gh('api', '--paginate', '--slurp', f'repos/{repo}/releases?per_page=100'))
    matches = [r for page in pages for r in page if r['tag_name'] == tag]
    if len(matches) > 1:
        raise ValueError('Multiple releases use this tag; inspect them before retrying')
    return matches[0] if matches else None


def check(repo, tag, commit):
    assets.validate_identity(tag, commit)
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo):
        raise ValueError('Expected owner/repository')
    if (optional(f'repos/{repo}/git/ref/tags/{tag}') is not None
            or release_for_tag(repo, tag) is not None):
        raise ValueError('Tag or release already exists; choose a new tag')


def read_checksums(path):
    checksums = {}
    for line in path.read_text().splitlines():
        value, name = line.split('  ', 1)
        if name in checksums or name not in NAMES - {'SHA256SUMS'}:
            raise ValueError('Invalid checksum inventory')
        checksums[name] = value
    if set(checksums) != NAMES - {'SHA256SUMS'}:
        raise ValueError('Incomplete checksum inventory')
    return checksums


def draft_problems(release, tag, commit, sizes, checksums):
    """List every way the remote release differs from the expected draft."""
    if not release:
        return ['no release with this tag is listed yet']
    problems = []
    if not release['draft']:
        problems.append('release is published, expected a draft')
    if not release['prerelease']:
        problems.append('release is not marked as a prerelease')
    if release['target_commitish'] != commit:
        problems.append(f"target is {release['target_commitish']}, expected {commit}")
    remote = {a['name']: a for a in release['assets']}
    if set(remote) != NAMES:
        missing = sorted(NAMES - set(remote))
        extra = sorted(set(remote) - NAMES)
        problems.append(f'assets differ: missing {missing}, unexpected {extra}')
    for name in sorted(NAMES & set(remote)):
        item = remote[name]
        if name in sizes and item['size'] != sizes[name]:
            problems.append(f'uploaded size mismatch: {name}')
        if item.get('state', 'uploaded') != 'uploaded':
            problems.append(f"asset not fully uploaded: {name} ({item['state']})")
        if name in checksums and item.get('digest') and item['digest'] != 'sha256:' + checksums[name]:
            problems.append(f'uploaded digest mismatch: {name}')
    return problems


def wait_for_draft(repo, tag, commit, sizes, checksums):
    """Return the draft once it matches; retry while the API catches up."""
    for delay in (*VERIFY_DELAYS, None):
        release = release_for_tag(repo, tag)
        problems = draft_problems(release, tag, commit, sizes, checksums)
        if not problems:
            return release
        if delay is None:
            raise RuntimeError('Unexpected release state; inspect the release before taking '
                               'further action: ' + '; '.join(problems))
        print(f'Draft not as expected yet ({"; ".join(problems)}); rechecking in {delay} s')
        sleep(delay)


def verify(repo, tag, commit):
    """Re-verify an existing draft from its own checksums, without changing it.

    Only SHA256SUMS and release-manifest.json are downloaded; every asset,
    SHA256SUMS included, is compared with the digest GitHub records for it.
    """
    assets.validate_identity(tag, commit)
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo):
        raise ValueError('Expected owner/repository')
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        gh('release', 'download', tag, '--repo', repo, '--dir', str(folder),
           '--pattern', 'SHA256SUMS', '--pattern', 'release-manifest.json')
        checksums = read_checksums(folder / 'SHA256SUMS')
        sums_digest = assets.digest(folder / 'SHA256SUMS')
        manifest_digest = assets.digest(folder / 'release-manifest.json')
        manifest = json.loads((folder / 'release-manifest.json').read_text())
    if manifest_digest != checksums['release-manifest.json']:
        raise ValueError('release-manifest.json does not match SHA256SUMS')
    if manifest['source_commit'] != commit or manifest['tag'] != tag:
        raise ValueError('Draft manifest and requested identity differ')
    release = wait_for_draft(repo, tag, commit, {}, dict(checksums, SHA256SUMS=sums_digest))
    unchecked = sorted(a['name'] for a in release['assets'] if not a.get('digest'))
    if unchecked:
        raise RuntimeError('GitHub reports no digest for: ' + ', '.join(unchecked))
    print(f"{release['html_url']}\nimage sha256 {manifest['image']['sha256']}")
    return release


def upload(repo, tag, commit, folder):
    check(repo, tag, commit)
    if set(p.name for p in folder.iterdir()) != NAMES:
        raise ValueError('Unexpected or missing release assets')
    if any(p.is_symlink() or not p.is_file() for p in folder.iterdir()):
        raise ValueError('Release assets must be regular files')
    checksums = read_checksums(folder / 'SHA256SUMS')
    for name in NAMES:
        path = folder / name
        if path.is_symlink() or not path.is_file() or path.stat().st_size > assets.MAX_ASSET_BYTES:
            raise ValueError('Invalid release asset: ' + name)
        if name in checksums and assets.digest(path) != checksums[name]:
            raise ValueError('Release checksum mismatch: ' + name)
    manifest = json.loads((folder / 'release-manifest.json').read_text())
    if manifest['source_commit'] != commit or manifest['tag'] != tag:
        raise ValueError('Release assets and requested identity differ')
    gh('release', 'create', tag, '--repo', repo, '--target', commit,
       '--draft', '--prerelease', '--latest=false', '--title', f'E200 {tag} — review required',
       '--notes-file', str(folder / 'RELEASE.md'), *[str(folder / name) for name in sorted(NAMES)])
    sizes = {name: (folder / name).stat().st_size for name in NAMES}
    local = dict(checksums, SHA256SUMS=assets.digest(folder / 'SHA256SUMS'))
    release = wait_for_draft(repo, tag, commit, sizes, local)
    print(release['html_url'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', required=True)
    parser.add_argument('--tag', required=True)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--assets', type=Path, help='Omit for a read-only preflight check')
    parser.add_argument('--verify-only', action='store_true',
                        help='Re-verify an existing draft against its own checksums; changes nothing')
    args = parser.parse_args()
    if args.verify_only:
        if args.assets:
            parser.error('--verify-only does not take --assets')
        verify(args.repo, args.tag, args.commit)
        raise SystemExit(0)
    branch = os.environ['GITHUB_DEFAULT_BRANCH']
    if os.environ['GITHUB_REF'] != 'refs/heads/' + branch or os.environ['GITHUB_SHA'] != args.commit:
        raise ValueError('Run this workflow from the default branch at its dispatch SHA')
    if subprocess.check_output(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], text=True).strip() != args.commit:
        raise ValueError('Checkout and dispatch commit differ')
    # GITHUB_TOKEN cannot create a release when its target workflow files differ
    # from the default branch. Recheck after a long build if that branch moved.
    subprocess.run(['git', '-C', str(ROOT), 'fetch', '--no-tags', 'origin',
                    f'+refs/heads/{branch}:refs/remotes/origin/{branch}'], check=True)
    subprocess.run(['git', '-C', str(ROOT), 'diff', '--exit-code', args.commit,
                    'refs/remotes/origin/' + branch, '--', '.github/workflows'], check=True)
    if args.assets:
        upload(args.repo, args.tag, args.commit, args.assets.resolve())
    else:
        check(args.repo, args.tag, args.commit)
