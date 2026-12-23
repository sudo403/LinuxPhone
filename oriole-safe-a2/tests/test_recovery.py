import json,os,subprocess,sys,tempfile,unittest
from pathlib import Path
from safe.installer import Stop,STOCK,digest,BL,RADIO,plan
from safe.recovery import DYNAMIC,check_reference
from safe.journal import Journal

class Recovery(unittest.TestCase):
    def test_stock_set(self):
        class MockZip(dict):
            names=dict.keys
            read=dict.__getitem__
        z=MockZip({k+'.img':k.encode() for k in (*STOCK,*DYNAMIC,'super_empty','system_other')})
        stock={k:[len(k),digest(k.encode())] for k in STOCK}
        z['android-info.txt']=('require version-baseband='+RADIO+'\nrequire board=slider|whitefin|oriole|raven\nrequire version-bootloader='+BL).encode()
        z['fastboot-info.txt']=b'''# fastboot-info for oriole
version 1
flash boot
flash dtbo
flash pvmfw
flash vendor_boot
flash --apply-vbmeta vbmeta
flash vbmeta_system
flash vbmeta_vendor
reboot fastboot
update-super
flash system
flash system_ext
flash product
flash vendor
flash vendor_dlkm
flash --slot-other system system_other.img
if-wipe erase userdata
if-wipe erase metadata'''
        self.assertFalse(check_reference(z,stock)['executable'])
        for name in z:
            copy=MockZip(z)
            if name[:-4] in STOCK or name.endswith('.txt'):
                copy[name]+=b'!'
            else:
                del copy[name]
            with self.assertRaises(Stop):
                check_reference(copy,stock)
        self.assertFalse(any(s.startswith('restore:') for s in plan(True)))

    def test_real_entrypoint(self):
        with tempfile.TemporaryDirectory() as t:
            cmd=[sys.executable,'-m','safe.installer']
            for mode in ('install','recover'):
                path=Path(t)/mode
                x=subprocess.check_output(cmd+['plan']+(['--recovery-plan'] if mode=='recover' else []))
                token=mode+':'+json.loads(x)['digest']
                for error in ('unqualified transaction','existing session'):
                    res=subprocess.run(cmd+[mode,'--state',path,'--approval',token],capture_output=True,text=True)
                    self.assertNotEqual(res.returncode,0)
                    self.assertIn('STOP: '+error,res.stderr)
                    self.assertNotIn('Traceback',res.stderr)
                self.assertIn(('error','Stop'),Journal.audit(path))
