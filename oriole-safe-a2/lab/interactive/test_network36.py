"""NI-03.6: mocked networking only; never call host NetworkManager or physical USB."""
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
from lab.interactive.host03 import session as net
spec = importlib.util.spec_from_file_location('network36', Path(__file__).parent/'mobile/network36/network36.py')
ui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ui)

class HostNetwork(unittest.TestCase):
 def test_profile(self):
  s = net.settings('usbtest')
  for family in ('ipv4', 'ipv6'): self.assertTrue(s[family]['never-default'])
  self.assertEqual(s['ipv6']['method'], 'disabled')
  self.assertEqual(s['802-3-ethernet']['mtu'], 1500)
  self.assertFalse(s['connection']['autoconnect'])
  self.assertEqual(s['connection']['interface-name'], 'usbtest')
  self.assertNotIn('gateway', s['ipv4'])
  self.assertNotIn('dns', s['ipv4'])
 def test_default_guard_readonly(self):
  for rows, good in [([],True),([{'dev':'uplink'}],True),([{'dev':'usbtest'}],False),
                     ([{'nexthops':[{'dev':'usbtest'}]}],False)]:
   with patch.object(net.sp,'check_output',return_value=json.dumps(rows).encode()) as run:
    self.assertEqual(net.default_safe('usbtest'),good)
    self.assertTrue(all('show' in c.args[0] and 'default' in c.args[0] for c in run.call_args_list))
 def test_ipv6(self):
  with patch.object(net.sp,'check_output',side_effect=[b'[]',b'[{"dev":"usbtest"}]']) as run:
   self.assertFalse(net.default_safe('usbtest'))
   self.assertIn('-6',run.call_args.args[0])
 def test_close_order_and_idempotence(self):
  s=net.Session(Path('/not-used'),'3-9','gpu',None)
  s.bus=lease=Mock();s.worker=worker=Mock();worker.is_alive.return_value=False
  order=[];lease.close.side_effect=lambda:order.append('lease');worker.join.side_effect=lambda **kw:order.append('join')
  s.close();s.close()
  self.assertEqual(order[:2],['lease','join']);lease.close.assert_called_once()
  self.assertTrue(s.cancel.is_set())
 def test_old_lease_cannot_close_new(self):
  s=net.Session(Path('/not-used'),'3-9','gpu',None);s.bus=new=Mock()
  s.close_lease(Mock());new.close.assert_not_called();s.close_lease(new);new.close.assert_called_once()
 def test_probe_cancel_and_cable(self):
  cancel=threading.Event()
  with patch.object(net,'interface',return_value=None),patch.object(net.sp,'run') as run:
   self.assertEqual(net.internet_probe(cancel,'3-9',('usbtest',2)),());run.assert_not_called()
  cancel.set()
  with patch.object(net.sp,'run') as run:
   self.assertEqual(net.internet_probe(cancel,'3-9',('usbtest',2)),());run.assert_not_called()
 def test_probe_bounded_silent_tls(self):
  with patch.object(net,'interface',return_value=('usbtest',2)),patch.object(net.sp,'run',side_effect=[subprocess.TimeoutExpired('ssh',12),Mock(returncode=0,stdout=b'SYS44 1000 1 1\nWEB44 206 0 0.1 0.2 0.3 1\nRC44 0\n')]) as run:
   self.assertEqual(net.internet_probe(threading.Event(),'3-9',('usbtest',2)),(('DNS',False),('HTTPS APK',True)))
   for c in run.call_args_list:
    self.assertEqual(c.kwargs['stdout'],subprocess.PIPE if c.args[0][-1]==net.INDEX44 else subprocess.DEVNULL);self.assertEqual(c.kwargs['stderr'],subprocess.DEVNULL)
    self.assertLessEqual(c.kwargs['timeout'],12)
   self.assertIn('https://',run.call_args.args[0][-1]);self.assertNotIn('--insecure',run.call_args.args[0][-1])

 def test_curl_errors(self):
  for n in [6,7,22,28,35,60,77,127,0]:
   d=net.web44(f'SYS44 1000 1 0\nsecret certificate has expired\nWEB44 403 20 0.1 0.2 0.0 0\nRC44 {n}\n'.encode(),0)
   self.assertEqual(d['curl'],n);self.assertFalse(d['ok']);self.assertNotIn('secret',repr(d))
  self.assertIsNone(net.web44(b'RC44 0',255)['curl'])

 def test_periodic_uplink_failure_then_recovery(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);(root/'events').mkdir();(root/'events/events.jsonl').touch();(root/'hosts').touch()
   s=net.Session(root,'3-9','gpu',None);s.record=Mock();s.cancel.wait=Mock(side_effect=[False,False,False,True,True])
   clock=iter(range(0,10000,61))
   with patch.object(net,'ROOT',root),patch('dbus.SystemBus') as bus,patch.object(net,'activate'),patch.object(net,'interface',return_value=('usbtest',2)),patch.object(net,'default_safe',return_value=True),patch.object(net,'ready',return_value=True),patch.object(net.sp,'run',return_value=Mock(returncode=0)),patch.object(net,'internet_probe',side_effect=[(('DNS',False),),(('DNS',True),)]) as probe,patch.object(net.time,'monotonic',side_effect=lambda:next(clock)):
    s.network(Mock());self.assertEqual(probe.call_count,2);bus.return_value.close.assert_called_once()
   self.assertFalse((root/'online').exists());self.assertIn('DNS · OK',str(s.record.call_args_list))
 def test_bad_default_closes_lease_without_network_mutation(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);(root/'events').mkdir();(root/'events/events.jsonl').touch()
   s=net.Session(root,'3-9','gpu',None);s.record=Mock();s.cancel.wait=Mock(return_value=False)
   with patch.object(net,'ROOT',root),patch('dbus.SystemBus') as bus,patch.object(net,'activate') as activate,patch.object(net,'interface',return_value=('usbtest',2)),patch.object(net,'default_safe',return_value=False):
    s.network(Mock());activate.assert_not_called();bus.return_value.close.assert_called_once()
   self.assertFalse(s.cancel.is_set());self.assertIn('offline',str(s.record.call_args))

class MonitorNetwork(unittest.TestCase):
 FIXTURE=('GENERAL.DEVICE:usb0\nGENERAL.TYPE:ethernet\nGENERAL.STATE:100 (connected)\n'
          'IP4.ADDRESS[1]:10.77.0.2/29\nIP4.GATEWAY:10.77.0.1\nIP4.DNS[1]:10.77.0.1\n'
          'GENERAL.CONNECTION:secret name\n802-11-wireless-security.psk:secret\n')
 def test_whitelist(self):
  d,=ui.devices(self.FIXTURE)
  self.assertEqual(d['name'],'usb0');self.assertEqual(d['IP4.ADDRESS'],['10.77.0.2/29']);self.assertNotIn('secret',repr(d))
 def test_invalid_addresses(self):
  self.assertEqual(ui.devices('GENERAL.DEVICE:../../etc\nIP4.DNS:10.77.0.1'),[])
  self.assertEqual(ui.addresses(['garbage','10.77.0.1','10.77.0.1']),['10.77.0.1'])
  self.assertEqual(ui.addresses(['2001:db8::1/64'],True),['2001:db8::1/64'])
 def test_rates_reset(self):
  a=dict(name='usb0',index=2,mono=10,rx=100,tx=100);b=dict(a,mono=15,rx=200,tx=300)
  self.assertEqual(ui.rate(a,b),(20,40))
  for update in [dict(index=3),dict(name='wifi0'),dict(rx=0),dict(tx=0),dict(mono=10),dict(mono=41)]:self.assertIsNone(ui.rate(a,dict(b,**update)))
 def test_snapshot(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'usb0';(p/'statistics').mkdir(parents=True)
   for name,value in [('address',ui.USB_MAC),('carrier','1'),('ifindex','2'),('mtu','1500'),('statistics/rx_bytes','100'),('statistics/tx_bytes','200')]: (p/name).write_text(value)
   with patch.object(ui,'SYS',Path(d)),patch.object(ui,'command',side_effect=[self.FIXTURE,'[{"dev":"usb0"}]','full']) as run:
    out=ui.snapshot();self.assertEqual(out['kind'],'USB NCM');self.assertEqual(out['rx'],100)
    self.assertEqual(out['gateway'],['10.77.0.1']);self.assertNotIn('secret',repr(out));self.assertNotIn('wifi',repr(run.call_args_list))
 def test_wifi_no_scan_or_names(self):
  with patch.object(ui,'SYS',Path('/nonexistent-fixture')),patch.object(ui,'command',side_effect=[self.FIXTURE.replace('ethernet','wifi'),'[]','limited','*:67']) as run:
   self.assertEqual(ui.snapshot()['signal'],'67');cmd=run.call_args.args[0]
   self.assertEqual(cmd[-2:],['--rescan','no']);self.assertEqual(cmd[cmd.index('-f')+1],'IN-USE,SIGNAL')
 def test_explicit_tls_check(self):
  with patch.object(ui.subprocess,'run',return_value=Mock(returncode=0)) as run:
   self.assertIn('HTTPS/CA: OK',ui.internet_check());curl=run.call_args.args[0]
   self.assertNotIn('-k',curl);self.assertNotIn('--insecure',curl);self.assertIn('--head',curl)
   self.assertTrue(curl[-1].startswith('https://'))
   for c in run.call_args_list:self.assertLessEqual(c.kwargs['timeout'],10);self.assertEqual(c.kwargs['stderr'],subprocess.DEVNULL)
 def test_missing_tools_or_timeout(self):
  for err in [FileNotFoundError(),subprocess.TimeoutExpired('nmcli',3)]:
   with patch.object(ui.subprocess,'run',side_effect=err):self.assertEqual(ui.command(['nmcli']),'');self.assertIn('ошибка',ui.internet_check())

if __name__=='__main__':unittest.main(verbosity=2)
