from unittest import TestCase
from safe.first_probe import files, Stop, ROOT, NAMES
import json

class Timer(TestCase):
    def test_only_boot_changes(self):
        base=json.loads((ROOT/'lab/avb/images.json').read_text())
        seen={base['boot.img'][0]}
        for sec in (7,27,43):
            m=json.loads((ROOT/f'lab/timer/images-{sec}.json').read_text())
            self.assertEqual(set(m),NAMES)
            self.assertEqual({n for n in NAMES if m[n]!=base[n]},{'boot.img'})
            self.assertEqual(m['boot.img'][1],67108864)
            self.assertNotIn(m['boot.img'][0],seen)
            seen.add(m['boot.img'][0])

    def test_conflicting_pins(self):
        for bad in ({'timer':27,'second':True},{'timer':43,'avb_probe':True},{'timer':7,'avb_probe':True},{'timer':0},{'timer':28}):
            with self.assertRaises(Stop):
                files(ROOT,**bad)
