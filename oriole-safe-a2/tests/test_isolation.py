import unittest,sys,struct
from pathlib import Path
from importlib.util import spec_from_file_location,module_from_spec

class Isolation(unittest.TestCase):
    def test_no_policy_or_real_storage(self):
        for d in ('oriole-fingerprint','oriole-gnss'):
            root=Path('components')/d
            for s in (root/'src').iterdir():
                if s.is_file():
                    self.assertNotRegex(s.read_text(),r'/selinux/load|dummy\.pol|/dev/bsg|/dev/disk/by-partlabel/persist')
            for unit in (root/'systemd').glob('*.service'):
                for directive in ['DynamicUser=yes','PrivateDevices=yes','PrivateNetwork=yes','ExecStart=/bin/false']:
                    self.assertIn(directive,unit.read_text())
            self.assertIn('exit 77',(root/'Makefile').read_text())
        self.assertFalse(Path('components/oriole-android-parts/data/dummy.pol').exists())

    def test_only_synthetic_reads(self):
        spec=spec_from_file_location('model','components/oriole-fingerprint/src/storage.py')
        mod=module_from_spec(spec)
        spec.loader.exec_module(mod)
        s=mod.Snapshot({7:b'fixture'})
        self.assertEqual(s.handle(8,struct.pack('<IIQ',7,2,1)),(0,b'ix'))
        for code in (2,4,6,10,14,16,30,62):
            self.assertEqual(s.handle(code,b''),(5,b''))
