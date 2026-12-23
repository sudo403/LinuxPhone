import argparse,os,tempfile,unittest,subprocess,io,tarfile,gzip
from pathlib import Path
from safe.compare import PARTS,digest
from safe.ramdisk import member
from oriole_android_parts import apk,cli
class Packages(unittest.TestCase):
    def test_deny(self):
        for name in ['oriole-camera-android','oriole-audio-android','firmware-google-oriole-haptics','oriole-modem-android']:
            with self.assertRaises(cli.BuildError):
                cli.cmd_build(argparse.Namespace(package=[name]))
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'key.rsa'
            p.write_bytes(b'fake')
            p.chmod(0o644)
            with self.assertRaises(cli.BuildError):
                cli.find_key(p)
    @unittest.skipUnless(os.environ.get('ORIOLE_FACTORY'),'optional official A2 integration')
    def test_signed_repo(self):
        with tempfile.TemporaryDirectory() as t:
            key=apk.Key.create(t,'ephemeral')
            repo=Path(t)/'private'
            cli.cmd_build(argparse.Namespace(factory=os.environ['ORIOLE_FACTORY'],out=repo,package=None,key=key.path))
            self.assertFalse(list(repo.rglob('*.rsa')))
            packages=sorted((repo/'aarch64').iterdir())
            self.assertEqual(len(packages),4)
            for p in packages:
                streams=apk.gzip_streams(p.read_bytes())
                signature=member(gzip.decompress(streams[0]),'.SIGN.RSA.'+key.name)
                sig=Path(t)/'sig'
                sig.write_bytes(signature)
                subprocess.run(['openssl','dgst','-sha1','-verify',repo/key.name,'-signature',sig],
                               input=streams[1],check=True)
                if p.suffix=='.apk':
                    info=member(gzip.decompress(streams[1]),'.PKGINFO')
                    self.assertIn(('datahash = '+digest(streams[2])).encode(),info)
                else:
                    self.assertEqual(member(gzip.decompress(streams[1]),'APKINDEX').count(b'P:firmware-google-oriole-'),3)
