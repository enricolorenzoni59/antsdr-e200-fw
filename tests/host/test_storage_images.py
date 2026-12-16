import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

path = Path(__file__).resolve().parents[2]/'scripts/package/storage-images.py'
spec = importlib.util.spec_from_file_location('storage_images', path)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class StorageImageTests(unittest.TestCase):
    def test_normal_boot_uses_initramfs_device_setup(self):
        args = mod.BOOTARGS.split()
        self.assertEqual([x for x in args if x.startswith("rdinit=")], ["rdinit=/init"])
        self.assertIn("panic=0", args)

    def test_iq24_opt_in_preserves_normal_boot_and_storage_policy(self):
        standard = set(mod.profile_bootargs('standard').split())
        iq24 = set(mod.profile_bootargs('iq24').split())
        self.assertEqual(standard - iq24, {'maxcpus=1'})
        self.assertEqual(iq24 - standard, {'maxcpus=2', 'industrialio_buffer_dma.cached_rx=1'})
        self.assertIn('rdinit=/init', iq24)
        with self.assertRaises(ValueError):
            mod.profile_bootargs('typo')

    def test_firmware_padding_preserves_prefix(self):
        with patch.object(mod, 'FLASH_CAPACITY', 16):
            result = mod.partition_payload(b'FIT')
        self.assertEqual(result, b'FIT' + b'\xff'*13)

    def test_exact_partition_limit(self):
        with patch.object(mod, 'FLASH_CAPACITY', 4):
            self.assertEqual(mod.partition_payload(b'1234'), b'1234')
            with self.assertRaises(ValueError):
                mod.partition_payload(b'12345')

    def test_fit_corruption_rejected(self):
        payload = b'kernel'
        props = {('/images/linux_kernel@1','data'):payload,
                 ('/images/linux_kernel@1/hash@1','algo'):b'sha256\0',
                 ('/images/linux_kernel@1/hash@1','value'):bytes(32)}
        with patch.object(mod.ram, 'fdt_properties', return_value=(set(),props,[])):
            with self.assertRaisesRegex(ValueError,'SHA-256 mismatch'):
                mod.verify_fit(b'fake',{'linux_kernel@1':payload})


    def fit_props(self, extra_fpga_config=None):
        payload = b'bits'
        props = {('/images/fpga@1', 'data'): payload,
                 ('/images/fpga@1/hash@1', 'algo'): b'sha256\0',
                 ('/images/fpga@1/hash@1', 'value'): bytes.fromhex(mod.ram.sha(payload)),
                 ('/configurations', 'default'): b'config@0\0'}
        configs = {'config@0': ('fdt@1', True), 'config@1': ('fdt@1', False),
                   'config@2': ('fdt@2', False), 'config@3': ('fdt@2', True)}
        for config, (fdt, has_fpga) in configs.items():
            base = '/configurations/' + config
            props[(base, 'kernel')] = b'linux_kernel@1\0'
            props[(base, 'fdt')] = fdt.encode() + b'\0'
            props[(base, 'ramdisk')] = b'ramdisk@1\0'
            if has_fpga or config == extra_fpga_config:
                props[(base, 'fpga')] = b'fpga@1\0'
        return payload, props

    def test_sd_configuration_leaves_the_fpga_to_fpga_loadb(self):
        # bootm would program our compressed bitstream as partial; the SD U-Boot loads
        # it with fpga loadb and boots a config without the FPGA, which must not load it.
        payload, props = self.fit_props(extra_fpga_config='config@1')
        with patch.object(mod.ram, 'fdt_properties', return_value=(set(), props, [])):
            with self.assertRaisesRegex(ValueError, 'must not load the FPGA'):
                mod.verify_fit(b'fake', {'fpga@1': payload})
        payload, props = self.fit_props(extra_fpga_config='config@2')
        with patch.object(mod.ram, 'fdt_properties', return_value=(set(), props, [])):
            with self.assertRaisesRegex(ValueError, 'must not load the FPGA'):
                mod.verify_fit(b'fake', {'fpga@1': payload})
        payload, props = self.fit_props()
        with patch.object(mod.ram, 'fdt_properties', return_value=(set(), props, [])):
            mod.verify_fit(b'fake', {'fpga@1': payload})


    def test_only_the_pinned_u_boot_build_is_packaged(self):
        import json, tempfile
        pins = json.loads((path.parents[2] / 'configs/u-boot.lock.json').read_text())['outputs']
        self.assertEqual(set(pins), {'boot.bin', 'u-boot.img'})
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / 'boot.bin').write_bytes(b'unpinned spl')
            (folder / 'u-boot.img').write_bytes(b'unpinned u-boot')
            with self.assertRaisesRegex(ValueError, 'boot.bin does not match'):
                mod.u_boot_files(folder)
            with patch.object(mod.ram, 'sha', side_effect=lambda data: {
                    b'unpinned spl': pins['boot.bin'], b'unpinned u-boot': pins['u-boot.img']}[data]):
                files = mod.u_boot_files(folder)
            self.assertEqual(files, {'BOOT.bin': b'unpinned spl', 'u-boot.img': b'unpinned u-boot'})


if __name__ == '__main__': unittest.main()
