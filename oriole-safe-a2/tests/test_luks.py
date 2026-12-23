import os,tempfile,unittest,subprocess
from pathlib import Path
from safe.luks import create,Stop

class Storage(unittest.TestCase):
    def test_disabled(self):
        h=Path('components/oriole-fde/src/weaver.h').read_text()
        self.assertNotIn('open("/dev/',h)
        self.assertNotIn('ioctl(fd',h)
        self.assertIn('return -EACCES;',h)
        subprocess.run(['cc','-Wall','-Wextra','-Werror','-fsyntax-only',
                        'components/oriole-fde/src/oriole-weaver.c'],check=True)

    def test_invalid(self):
        with self.assertRaises(Stop):
            create('invalid',32<<20,b'x'*32,b'x'*32)

    @unittest.skipUnless(os.environ.get('ORIOLE_TEST_LUKS')=='1','opt-in local LUKS fixture')
    def test_luks2(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'new'
            path=create(p,32<<20,os.urandom(32),os.urandom(32))
            with path.open('rb') as f:
                self.assertEqual(f.read(8),b'LUKS\xba\xbe\x00\x02')
            with self.assertRaises(FileExistsError):
                create(p,32<<20,os.urandom(32),os.urandom(32))
