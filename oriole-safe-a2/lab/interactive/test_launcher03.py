"""NI-03: all USB paths, D-Bus and remote commands are simulated here."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch, mock_open

import launcher
from lab.interactive.host03 import session as net


class Network(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = d = Path(tmp.name)
        self.patch = patch.multiple(net, USB=d/'usb', NET=d/'net', ROOT=d/'runtime')
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.port = '3-9.1'
        self.usb = u = d/'usb'/self.port
        self.iface = i = u/'3-9.1:1.4'
        self.dev = n = i/'net'/'enmock'
        n.mkdir(parents=True)
        (d/'net').mkdir()
        (d/'net'/'enmock').symlink_to(n)
        (n/'device').symlink_to(i)
        (i/'driver').symlink_to(d/'cdc_ncm')
        (n/'address').write_text(net.MAC)
        (n/'ifindex').write_text('20')
        for k,v in {'idVendor':'1d6b','idProduct':'0104','manufacturer':'Oriole Linux lab',
                    'product':'RAM status only'}.items():
            (u/k).write_text(v)
        self.s = net.Session(d,self.port,'software',d/'nura.sqfs')

    def test_wrong_interface(self):
        self.assertEqual(net.interface(self.port),('enmock',20))
        self.assertIsNone(net.interface('3-9.2'))
        (self.dev/'ifindex').write_text('21')
        self.assertEqual(net.interface(self.port),('enmock',21))
        (self.dev/'address').write_text('02:77:03:00:00:02')
        self.assertIsNone(net.interface(self.port))
        (self.dev/'address').write_text(net.MAC)
        (self.iface/'driver').unlink()
        (self.iface/'driver').symlink_to(self.d/'cdc_ether')
        self.assertIsNone(net.interface(self.port))

    def test_lease(self):
        import dbus.lowlevel
        props = Mock()
        props.Get.side_effect = [True,net.MAC.upper()]
        manager = Mock()
        manager.GetDeviceByIpIface.return_value='/device'
        saved = Mock()
        manager.AddAndActivateConnection2.return_value=('/profile','/active',{})
        saved.GetSettings.side_effect=lambda **kw:manager.AddAndActivateConnection2.call_args.args[0]
        with patch('dbus.Interface',side_effect=[manager,props,saved]),patch.object(net,'routes',return_value=[]):
            net.activate(Mock(),self.port,('enmock',20))
        settings,path,specific,flags=manager.AddAndActivateConnection2.call_args.args
        self.assertEqual(settings['connection']['interface-name'],'enmock')
        self.assertFalse(settings['connection']['autoconnect'])
        self.assertTrue(settings['ipv4']['never-default'])
        self.assertEqual(flags,{'persist':'volatile','bind-activation':'dbus-client'})
        msg=dbus.lowlevel.MethodCallMessage(None,'/','org.example.Test','Test')
        msg.append(settings,path,specific,flags,signature='a{sa{sv}}ooa{sv}')
        self.assertEqual(msg.get_args_list()[0]['ipv4']['method'],'shared')

    def test_route_safety(self):
        self.assertTrue(net.conflict([dict(dst='10.0.0.0/8')]))
        self.assertTrue(net.conflict([dict(dst=net.ADDR)]))
        self.assertFalse(net.conflict([dict(dst='default'),dict(dst='10.77.0.8/29')]))
        with patch.object(net,'routes',return_value=[dict(dst='10.77.0.0/29')]):
            with self.assertRaises(launcher.Stop):self.s.prepare()
        with patch.object(net,'routes',return_value=[dict(dev='vpn',prefsrc=net.GATE)]):
            self.assertFalse(net.ready('enmock'))

    def test_offline(self):
        self.s.mode='offline'
        tty=mock_open()
        from lab.interactive.delivery import Journal
        with patch('lab.interactive.delivery.send') as send,patch.object(net,'routes') as routes,patch.object(Journal,'poll',side_effect=['VERIFYING','READY']+['READY']*20):
            self.s.prepare()
            with patch('builtins.open',tty):
                self.s.start()
                self.s.start()
                self.s.worker.join(1)
            send.assert_called_once()
            args=send.call_args.args
            self.assertEqual(args[:5],(self.port,self.d/'nura.sqfs','offline','',self.s.cancel))
            self.assertTrue(args[5]==self.s.pin)
            self.assertIsInstance(args[6],Journal)
            self.assertTrue(self.s.sent)
            self.assertIn('READY',(self.d/'desktop.log').read_text())
            self.assertNotIn('ERROR',(self.d/'desktop.log').read_text())
            routes.assert_not_called()
            self.assertRegex(self.s.pin,r'^[1-9][0-9]{5}$')
            self.s.close()
            self.assertNotIn(self.s.pin,(self.d/'desktop.log').read_text())

    def test_ephemeral_credentials(self):
        with patch.object(net,'routes',return_value=[]):
            self.s.prepare()
        self.assertRegex(self.s.public,net.PUBLIC)
        self.assertTrue((net.ROOT/'id').exists())
        self.s.close()
        self.assertFalse(net.ROOT.exists())

    def test_lost_cable_and_cleanup(self):
        (self.d/'run').mkdir()
        (self.d/'run/events.jsonl').touch()
        net.ROOT.mkdir()
        count=iter([('enmock',20),None,('enmock',21),None])
        self.s.cancel.wait=Mock(side_effect=[False,False,False,False,True])
        with patch('dbus.SystemBus') as bus,patch.object(net,'interface',side_effect=count),patch.object(net,'activate') as activate,patch.object(net,'default_safe',return_value=True):
            self.s.network(Mock())
            self.assertEqual(activate.call_count,2)
            self.assertEqual(bus.return_value.close.call_count,2)

    def test_transfer_limits(self):
        with patch.object(net,'target',return_value=net.REMOTE),patch.object(net.sp,'run') as run:
            for bad in ['../file','file;echo','//../foo','name*','f\n']:
                with self.assertRaises(launcher.Stop):net.transfer('pull',Path(bad))
            run.assert_not_called()
            net.transfer('pull',Path('/run/user/10000/test-file'))
            self.assertIn('StrictHostKeyChecking=yes',run.call_args.args[0])

    def test_bad_delivery_not_restarted(self):
        self.s.send=Mock(side_effect=RuntimeError('sensitive wire text'))
        self.s.pin='not-a-real-pin'
        with patch('builtins.open',mock_open()):
            self.s.start()
            self.s.worker.join(1)
            self.s.start()
            self.s.close()
        self.s.send.assert_called_once()
        self.assertFalse(self.s.sent)
        self.assertNotIn('sensitive',(self.d/'desktop.log').read_text())

    def test_mode_mapping(self):
        (self.d/"logs").mkdir(exist_ok=True)
        for flag,value in [(['--power-probe'],'power'),(['--native-desktop-online'],'gpu'),
                           (['--gpu-devfreq-probe'],'devfreq'),(['--gpu-display-probe'],'display'),
                           (['--diagnostics'],'diagnostics')]:
            with patch.object(launcher,'P',self.d),patch.object(launcher.sys,'argv',['nura-run','boot',*flag]),patch.object(launcher,'trial') as trial:
                launcher.main()
                self.assertEqual(trial.call_args.args[2],value)

    def test_explicit_boot_mode(self):
        with patch.object(launcher.sys,'argv',['nura-run','boot']),patch.object(launcher,'trial') as trial:
            with self.assertRaisesRegex(launcher.Stop,'режим явно'):
                launcher.main()
            trial.assert_not_called()

    def test_power_required_before_desktop(self):
        (self.d/'REVISION').write_text('fixture')
        with patch.object(launcher,'V',self.d),patch.object(launcher,'read',return_value={'id':'fixture'}), \
             patch.object(launcher,'build34',return_value='fixture'),patch.object(launcher,'detect') as detect, \
             patch('lab.interactive.stability351.power_eligible',return_value=False):
            for mode in ('software','safe','offline','gpu','goff','probe','display'):
                with self.assertRaisesRegex(launcher.Stop,'Power Probe'):
                    launcher.locked_trial(None,False,mode)
            detect.assert_not_called()


if __name__=='__main__':
    unittest.main(verbosity=2)
