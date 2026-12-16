import hashlib
import importlib.util
import lzma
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


def test_xz_sidecar_is_checked_against_the_compressed_file(tmp_path):
    data = b'image contents' * 100
    image = tmp_path / 'e200-sd.img.xz'
    with lzma.open(image, 'wb') as handle:
        handle.write(data)
    image.with_suffix('.xz.sha256').write_text(hashlib.sha256(image.read_bytes()).hexdigest() + '  e200-sd.img.xz\n')
    path, digest = flash.decompress_image(image, tmp_path)
    assert path.read_bytes() == data
    assert digest == hashlib.sha256(data).hexdigest()


def test_xz_sidecar_mismatch_is_rejected(tmp_path):
    image = tmp_path / 'e200-sd.img.xz'
    with lzma.open(image, 'wb') as handle:
        handle.write(b'data')
    image.with_suffix('.xz.sha256').write_text('0' * 64 + '\n')
    try:
        flash.decompress_image(image, tmp_path)
    except SystemExit:
        pass
    else:
        raise AssertionError('bad compressed sidecar accepted')


def test_linux_tree_rejects_a_disk_whose_partition_hosts_root():
    tree = [{'name': 'sda', 'type': 'disk', 'rm': True, 'tran': 'usb', 'pkname': None,
             'mountpoint': None, 'size': '1000', 'model': 'USB', 'serial': '1',
             'children': [{'name': 'sda1', 'type': 'part', 'pkname': 'sda',
                           'mountpoint': '/', 'size': '900'}]}]
    info = flash.linux_info_from_tree(tree, '/dev/sda')
    assert info['mount'] == '/'


def test_linux_tree_accepts_a_removable_data_disk():
    tree = [{'name': 'sdb', 'type': 'disk', 'rm': True, 'tran': 'usb', 'pkname': None,
             'mountpoint': None, 'size': '1000', 'model': 'card', 'serial': '2',
             'children': [{'name': 'sdb1', 'type': 'part', 'pkname': 'sdb',
                           'mountpoint': '/media/card', 'size': '900'}]}]
    info = flash.linux_info_from_tree(tree, '/dev/sdb')
    assert info['mount'] == ''


def test_linux_tree_accepts_the_plain_root_disk_but_flags_partition():
    tree = [{'name': 'sda', 'type': 'disk', 'pkname': None, 'mountpoint': None},
            {'name': 'sda1', 'type': 'part', 'pkname': 'sda', 'mountpoint': '/'}]
    assert flash.linux_info_from_tree(tree, '/dev/sda')['mount'] == '/'
