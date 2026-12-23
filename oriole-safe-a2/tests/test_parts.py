import json,tempfile, unittest
from pathlib import Path
from safe.compare import Factory,PARTS, digest
from oriole_android_parts.factory import FactoryError

class Parts(unittest.TestCase):
    def test_pinned_a2(self):
        a,b=[json.loads(Path('evidence/A%d-index.json'%n).read_text()) for n in (1,2)]
        self.assertEqual(a['elf'],b['elf'])
        self.assertEqual(len(a['elf']),1033)
        self.assertEqual(a['refs'],b['refs'])
        changed={k for k,v in b['items'].items() if a['items'][k]!=v}
        self.assertEqual(changed&set(a['refs']),{'vendor:/firmware/cs40l20.bin','vendor:/build.prop'})
        self.assertEqual(b['boot'],json.loads(Path('evidence/stock.json').read_text()))
        spec=json.loads((PARTS/'manifest/factory.json').read_text())
        self.assertEqual(spec['build'],'CP3A.261005.002.A2')
        from safe.installer import FACTORY,INNER
        self.assertEqual([spec[k]['sha256'] for k in ('factory_zip','image_zip')],[FACTORY,INNER])
    def test_wrong_size_or_wrong_hash(self):
        with tempfile.TemporaryDirectory() as t:
            tmp=Path(t)/'bad'
            tmp.write_bytes(b'not a zip')
            for size in (8,9):
                entry=dict(size=size,sha256=digest(b'other'))
                with self.assertRaises(FactoryError):
                    Factory(tmp,dict(factory_zip=entry,image_zip=entry))
    def test_only_pinned_helpers(self):
        from oriole_android_parts.cli import Prebuilt,BuildError
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'helper'
            path.write_bytes(b'ok')
            spec={'files':{'helper':{'sha256':digest(b'ok')}}}
            checked=Prebuilt(t,spec,None)
            path.write_bytes(b'bad')
            self.assertEqual(checked.get('helper'),b'ok')
            for value in (t,'https://invalid/'):
                with self.assertRaises(BuildError):
                    Prebuilt(value,spec,None)
