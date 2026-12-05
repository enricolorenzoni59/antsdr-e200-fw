"""The committed Zynq board init matches its recorded provenance and the measured board."""
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
BOARD = ROOT / 'board/antsdr-e200/u-boot'
spec = importlib.util.spec_from_file_location('ps7', ROOT / 'scripts/build/extract-ps7-init.py')
ps7 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ps7)
RECORD = json.loads((BOARD / 'ps7_init.json').read_text())


def test_committed_files_match_the_record():
    for entry in RECORD['files']:
        assert hashlib.sha256((BOARD / entry['name']).read_bytes()).hexdigest() == entry['sha256']


def test_files_carry_the_gpl_notice():
    for entry in RECORD['files']:
        head = (BOARD / entry['name']).read_text()[:1000]
        assert 'GNU General Public License' in head and 'either version 2' in head


def test_pll_multipliers_match_the_board_baseline():
    # docs/boot-baseline.md: 33.333 MHz input; ARM 1333.3, DDR 1066.7, IO 1000.0 MHz.
    source = (BOARD / 'ps7_init_gpl.c').read_text()
    fdivs = re.findall(r'PLL_FDIV = (0x[0-9a-fA-F]+)', source)
    assert [int(v, 16) for v in fdivs[:3]] == [40, 32, 30]


def fake_archive(tmp_path, files, xsa_name='e200/build/system_top.xsa'):
    xsa = io.BytesIO()
    with zipfile.ZipFile(xsa, 'w') as x:
        for name, data in files.items():
            x.writestr(name, data)
    archive = tmp_path / 'e200.zip'
    with zipfile.ZipFile(archive, 'w') as z:
        z.writestr(xsa_name, xsa.getvalue())
    record = {'archive_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
              'xsa_member': 'build/system_top.xsa',
              'xsa_sha256': hashlib.sha256(xsa.getvalue()).hexdigest(),
              'files': [{'name': n, 'sha256': hashlib.sha256(d).hexdigest()} for n, d in files.items()]}
    return archive, record


def test_extract_checks_every_hash(tmp_path):
    files = {'ps7_init_gpl.c': b'c', 'ps7_init_gpl.h': b'h'}
    archive, record = fake_archive(tmp_path, files)
    assert ps7.extract(archive, record) == files
    for key, bad in (('archive_sha256', '0' * 64), ('xsa_sha256', '0' * 64)):
        with pytest.raises(ValueError):
            ps7.extract(archive, dict(record, **{key: bad}))
    wrong = dict(record, files=[{'name': 'ps7_init_gpl.c', 'sha256': '0' * 64}])
    with pytest.raises(ValueError):
        ps7.extract(archive, wrong)


@pytest.mark.skipif('E200_VENDOR_ZIP' not in os.environ, reason='set E200_VENDOR_ZIP to the official e200.zip')
def test_committed_files_match_the_vendor_archive():
    for name, data in ps7.extract(os.environ['E200_VENDOR_ZIP'], RECORD).items():
        assert (BOARD / name).read_bytes() == data
