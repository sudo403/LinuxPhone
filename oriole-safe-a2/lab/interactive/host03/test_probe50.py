"""No system bus, user networking, phone or credentials."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch

from . import probe50 as p,session as n


class Extended(unittest.TestCase):
    def test_package(self):
        for raw,rc in [(b'APK50 0\nTREE50 0\n',1),(b'APK50 0\n',0),(b'APK50 1\nTREE50 0\n',0),
                       (b'APK50 0\nTREE50 1\n',0),(b'NOTRAM\n',1),(b'secret',0)]:
            result=p.package_result(raw,rc)
            self.assertFalse(result['ok'])
            self.assertNotIn('secret',repr(result))
        self.assertTrue(p.package_result(b'APK50 0\nTREE50 0\n',0)['ok'])
        self.assertNotIn('allow-untrusted',p.PACKAGE)

    def test_sites(self):
        dev=('usbtest',9)
        raw=b'DNS50 0\nIP50\nPMTU50 0\nSYS44 1000 1 1\nWEB44 206 0 0.1 0.2 0.3 1\nRC44 0\n'
        with patch.multiple(n,ready=lambda _:True,interface=lambda _:dev), \
             patch.object(p,'counters',return_value={}),patch.object(p,'laptop',return_value={}),\
             patch.object(p,'forwarding_path',return_value={}), \
             patch.object(p,'run',side_effect=[(raw,0),(b'APK50 0\nTREE50 0\n',0),(raw,0)]) as run:
            def check(package=None):
                return p.diagnose(n,n.threading.Event(),'1-1',dev,dict(ok=True,dns_rc=0),package)
            verified=check()
            self.assertTrue(verified['ok'])
            self.assertTrue(check(verified['package'])['ok'])
            self.assertEqual(run.call_count,3)
            self.assertIn('https://www.kernel.org/',run.call_args_list[0].args[0][-1])

    def test_restart(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            (root/'events').mkdir()
            (root/'events/events.jsonl').touch()
            (root/'hosts').touch()
            obj=n.Session(root,'1-1','gpu',None)
            obj.direct=True
            obj.wire39='gpu'
            obj.record=Mock()
            contexts=[Mock(),Mock()]
            contexts[0].get_name_owner.side_effect=[':1.1',':1.1',':1.2']
            def advance(seconds):
                if obj.net39.get('reconnected') and obj.net39.get('https'):obj.cancel.set()
                return obj.cancel.is_set()
            obj.cancel.wait=advance
            calls=0
            def delayed(port):
                nonlocal calls
                calls+=1
                return None if calls<3 else ('usbtest',3)
            with patch.multiple(n,ROOT=root,interface=delayed,activate=Mock(),default_safe=lambda _:True,
                                ready=lambda _:True,internet_probe=Mock(return_value=(('DNS',True),('HTTPS APK',True)))), \
                 patch('dbus.Interface',return_value=Mock(Get=Mock(return_value=2))), \
                 patch('dbus.SystemBus',side_effect=contexts),patch.object(n.sp,'run',return_value=Mock(returncode=0)):
                obj.network(Mock())
                self.assertEqual(n.internet_probe.call_count,2)
            for lease in contexts:lease.close.assert_called_once()
            self.assertFalse((root/'online').exists())

    def test_crash(self):
        import os
        with tempfile.TemporaryDirectory() as temp,patch.object(n,'ROOT',Path(temp)/'lease'):
            one=n.Session(Path(temp),'1-1','gpu',None)
            two=n.Session(Path(temp),'1-1','gpu',None)
            one.claim_runtime()
            (n.ROOT/'online').touch()
            with self.assertRaises(BlockingIOError):two.claim_runtime()
            os.close(one.runtime_fd)  # same kernel unlock as process death
            (n.ROOT/'foreign').touch()
            with self.assertRaises(n.Stop):two.claim_runtime()
            self.assertTrue((n.ROOT/'online').exists())
            (n.ROOT/'foreign').unlink()
            two.claim_runtime()
            self.assertFalse((n.ROOT/'online').exists())
            two.close()
            self.assertFalse(n.ROOT.exists())

    def test_aggregate(self):
        responses=[(b'1.1.1.1 STREAM private',0),(b'[{"dev":"private"}]',0),
                   (b'{"nftables":[{"rule":{"expr":[{"masquerade":null}]}}]}',0)]
        with patch.object(p,'run',side_effect=responses):
            self.assertEqual(p.forwarding_path(n,'usbtest'),dict(fib=True,masquerade_rule=True))
        with patch.object(p,'run',return_value=(b'',1)):
            self.assertEqual(p.forwarding_path(n,'usbtest'),dict(fib=None,masquerade_rule=None))

    def test_outcomes(self):
        from lab.interactive.ni039.outcomes import outcomes
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            (root/'session-status.json').write_text('{"android_verified":true,"gpu_state":"PASS"}')
            data=outcomes(root)
            self.assertEqual(data['linux']['gpu'],'PASS')
            self.assertEqual(data['telemetry']['status'],'STOP')
            self.assertEqual(data['report'],'incomplete')
            self.assertEqual(data['evidence'],'STOP')
