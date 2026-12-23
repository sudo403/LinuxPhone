import os,subprocess,unittest
from pathlib import Path
from safe.lab_dt import unpack,table,IDS
from safe.installer import Stop

class Lab(unittest.TestCase):
    def test_overlay_table(self):
        import struct
        fake=struct.pack('>II',0xd00dfeed,48)+bytes(40)
        items=[fake]*18
        buf=table(items)
        self.assertEqual(unpack(buf),items)
        for offset in (0,4,8,12,16,20,24,28,32,36,40,44,608):
            bad=bytearray(buf)
            bad[offset]^=1
            with self.assertRaises(Stop):
                unpack(bad)
        with self.assertRaises(Stop):
            unpack(buf[:-1])

    def test_no_raw_mount(self):
        for p in ['lab/ram-init','lab/external']:
            subprocess.run(['sh','-n',p],check=True)
            script="\n".join(line for line in Path(p).read_text().splitlines() if not line.lstrip().startswith("#"))
            self.assertNotRegex(script,r'devinfo|boot_lun_enabled|/dev/sd[a-z]|mmcblk0|\breboot\b|\bpoweroff\b|^exec sh$')
        s=Path('lab/external').read_text()
        self.assertIn('ro,noload /dev/dm-0',s)
        self.assertIn('verity 1 $id $id',s)
        self.assertIn('stop not-usb',s)
        self.assertIn('--setro',s)
        self.assertIn('stop multiple',s)

    def test_image_guards(self):
        import struct
        from safe.lab_images import check_vendor,check_boot,external,cpio
        with self.assertRaises(Stop):
            cpio({'../init':b''})
        with self.assertRaises(Stop):
            external('Root hash: incorrect')
        with self.assertRaises(Stop):
            check_vendor(b'ANDROID!'+bytes(4096),b'',b'',b'','')
        kern=bytes.fromhex('02214c18')+b'test'
        data=bytearray(8192)
        struct.pack_into('<8s9I',data,0,b'ANDROID!',len(kern),0,0,1584,0,0,0,0,4)
        data[4096:4104]=kern
        check_boot(data,kern)
        for i in (0,8,12,20,40,1580,4096,8191):
            bad=bytearray(data)
            bad[i]^=1
            with self.assertRaises(Stop):
                check_boot(bad,kern)
