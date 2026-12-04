"""The end-user assembler restores vendor files only into the exact tested image."""
import hashlib
import importlib.util
import json
import lzma
from pathlib import Path
import subprocess
import sys
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'scripts/package/e200-sd-assemble.py'
spec = importlib.util.spec_from_file_location('assembler', SCRIPT)
assembler = importlib.util.module_from_spec(spec)
spec.loader.exec_module(assembler)


def sha(data):
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def release(tmp_path):
    boot, bit = b'boot' * 1000, b'bits' * 900
    image = b'head' * 256 + boot + b'gap!' * 16 + bit + b'tail' * 32
    redacted = image.replace(boot, bytes(len(boot))).replace(bit, bytes(len(bit)))
    archive = tmp_path / 'e200.zip'
    with zipfile.ZipFile(archive, 'w') as z:
        z.writestr('e200/build_sdimg/BOOT.bin', boot)
        z.writestr('e200/build/system_top.bit', bit)
        z.writestr('e200/build/sdk/hw/system_top.bit', b'other copy')
    files = [{'member': 'build_sdimg/BOOT.bin', 'size': len(boot), 'sha256': sha(boot), 'offset': image.index(boot)},
             {'member': 'build/system_top.bit', 'size': len(bit), 'sha256': sha(bit), 'offset': image.index(bit)}]
    plan = {'image': {'bytes': len(image), 'sha256': sha(image)}, 'redacted_sha256': sha(redacted),
            'vendor': {'release': 'v0.39', 'source_url': 'https://example.invalid/e200.zip',
                       'archive_sha256': sha(archive.read_bytes()), 'files': files}}
    (tmp_path / 'e200-sd-assembly.json').write_text(json.dumps(plan))
    with lzma.open(tmp_path / 'e200-sd-novendor.img.xz', 'wb') as f:
        f.write(redacted)
    return tmp_path, image


def run(folder, *args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=folder, capture_output=True, text=True)


def test_assembles_the_tested_image_from_a_local_archive(release):
    folder, image = release
    result = run(folder, '--vendor-zip', 'e200.zip')
    assert result.returncode == 0, result.stderr
    assert (folder / 'e200-sd.img').read_bytes() == image


@pytest.mark.parametrize('failure', ['archive', 'image', 'existing-output'])
def test_any_mismatch_leaves_no_image(release, failure):
    folder, _ = release
    if failure == 'archive':
        with zipfile.ZipFile(folder / 'e200.zip', 'a') as z:
            z.writestr('extra', b'x')
    elif failure == 'image':
        with lzma.open(folder / 'e200-sd-novendor.img.xz', 'wb') as f:
            f.write(b'something else')
    else:
        (folder / 'e200-sd.img').write_bytes(b'keep me')
    result = run(folder, '--vendor-zip', 'e200.zip')
    assert result.returncode != 0
    if failure == 'existing-output':
        assert (folder / 'e200-sd.img').read_bytes() == b'keep me'
    else:
        assert not (folder / 'e200-sd.img').exists()


def test_wrong_vendor_file_is_rejected(release):
    folder, _ = release
    plan = json.loads((folder / 'e200-sd-assembly.json').read_text())
    with zipfile.ZipFile(folder / 'e200.zip') as z:
        blobs = {e['member']: z.read('e200/' + e['member']) for e in plan['vendor']['files']}
    redacted = lzma.open(folder / 'e200-sd-novendor.img.xz').read()
    blobs['build/system_top.bit'] = b'x' * len(blobs['build/system_top.bit'])
    with pytest.raises(ValueError, match='differs from the tested image'):
        assembler.assemble(redacted, plan, blobs)
