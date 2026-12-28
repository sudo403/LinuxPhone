"""Host integration without a real D-Bus session, credentials, SSH or devices."""
from pathlib import Path
import sys,json
from unittest import TestCase,main
from unittest.mock import patch,Mock
from types import SimpleNamespace
from threading import Event
import tempfile
s=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(s),str(s/'oriole-safe-a2')]
from ni050.wifi import wlan52
from lab.interactive.host03 import hardware52 as hw,session,devices52
from lab.interactive import gate34
from lab.interactive.ni039 import suite


class Integration(TestCase):
    def owner(self):
        return SimpleNamespace(net39={'verified':True,'probe':{'usb_route':True,
                    'extended':{'kernel_org':{'usb_route':True}}}},selection52=object(),
                    radio52=True,cancel=Event(),record=Mock())

    def test_one_profile(self):
        owner=self.owner()
        net=Mock()
        with patch('ni050.bluetooth.status.probe',return_value={}),patch.object(wlan52,'provision',return_value={'profile':'SAVED_RAM'}) as auth, \
             patch.object(wlan52,'probe',return_value={'ok':False}), \
             patch.object(hw,'sensors',return_value={}),patch.object(hw,'audio',return_value={}):
            hw.run(owner,net,False)
            self.assertIsNone(owner.selection52)
            hw.run(owner,net,True)
            auth.assert_called_once()
            self.assertTrue(owner.net39['initial_usb_verified'])
            self.assertFalse(owner.net39['hardware52']['wlan']['ok'])

    def test_changed_route(self):
        owner=self.owner()
        owner.net39['probe']['usb_route']=False
        with patch('ni050.bluetooth.status.probe',return_value={}),patch.object(wlan52,'provision',return_value={'profile':'MANUAL'}), \
             patch.object(wlan52,'probe',return_value={'ok':True}), \
             patch.object(hw,'sensors',return_value={}),patch.object(hw,'audio',return_value={}):
            hw.run(owner,Mock(),False)
            self.assertFalse(owner.net39['initial_usb_verified'])

    def test_no_radio(self):
        owner=self.owner()
        owner.radio52=False
        with patch('ni050.bluetooth.status.probe',return_value={}),patch.object(wlan52,'provision') as auth,patch.object(wlan52,'probe') as check, \
             patch.object(hw,'audio',return_value={}),patch.object(hw,'sensors',return_value={}):
            hw.run(owner,Mock(),False)
            auth.assert_not_called()
            check.assert_not_called()

    def test_no_untrusted_text(self):
        with patch.object(hw.sp,'run',return_value=SimpleNamespace(stdout=b'{"dev":"example"}')):
            self.assertEqual(hw.audio(Mock()),{})
            self.assertEqual(hw.sensors(Mock()),{})
        self.assertFalse(wlan52.probe(SimpleNamespace(target=lambda:'invalid')).get('ok'))

    def test_no_sensors(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(devices52,'run',return_value=''):
            root=Path(tmp)
            data=devices52.measure(root)
            self.assertFalse(data['upower'] or data['accel'] or data['sensor_proxy'])
            self.assertNotIn('capacity',data)
            d=root/'class/backlight/s6e3fc3'
            d.mkdir(parents=True)
            (d/'brightness').write_text('501')
            self.assertEqual(devices52.measure(root)['brightness'],501)

    def test_route_evidence(self):
        base=b'SYS44 12345 1 1\nWEB44 206 0 0.123 0.123 0.123 100\nRC44 0\n'
        self.assertFalse(session.web44(base,0)['usb_route'])
        self.assertTrue(session.web44(base+b'USB52\n',0)['usb_route'])
        self.assertFalse(session.web44(base.replace(b'1 1\n',b'1 0\n')+b'USB52\n',0)['usb_route'])

    def test_unknown_profile(self):
        with self.assertRaises(ValueError):gate34.build34('../other')

    def test_mixed_profiles(self):
        app=SimpleNamespace(V=Path('kits/connectivity'),BASE=Path('base'),host_revision=lambda:'a'*40)
        with patch.object(suite.ev,'load',return_value={'program':{'desktop':True}}),patch.object(suite,'program',return_value='old') as program:
            self.assertEqual(suite.previous_desktop(app,Path('prior')),'old')
            self.assertEqual(program.call_args.args[0].V,Path('kits/desktop'))
            self.assertEqual(app.V,Path('kits/connectivity'))


if __name__=='__main__':main()
