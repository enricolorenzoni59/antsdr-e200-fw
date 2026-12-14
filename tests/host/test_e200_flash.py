import hashlib
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('e200_flash', ROOT / 'scripts/flash/e200-flash.py')
flash = importlib.util.module_from_spec(spec)
spec.loader.exec_module(flash)


def test_configuration_text():
    assert flash.e200_cfg_text('1r1t') == 'e200_2r2t=0\n'
    assert flash.e200_cfg_text('2r2t') == 'e200_2r2t=1\n'


def test_sha256_file(tmp_path):
    data = b'e200' * 1000
    path = tmp_path / 'image.bin'
    path.write_bytes(data)
    assert flash.sha256_file(path) == hashlib.sha256(data).hexdigest()
    assert flash.sha256_file(path, limit=4) == hashlib.sha256(data[:4]).hexdigest()


def test_decompress_plain_image_and_hash(tmp_path):
    data = b'\x00' * 4096
    image = tmp_path / 'e200-sd.img'
    image.write_bytes(data)
    image.with_suffix('.img.sha256').write_text(hashlib.sha256(data).hexdigest() + '  e200-sd.img\n')
    path, digest = flash.decompress_image(image, tmp_path)
    assert path == image
    assert digest == hashlib.sha256(data).hexdigest()


def test_decompress_rejects_bad_hash(tmp_path):
    image = tmp_path / 'e200-sd.img'
    image.write_bytes(b'data')
    image.with_suffix('.img.sha256').write_text('0' * 64 + '\n')
    try:
        flash.decompress_image(image, tmp_path)
    except SystemExit as exc:
        assert 'does not match' in str(exc)
    else:
        raise AssertionError('bad hash accepted')


def test_configurations_are_documented():
    assert set(flash.CONFIGURATIONS) == {'1r1t', '2r2t'}
    for text, _ in flash.CONFIGURATIONS.values():
        assert text.startswith('e200_2r2t=')
