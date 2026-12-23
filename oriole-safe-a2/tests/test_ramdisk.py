import os, gzip, unittest, subprocess, tempfile
from pathlib import Path
from safe.ramdisk import verify,ramdisk,digest,INIT,KEY
from safe.installer import Stop

class Init(unittest.TestCase):
    def test_build(self):
        path=Path(os.environ.get('ORIOLE_DIAG',Path.home()/'Apps/LinuxPhone/diagnostic-inputs'))
        data=ramdisk(verify(path))
        self.assertEqual(data,ramdisk(verify(path)))
        self.assertEqual(digest(data),'a72f295c862d033823b13a31fe00099b5fdf84d841643ccc9f3c0743ba396449')
        names=subprocess.check_output(['cpio','-it','--quiet'],input=gzip.decompress(data))
        self.assertEqual(names.split(),b'dev bin sys proc dev/console bin/busybox init'.split())
        subprocess.run(['sh','-n',INIT],check=True)
        script=INIT.read_text()
        self.assertEqual(script.count('mount '),script.count('ro,nosuid,nodev,noexec'))
        for word in ('eval ','/dev/block','switch_root','reboot','poweroff','modprobe','exec sh'):
            self.assertNotIn(word,script)
    def test_bad_pin(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp)/KEY).write_bytes(b'x')
            with self.assertRaises(Stop):
                verify(Path(tmp))
