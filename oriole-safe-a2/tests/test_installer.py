import unittest, subprocess, os, io, tempfile
from pathlib import Path
from unittest.mock import patch
from contextlib import redirect_stdout
from safe import installer as m
from safe.journal import Journal

from safe.fixtures import lab_facts as facts

class MockWire:
    def __init__(self,fault=None):
        self.fault=fault
        self.calls=[]
    def __call__(self,argv,**kw):
        self.calls.append(argv)
        q=argv[-1]
        if self.fault=='timeout':
            raise subprocess.TimeoutExpired(argv,1)
        if self.fault=='disconnect':
            raise OSError()
        if self.fault=='FAIL':
            return subprocess.CompletedProcess(argv,1,'','FAIL')
        if self.fault=='ambiguous':
            return subprocess.CompletedProcess(argv,0,'','product: oriole\nFAILED')
        if argv[0].endswith('adb'):
            key={v:k for k,v in m.PROP.items()}.get(q)
            value={'get-serialno':'test','battery':'level: 85\nscale: 100'}.get(q)
            value=value or {'locked':'1','vbstate':'locked','slot':'_a','verified':'green'}.get(key,facts().get(key))
            return subprocess.CompletedProcess(argv,0,str(value)+'\n','')
        value={'product':'oriole','current-slot':'a','serialno':'test','slot-count':'2',
               'unlocked':'no','version-bootloader':m.BL,'version-baseband':m.RADIO}.get(q,'0x100')
        return subprocess.CompletedProcess(argv,0,'',q+': '+value+'\nFinished. Total time: 0.01s\n')

class Checks(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir=Path(tmp.name)
        self.j=self.dir/'session'
    def test_every_unknown(self):
        self.assertFalse(m.blockers(facts(),'fixed'))
        for k in facts():
            d=facts()
            del d[k]
            with self.subTest(key=k):
                self.assertTrue(m.blockers(d,'fixed'))
    def test_wrong_facts(self):
        for k,v in [('product','raven'),('bootloader','old'),('radio','old'),('id','another'),
                    ('slot','b'),('locked',True),('arb_b',None),('successfulb','no'),('ota','applying'),
                    ('snapshot','merging'),('snapshot',None),('usb','unstable'),('battery',5),
                    ('battery',True),('bl_b','unknown'),('boot_control',False)]:
            with self.subTest(key=k):
                self.assertIn(k,m.blockers(dict(facts(),**{k:v}),'fixed'))
    def test_read_adapters(self):
        for kind in ['adb','fastboot']:
            wire=MockWire()
            d=m.inspect(kind,'test',wire)
            self.assertTrue(d['locked'])
            self.assertTrue(m.blockers(d,'fixed'))
            self.assertNotIn('test',str(d))
            self.assertTrue(all(c[3] in ['shell','getvar','get-serialno'] for c in wire.calls))
    def test_transport(self):
        for fault in ['FAIL','timeout','disconnect','ambiguous']:
            wire=MockWire(fault)
            with self.assertRaises(m.Stop):
                m.inspect('fastboot','test',wire)
            self.assertEqual(len(wire.calls),1)
    def test_forbidden(self):
        wire=MockWire()
        for query in ['flash','set_active','reboot','erase','unlock','format','stage','boot','all','product; reboot']:
            for kind in ['adb','fastboot']:
                with self.assertRaises(m.Stop):
                    m.read_command(kind,'test',query,wire)
        self.assertFalse(wire.calls)
    def test_set(self):
        ms={p:(3,m.digest(b'abc')) for p in m.SET}
        for p in ms:
            (self.dir/(p+'.img')).write_bytes(b'abc')
        sizes=facts()['sizes']
        m.check_set(self.dir,ms,sizes,'b')
        with self.assertRaises(m.Stop):
            m.check_set(self.dir,ms,{**sizes,'boot_b':2},'b')
        for b in [b'ab',b'abd']:
            (self.dir/'boot.img').write_bytes(b)
            with self.assertRaises(m.Stop):
                m.check_set(self.dir,ms,sizes,'b')
        with self.assertRaises(m.Stop):
            m.check_factory(self.dir/'boot.img')
    def test_journal(self):
        j=Journal(self.j)
        j.append('begin','install')
        j.append('inhibited','install')
        self.assertEqual(len(Journal.audit(self.j)),2)
        (self.j/'000000.json').write_text('[]')
        with self.assertRaises(m.Stop):
            Journal.audit(self.j)
        with self.assertRaises(m.Stop):
            Journal(self.j)
    def test_no_space(self):
        with patch('shutil.disk_usage') as usage:
            usage.return_value.free=1
            with self.assertRaises(m.Stop):
                Journal(self.j)
    def test_no_physical_writer(self):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(m.main(['validate']),2)
            for mode in ('install','recover'):
                target=self.dir/mode
                with self.assertRaises(m.Stop):
                    m.main([mode,'--state',str(target),'--approval','yes'])
                self.assertEqual(Journal.audit(target)[-1],('inhibited',mode))
