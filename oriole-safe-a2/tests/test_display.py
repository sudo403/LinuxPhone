import json
from unittest import TestCase
from safe.first_probe import files,ROOT,NAMES,Stop
from safe.prepare import configure

class Display(TestCase):
    def test_pins_and_selector(self):
        new=json.loads((ROOT/'lab/display/images.json').read_text())
        old=json.loads((ROOT/'lab/timer/images-7.json').read_text())
        self.assertEqual(set(new),NAMES)
        self.assertEqual({key for key in new if new[key]!=old[key]},{'boot.img'})
        self.assertEqual(new['boot.img'][1],67108864)
        for args in ({'second':True},{'avb_probe':True},{'timer':7},{'timer':0}):
            with self.assertRaisesRegex(Stop,'ambiguous kit'):
                files(ROOT,display_usb=True,**args)

    def test_diagnostic_config(self):
        cfg=configure(json.loads((ROOT/'profiles/diagnostic.json').read_text())['config'])
        for name in ('EXYNOS_MBOX','DRM_GS101','DRM_PANEL_SAMSUNG_S6E3FC3','DRM_SIMPLEDRM',
                     'MODULE_SIG_FORCE','USB_CONFIGFS_ACM','USB_DWC3'):
            self.assertIn('CONFIG_'+name+'=y\n',cfg)
        for name in ('DEVMEM','PHY_SAMSUNG_UFS','SCSI_UFSHCD','USB_DUMMY_HCD','PSTORE','USB_CONFIGFS_MASS_STORAGE'):
            self.assertNotRegex(cfg,r'(?m)^CONFIG_'+name+'=[my]$')
