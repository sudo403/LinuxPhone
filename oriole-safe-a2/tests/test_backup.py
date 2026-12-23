from safe.backup import *
import unittest,tempfile
from cryptography.fernet import InvalidToken
from unittest.mock import patch

class Blocks:
    data=b'\0\r\n\xff'*300000
    def __init__(self,fault=''):
        self.calls=0
        self.fault=fault
    def checksum(self,name):
        return '0'*64 if self.fault=='checksum' else hashlib.sha256(self.data).hexdigest()
    def size(self,name):
        return len(self.data)
    def read(self,name,i):
        self.calls+=1
        b=self.data[i*CHUNK:(i+1)*CHUNK]
        if self.calls==3:
            if self.fault=='change':
                return b'1'+b[1:]
            if self.fault=='short':
                return b[:-1]
            if self.fault=='disconnect':
                raise Stop('disconnect')
        return b

class Backups(unittest.TestCase):
    def test_roundtrip_tamper_no_overwrite(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'vault'
            key=Fernet.generate_key()
            self.assertTrue(capture(Blocks(),p,key))
            self.assertEqual(p.stat().st_mode&0o777,0o700)
            with self.assertRaises(FileExistsError):
                capture(Blocks(),p,key)
            with self.assertRaises(InvalidToken):
                verify(p,Fernet.generate_key())
            (p/'efs.0').write_bytes(b'bad')
            with self.assertRaises(InvalidToken):
                verify(p,key)
    def test_read_errors(self):
        for fault in ['change','short','disconnect','checksum']:
            with tempfile.TemporaryDirectory() as t:
                p=Path(t)/'vault'
                with self.assertRaises(Stop):
                    capture(Blocks(fault),p,Fernet.generate_key())
                self.assertFalse((p/'manifest.fernet').exists())
    def test_transport(self):
        with tempfile.NamedTemporaryFile() as f,patch('subprocess.run') as run:
            source=SSHSource('phone',f.name)
            run.return_value=subprocess.CompletedProcess([],1,b'data',b'')
            with self.assertRaises(Stop):
                source.read('efs',0)
            argv=run.call_args.args[0]
            self.assertIn('-T',argv)
            run.return_value=subprocess.CompletedProcess([],0,b'a'*64+b'  /dev/disk/by-partlabel/efs\n',b'')
            self.assertEqual(source.checksum('efs'),'a'*64)
            with self.assertRaises(Stop):
                source.checksum('persist')
            self.assertIn('-oStrictHostKeyChecking=yes',argv)
            with self.assertRaises(Stop):
                source.read('devinfo',0)
