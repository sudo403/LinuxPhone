import unittest,tempfile
from pathlib import Path
from safe.fixtures import lab_facts
from safe.transaction import MemoryDevice,stage,simulate,digest,Stop
from safe.journal import Journal

class Faults(unittest.TestCase):
    def test_stop_and_never_replay(self):
        data={'boot_b':b'kernel','vendor_boot_b':b'vendor'}
        for part in data:
            for fault in ['disconnected','partial','power','ambiguous','identity']:
                with self.subTest(part=part,fault=fault), tempfile.TemporaryDirectory() as t:
                    d=MemoryDevice(lab_facts(),(part,fault))
                    j=Journal(Path(t)/'op')
                    with self.assertRaises((Stop,InterruptedError)):
                        stage(d,'fixed',data,{k:digest(b) for k,b in data.items()},j)
                    self.assertEqual(d.calls[-1],part)
                    self.assertEqual(d.facts['slot'],'a')
                    with self.assertRaises(Stop):
                        Journal.audit(j.path)
                    with self.assertRaises(Stop):
                        Journal(j.path)
    def test_no_switch_even_after_readback(self):
        self.assertEqual(simulate()[-1],['staged','inactive only'])
        d=MemoryDevice(lab_facts())
        with self.assertRaises(Stop):
            d.activate('b')
        with self.assertRaises(Stop):
            d.write('devinfo',b'')
        self.assertFalse(d.calls)
