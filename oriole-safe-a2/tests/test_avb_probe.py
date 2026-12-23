from unittest import TestCase
import json
from safe.first_probe import ROOT, files, Stop, NAMES, ABL_LIMIT
class AvbProbe(TestCase):
    def test_only_boot_changes(self):
        first,dev=[json.loads((ROOT/'lab'/k/'images.json').read_text()) for k in ('first','avb')]
        self.assertEqual(set(dev),NAMES)
        self.assertEqual({n for n in NAMES if first[n]!=dev[n]},{'boot.img'})
        self.assertEqual(dev['boot.img'][1],64*1024**2)
        self.assertLess(dev['boot.img'][1],ABL_LIMIT)

    def test_conflicting_pins(self):
        with self.assertRaises(Stop):
            files(ROOT,second=True,avb_probe=True)
