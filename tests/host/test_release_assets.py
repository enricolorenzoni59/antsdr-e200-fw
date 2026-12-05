"""Exercise byte integrity and the draft-only upload boundary without GitHub writes."""
import hashlib
import importlib.util
import io
import json
import lzma
from pathlib import Path
from types import SimpleNamespace
import tarfile
import os
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts/package' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bundle = load('release-assets')
draft = load('release-draft')
COMMIT = '1' * 40
TAG = 'v0.1.0-rc1'


@pytest.fixture
def inputs(tmp_path):
    work = tmp_path / 'work'
    sd = work / 'package/sd'
    sd.mkdir(parents=True)
    # BOOT.bin is our own SPL; only the FPGA bitstream comes from MicroPhase.
    spl, bit = b'our spl ' * 300, b'vendor bitstream ' * 200
    image = b'fixture image\0' * 512 + spl + b'\1' * 4096 + bit + b'tail\0' * 64
    (sd / 'e200-sd.img').write_bytes(image)
    vendor = work / 'vendor'
    vendor.mkdir()
    (vendor / 'system_top.bit').write_bytes(bit)
    (vendor / 'provenance.json').write_text(json.dumps({
        'release': 'v0.39', 'source_url': 'https://example.invalid/e200.zip', 'archive_sha256': '0' * 64,
        'files': [{'path': 'build/system_top.bit', 'size': len(bit), 'sha256': hashlib.sha256(bit).hexdigest()}]}))
    (sd / 'e200-qspi.itb').write_bytes(b'not a release asset')
    recorded = {'bytes': len(image), 'sha256': hashlib.sha256(image).hexdigest()}
    (sd / 'manifest.json').write_text(json.dumps({'artifacts': {'e200-sd.img': recorded}}))
    files = {name: bundle.digest(ROOT / name) for name in
             ['scripts/package/release-package.py', 'configs/release.lock.json']}
    (work / 'package/build-manifest.json').write_text(json.dumps({'source_files': files}))
    source = work / 'package/source-materials'
    source.mkdir()
    write_sources(source)
    (source / 'inventory.json').write_text(json.dumps({'project_commit': COMMIT, 'files': {
        p.relative_to(source).as_posix(): bundle.digest(p) for p in sorted(source.rglob('*')) if p.is_file()}}))
    return work, tmp_path / 'assets', image


def tar_with(path, members, mode='w:gz'):
    with tarfile.open(path, mode) as archive:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))


def write_sources(source):
    """Minimal source materials with every license text the notices bundle needs."""
    legal = source / 'buildroot-legal-info'
    (legal / 'licenses/busybox-1.38.0').mkdir(parents=True)
    (legal / 'licenses/busybox-1.38.0/LICENSE').write_text('busybox license')
    (legal / 'manifest.csv').write_text('"PACKAGE","VERSION","LICENSE"\n'
                                        '"toolchain-external-arm-arm","15.2.rel1","unknown"\n'
                                        '"busybox","1.38.0","GPL-2.0"\n')
    (source / 'arm-license.txt').write_text('arm notices')
    tar_with(source / 'kernel.tar.gz', {f'kernel/{n}': n.encode() for n in
             ('COPYING', 'LICENSES/preferred/GPL-2.0', 'LICENSES/exceptions/Linux-syscall-note')})
    tar_with(source / 'libiio-prepared.tar.gz', {f'libiio-prepared/{n}': n.encode() for n in
             ('COPYING.txt', 'COPYING_GPL.txt', 'COPYING_MIT.txt', 'deps/libini/LICENSE.txt')})
    tar_with(source / 'project.tar.gz', {'project/LICENSE': b'GPL-3.0', 'project/LICENSING.md': b'scope'})
    tar_with(source / 'buildroot-2026.08.2.tar.gz', {'buildroot-2026.08.2/COPYING': b'buildroot'})
    tar_with(source / 'u-boot.tar.gz', {f'u-boot/Licenses/{n}': n.encode() for n in
             ('README', 'gpl-2.0.txt', 'bsd-2-clause.txt', 'bsd-3-clause.txt', 'isc.txt', 'mit.txt', 'x11.txt')})
    tar_with(source / 'arm-gnu-toolchain-src-snapshot-15.2.rel1.tar.xz', {f'./{n}': n.encode() for n in
             ('glibc/COPYING.LIB', 'glibc/COPYING', 'glibc/LICENSES', 'gcc/COPYING3', 'gcc/COPYING.RUNTIME')},
             'w:xz')


def test_complete_bundle_checksums_sources_and_draft_state(inputs):
    work, out, image = inputs
    bundle.prepare(work, out, TAG, COMMIT)
    assert {p.name for p in out.iterdir()} == draft.NAMES
    published = lzma.open(out / 'e200-sd-novendor.img.xz').read()
    assert len(published) == len(image)
    vendor = work / 'vendor'
    assert (vendor / 'system_top.bit').read_bytes() not in published
    assert b'our spl ' * 300 in published
    plan = json.loads((out / 'e200-sd-assembly.json').read_text())
    assert [entry['member'] for entry in plan['vendor']['files']] == ['build/system_top.bit']
    blobs = {'build/system_top.bit': (vendor / 'system_top.bit').read_bytes()}
    assert bundle.assembler.assemble(published, plan, blobs) == image
    for line in (out / 'SHA256SUMS').read_text().splitlines():
        expected, name = line.split('  ')
        assert bundle.digest(out / name) == expected
    with tarfile.open(out / 'source-materials.tar.gz') as archive:
        project = archive.extractfile('source-materials/project.tar.gz').read()
    assert project == (work / 'package/source-materials/project.tar.gz').read_bytes()
    with tarfile.open(out / 'THIRD-PARTY-NOTICES.tar.gz') as archive:
        names = set(archive.getnames())
        readme = archive.extractfile('third-party-notices/README.md').read().decode()
    assert {'third-party-notices/buildroot-packages/busybox-1.38.0/LICENSE',
            'third-party-notices/libiio-iiod/COPYING_GPL.txt',
            'third-party-notices/arm-toolchain-runtime/glibc/LICENSES',
            'third-party-notices/arm-toolchain-runtime/gcc/COPYING.RUNTIME',
            'third-party-notices/buildroot-skeleton/COPYING',
            'third-party-notices/u-boot/gpl-2.0.txt', 'third-party-notices/u-boot/README'} <= names
    assert 'U-Boot SPL and U-Boot 2026.10' in readme
    assert '| busybox | 1.38.0 | GPL-2.0 |' in readme and 'toolchain-external' not in readme
    status = json.loads((out / 'release-manifest.json').read_text())
    assert status['source_commit'] == COMMIT
    assert not status['hardware_validated'] and not status['redistribution_review_complete']


@pytest.mark.parametrize('failure', ['image', 'source-commit', 'extra-source', 'source-bytes', 'symlink', 'build-source',
                                     'vendor-bytes', 'vendor-missing-from-image', 'vendor-twice'])
def test_mixed_or_tampered_inputs_fail_before_output(inputs, failure):
    work, out, _ = inputs
    sources = work / 'package/source-materials'
    if failure == 'image':
        (work / 'package/sd/e200-sd.img').write_bytes(b'changed')
    elif failure == 'source-commit':
        p = sources / 'inventory.json'
        q = json.loads(p.read_text()); q['project_commit'] = '2' * 40; p.write_text(json.dumps(q))
    elif failure == 'extra-source':
        (sources / 'unlisted-private-file').write_text('must not be uploaded')
    elif failure == 'source-bytes':
        (sources / 'project.tar.gz').write_bytes(b'changed')
    elif failure == 'symlink':
        (sources / 'linked').symlink_to(work / 'package/sd/e200-sd.img')
    elif failure.startswith('vendor'):
        boot = (work / 'vendor/system_top.bit').read_bytes()
        if failure == 'vendor-bytes':
            (work / 'vendor/system_top.bit').write_bytes(boot[:-1] + b'X')
        else:
            image = (work / 'package/sd/e200-sd.img').read_bytes()
            image = image.replace(boot, bytes(len(boot))) if failure == 'vendor-missing-from-image' else image + boot
            (work / 'package/sd/e200-sd.img').write_bytes(image)
            p = work / 'package/sd/manifest.json'
            p.write_text(json.dumps({'artifacts': {'e200-sd.img': {
                'bytes': len(image), 'sha256': hashlib.sha256(image).hexdigest()}}}))
    else:
        p = work / 'package/build-manifest.json'
        q = json.loads(p.read_text()); q['source_files']['configs/release.lock.json'] = '0' * 64
        p.write_text(json.dumps(q))
    with pytest.raises(ValueError):
        bundle.prepare(work, out, TAG, COMMIT)
    assert not out.exists()
    assert not out.exists()


@pytest.mark.parametrize('tag', ['--draft=false', '../escape', 'a..b', 'a.lock', 'a.', '$(id)', 'a\nb'])
def test_invalid_release_tags_are_rejected(tag):
    with pytest.raises(ValueError):
        bundle.validate_identity(tag, COMMIT)


@pytest.mark.parametrize('remote_error', [None, 'missing', 'digest', 'published'])
def test_upload_is_always_draft_and_exact_commit(inputs, monkeypatch, remote_error):
    work, out, _ = inputs
    bundle.prepare(work, out, TAG, COMMIT)
    monkeypatch.setattr(draft, 'optional', lambda endpoint: None)
    monkeypatch.setattr(draft, 'sleep', lambda seconds: None)
    calls = []
    def gh(*args):
        calls.append(args)
        if args[0] == 'release':
            return 'draft URL'
        if not any(c[:2] == ('release', 'create') for c in calls):
            return '[[]]'
        release = {'tag_name': TAG, 'draft': True, 'prerelease': True, 'target_commitish': COMMIT,
            'html_url': 'draft URL', 'assets': [dict(name=p.name, size=p.stat().st_size,
            digest='sha256:' + bundle.digest(p)) for p in sorted(out.iterdir())]}
        if remote_error == 'missing': release['assets'].pop()
        if remote_error == 'digest': release['assets'][0]['digest'] = 'sha256:' + '0' * 64
        if remote_error == 'published': release['draft'] = False
        return json.dumps([[release]])
    monkeypatch.setattr(draft, 'gh', gh)
    if remote_error:
        with pytest.raises(RuntimeError): draft.upload('owner/repo', TAG, COMMIT, out)
    else:
        draft.upload('owner/repo', TAG, COMMIT, out)
    create = next(c for c in calls if c[:2] == ('release', 'create'))
    assert '--draft' in create and '--prerelease' in create and '--latest=false' in create
    assert create[create.index('--target') + 1] == COMMIT


def test_existing_tag_never_creates_a_release(monkeypatch):
    monkeypatch.setattr(draft, 'optional', lambda endpoint: {'ref': 'existing'})
    with pytest.raises(ValueError, match='already exists'):
        draft.check('owner/repo', TAG, COMMIT)


def test_changed_asset_never_reaches_upload(inputs, monkeypatch):
    work, out, _ = inputs
    bundle.prepare(work, out, TAG, COMMIT)
    (out / 'e200-sd-novendor.img.xz').write_bytes(b'changed')
    monkeypatch.setattr(draft, 'optional', lambda endpoint: None)
    def gh(*args):
        assert args[0] == 'api', 'Must not upload'
        return '[[]]'
    monkeypatch.setattr(draft, 'gh', gh)
    with pytest.raises(ValueError, match='checksum mismatch'):
        draft.upload('owner/repo', TAG, COMMIT, out)


def test_api_auth_failure_is_not_treated_as_absent_tag(monkeypatch):
    monkeypatch.setattr(draft.subprocess, 'run', lambda *args, **kwargs:
                        SimpleNamespace(returncode=1, stderr='Forbidden (HTTP 403)'))
    with pytest.raises(RuntimeError, match='API check failed'):
        draft.optional('repos/owner/repo/git/ref/tags/new')


def test_existing_draft_without_git_tag_is_rejected(monkeypatch):
    monkeypatch.setattr(draft, 'optional', lambda endpoint: None)
    monkeypatch.setattr(draft, 'gh', lambda *args: json.dumps([[{'tag_name': TAG, 'draft': True}]]))
    with pytest.raises(ValueError, match='already exists'):
        draft.check('owner/repo', TAG, COMMIT)


def test_wrong_release_commit_never_reaches_upload(inputs, monkeypatch):
    work, out, _ = inputs
    bundle.prepare(work, out, TAG, COMMIT)
    monkeypatch.setattr(draft, 'optional', lambda endpoint: None)
    def gh(*args):
        assert args[0] == 'api', 'Must not upload'
        return '[[]]'
    monkeypatch.setattr(draft, 'gh', gh)
    with pytest.raises(ValueError, match='identity differ'):
        draft.upload('owner/repo', TAG, '2' * 40, out)


def test_workflow_cli_refuses_a_feature_branch_before_network():
    env = dict(os.environ, GITHUB_DEFAULT_BRANCH='main', GITHUB_REF='refs/heads/feature', GITHUB_SHA=COMMIT)
    result = subprocess.run([sys.executable, str(ROOT / 'scripts/package/release-draft.py'),
                            '--repo', 'owner/repo', '--tag', TAG, '--commit', COMMIT],
                            env=env, capture_output=True, text=True)
    assert result.returncode != 0
    assert 'Run this workflow from the default branch' in result.stderr


def remote_release(out, **changes):
    release = {'tag_name': TAG, 'draft': True, 'prerelease': True, 'target_commitish': COMMIT,
               'html_url': 'draft URL', 'assets': [dict(name=p.name, size=p.stat().st_size,
               digest='sha256:' + bundle.digest(p)) for p in sorted(out.iterdir())]}
    release.update(changes)
    return release


def test_upload_waits_for_a_lagging_release_list(inputs, monkeypatch, capsys):
    work, out, _ = inputs
    bundle.prepare(work, out, TAG, COMMIT)
    monkeypatch.setattr(draft, 'optional', lambda endpoint: None)
    slept = []
    monkeypatch.setattr(draft, 'sleep', slept.append)
    lists = []
    def gh(*args):
        if args[0] == 'release':
            return 'draft URL'
        lists.append(args)
        # Preflight, then two stale listings after create, then the draft.
        if len(lists) <= 3:
            return '[[]]'
        return json.dumps([[remote_release(out)]])
    monkeypatch.setattr(draft, 'gh', gh)
    draft.upload('owner/repo', TAG, COMMIT, out)
    assert slept == list(draft.VERIFY_DELAYS[:2])
    assert 'no release with this tag is listed yet' in capsys.readouterr().out


def test_upload_failure_names_the_failed_condition(inputs, monkeypatch):
    work, out, _ = inputs
    bundle.prepare(work, out, TAG, COMMIT)
    monkeypatch.setattr(draft, 'optional', lambda endpoint: None)
    monkeypatch.setattr(draft, 'sleep', lambda seconds: None)
    created = []
    def gh(*args):
        if args[0] == 'release':
            created.append(args)
            return 'draft URL'
        if not created:
            return '[[]]'
        return json.dumps([[remote_release(out, target_commitish='main')]])
    monkeypatch.setattr(draft, 'gh', gh)
    with pytest.raises(RuntimeError, match='target is main, expected ' + COMMIT):
        draft.upload('owner/repo', TAG, COMMIT, out)


@pytest.mark.parametrize('remote_error', [None, 'digest:SHA256SUMS', 'digest:QUICKSTART.md',
                                          'published', 'manifest'])
def test_verify_only_checks_an_existing_draft_without_writes(inputs, monkeypatch, remote_error):
    work, out, _ = inputs
    bundle.prepare(work, out, TAG, COMMIT)
    monkeypatch.setattr(draft, 'sleep', lambda seconds: None)
    calls = []
    def gh(*args):
        calls.append(args)
        if args[:2] == ('release', 'download'):
            folder = Path(args[args.index('--dir') + 1])
            for name in ('SHA256SUMS', 'release-manifest.json'):
                (folder / name).write_bytes((out / name).read_bytes())
            if remote_error == 'manifest':
                (folder / 'release-manifest.json').write_text('{}')
            return ''
        assert args[0] == 'api', 'Must not write'
        release = remote_release(out)
        if remote_error and remote_error.startswith('digest:'):
            name = remote_error.split(':', 1)[1]
            asset = next(a for a in release['assets'] if a['name'] == name)
            asset['digest'] = 'sha256:' + '0' * 64
        if remote_error == 'published':
            release['draft'] = False
        return json.dumps([[release]])
    monkeypatch.setattr(draft, 'gh', gh)
    if remote_error:
        with pytest.raises((RuntimeError, ValueError)):
            draft.verify('owner/repo', TAG, COMMIT)
    else:
        assert draft.verify('owner/repo', TAG, COMMIT)['draft']
    assert not any(c[:2] in {('release', 'create'), ('release', 'upload'), ('release', 'edit')}
                   for c in calls)


@pytest.mark.parametrize('missing', ['package-license', 'glibc-notice', 'kernel-archive'])
def test_missing_license_text_stops_the_release(inputs, missing):
    work, out, _ = inputs
    source = work / 'package/source-materials'
    if missing == 'package-license':
        (source / 'buildroot-legal-info/licenses/busybox-1.38.0/LICENSE').unlink()
    elif missing == 'glibc-notice':
        tar_with(source / 'arm-gnu-toolchain-src-snapshot-15.2.rel1.tar.xz',
                 {'./gcc/COPYING3': b'x', './gcc/COPYING.RUNTIME': b'x'}, 'w:xz')
    else:
        (source / 'kernel.tar.gz').unlink()
    (source / 'inventory.json').write_text(json.dumps({'project_commit': COMMIT, 'files': {
        p.relative_to(source).as_posix(): bundle.digest(p) for p in sorted(source.rglob('*'))
        if p.is_file() and p.name != 'inventory.json'}}))
    with pytest.raises(ValueError):
        bundle.prepare(work, out, TAG, COMMIT)
    assert not out.exists()
