from unittest import TestCase
from subprocess import CompletedProcess
from tests.test_installer import MockWire
from tests.test_ram_preflight import fixture
from safe import first_probe as probe
from safe.installer import Stop, digest, PROBE_PROPS


class FirstProbe(TestCase):
    def test_observation(self):
        seen=[]
        mock=MockWire()
        def read(argv,**kw):
            seen.append(argv)
            if argv[-1]=='max-download-size':
                return CompletedProcess(argv,0,'','max-download-size: 0x0F900000\n')
            if argv[-1] in PROBE_PROPS.values():
                return CompletedProcess(argv,0,'0\n','')
            return mock(argv,**kw)
        self.assertEqual(probe.capture('adb','test',read)['dtbo_idx'],'0')
        self.assertEqual(probe.capture('fastboot','test',read)['max_download'],probe.ABL_LIMIT)
        self.assertTrue(all(command[3] in ('getvar','shell','get-serialno') for command in seen))
        self.assertTrue(all(command[4] in ('getprop','dumpsys') for command in seen if command[3]=='shell'))

    def test_gate(self):
        d=fixture()
        d['baseline']=dict(d['before'],locked=True)
        for k in ('baseline','now','before','stock','android'):
            d[k]['id']=digest(b'test')
        d['stock']['dtbo_idx']=d['android']['dtbo_idx']='0'
        self.assertEqual(probe.compare(d,'test',1234),'0')
        with self.assertRaises(Stop):
            probe.compare(d,'other',1234)
        with self.assertRaises(Stop):
            probe.compare(d,'test',probe.ABL_LIMIT+1)
        for key,prop,v in [('stock','dtbo_idx','6'),('android','dtbo_idx','2'),
                           ('baseline','slot','b'),('before','retry-counta','3'),
                           ('now','unbootableb','no'),('now','locked',True),
                           ('now','snapshot','merging'),('now','max_download',1024)]:
            with self.subTest(key=key,prop=prop), self.assertRaises(Stop):
                probe.compare(dict(d,**{key:dict(d[key],**{prop:v})}),'test',1234)
