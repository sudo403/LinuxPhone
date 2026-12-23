import ast, tempfile, subprocess, unittest, tarfile
from pathlib import Path
from safe import prepare as m
from safe.installer import Stop

class Profiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cache=m.locks()

    def test_reproducible(self):
        self.assertEqual(len(self.cache),30)
        with tempfile.TemporaryDirectory() as t:
            for profile in m.PROFILES:
                a=Path(t)/profile
                b=Path(t)/(profile+'2')
                self.assertEqual(m.prepare(a,profile,self.cache),m.prepare(b,profile,self.cache))
                with self.assertRaises(FileExistsError):
                    m.prepare(a,profile,self.cache)
                for p in a.glob('*/APKBUILD'):
                    subprocess.run(['sh','-n',p],check=True)
                    self.assertNotIn('M="$_cpif_dir"',p.read_text())
                self.assertFalse((a/'oriole-fde').exists())
                s=(a/m.K/'APKBUILD').read_text()
                self.assertIn('CONFIG_DEVMEM=',s)
                for k in ['TRUSTY','GSA_AOC','AOC_DRIVER','AOC_ALSA']:
                    self.assertIn("if grep -q '^CONFIG_"+k+"=' .config; then return 1; fi",s)
                self.assertFalse((a/'oriole-sensors').exists())
                if profile=='diagnostic':
                    self.assertIn('CONFIG_SCSI_UFSHCD=',s)
                    self.assertNotIn('M="$_bcmdhd_dir"',s)
                    self.assertFalse((a/'device-google-oriole').exists())
                else:
                    service=a/'oriole-system'
                    with tarfile.open(next(service.glob('*.tar.gz'))) as tar:
                        self.assertNotRegex(str(tar.getnames()),'kernel-update|successful|suspend|charging|haptics')
                    self.assertNotIn('devmem2',(a/'soc-google-gs101/APKBUILD').read_text())
                (a/m.K/m.C).write_text('changed')
                with self.assertRaises(Stop):
                    m.verify_recipes(a,self.cache)

    def test_post_config(self):
        for text in ['CONFIG_DEVMEM=y','CONFIG_DEVMEM=m','CONFIG_DEVMEM=y\nCONFIG_DEVMEM=n']:
            with self.assertRaises(Stop):
                m.audit_config(text+'\nCONFIG_LSM="landlock"',{'DEVMEM':'n'})

    def test_sources(self):
        for p in [*Path('safe').glob('*.py'),*Path('tests').glob('*.py'),
                  *Path('components/oriole-android-parts/oriole_android_parts').glob('*.py')]:
            ast.parse(p.read_bytes(),filename=str(p))
        for folder in [Path('scripts'),Path('components/oriole-system/src'),Path('components/oriole-gnss/src'),
                       Path('components/oriole-fingerprint/src')]:
            for p in folder.iterdir():
                if p.is_file() and p.read_bytes().startswith(b'#!/bin/sh'):
                    subprocess.run(['sh','-n',p],check=True)
        subprocess.run(['cc','-Wall','-Wextra','-Werror','-fsyntax-only','components/oriole-fde/src/oriole-weaver.c'],check=True)
