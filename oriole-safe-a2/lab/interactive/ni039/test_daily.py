"""Offline regressions. libnm validates variants locally without a running daemon."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from lab.interactive import launcher
from lab.interactive.host03 import session
from lab.interactive.diagnosis35 import termination
from . import daily, protocol392
from safe.installer import Stop


class Daily(unittest.TestCase):
    def test_nm_types(self):
        import dbus
        import gi
        gi.require_version('NM','1.0')
        from gi.repository import GLib, NM
        def variant(v):
            if isinstance(v,dbus.ByteArray): return GLib.Variant('ay',bytes(v))
            if isinstance(v,dbus.UInt32): return GLib.Variant('u',int(v))
            if isinstance(v,bool): return GLib.Variant('b',v)
            if isinstance(v,str): return GLib.Variant('s',v)
            if isinstance(v,list):
                return GLib.Variant('aa{sv}',[{k:variant(x) for k,x in row.items()} for row in v])
            raise ValueError(type(v))
        cfg=session.settings('usbtest')
        def load():
            data=GLib.Variant('a{sa{sv}}',{k:{n:variant(v) for n,v in sec.items()} for k,sec in cfg.items()})
            return NM.SimpleConnection.new_from_dbus(data)
        profile=load()
        self.assertTrue(profile.verify())
        self.assertEqual(profile.get_setting_ip4_config().get_method(),'shared')
        self.assertEqual(profile.get_setting_wired().get_cloned_mac_address(),'preserve')
        saved=profile.to_dbus(NM.ConnectionSerializationFlags.ALL).unpack()
        session.check_profile(saved,cfg)
        saved['ipv4']['method']='auto'
        with self.assertRaises(Stop):session.check_profile(saved,cfg)
        eth=cfg['802-3-ethernet']
        eth['cloned-mac-address']=eth.pop('assigned-mac-address')
        with self.assertRaises(GLib.Error):load()

    def test_causes(self):
        for why,src,result in [(1,1,'ui'),(2,0,'chord'),(3,0,'thermal'),(4,0,'thermal'),
                               (6,0,'sensor'),(6,5,'worker'),(6,6,'supervisor'),(12,0,'unknown')]:
            self.assertEqual(termination([dict(return_reason=why,return_source=src)])['code'],result)
        self.assertEqual(termination([],True)['code'],'transport')
        self.assertEqual(termination([])['code'],'unknown')
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'events'
            p.write_text(json.dumps(dict(source='phone',text='E392 1 2 609654462\n')))
            with self.assertRaisesRegex(Stop,'кнопками громкости'):protocol392.read(p)

    def test_busy(self):
        msg=('14,1,333,-;NI044 task us=3000000 dt=2000000 pid=8 start=37 exe=gnome-control-center '
             'comm=gnome-control-c ppid=1 group=13 threads=6 ticks=500 delta=390 hz=100 rssKiB=40 '
             'top=8/gmain/140,0/other/0')
        row,=daily.busy_samples([msg,msg.replace('hz=100','hz=0'),'unknown'])
        self.assertEqual(row['cpu_pct'],195)
        self.assertEqual(row['hot'],[dict(tid=8,label='gmain',cpu_pct=70)])

    def test_guard(self):
        a='0,1322,358708499,-;thermal thermal_zone1: NI042 critical big-thermal 90000 mC'
        b='0,1323,358708515,-;reboot: HARDWARE PROTECTION reboot (Oriole thermal guard)'
        end=termination([dict(return_reason=6)],True,[a,b])
        self.assertTrue(end['confirmed_pair'] and end['transport_lost'])
        self.assertEqual(end['initiator'],'KERNEL_THERMAL_GUARD')
        self.assertEqual(termination([],kernel=[a])['initiator'],'UNKNOWN')
        self.assertEqual(termination([],kernel=['8'+a,'8'+b])['code'],'unknown')
        self.assertFalse(termination([],kernel=[a,b.replace('358','359')])['confirmed_pair'])

    def test_thermal(self):
        pts=[(i*250000,77000 if i==3 else 40000) for i in range(125)]+[(50000000,35000)]
        s,trace=daily.statistics(pts,600000,70000)
        self.assertEqual((s['peak_mC'],s['at_or_above_s'],s['gap_count']),(77000,0.25,1))
        self.assertEqual(trace[-1][2:],[None,None])
        self.assertEqual(trace[20][2],41850)
        self.assertEqual(trace[120][3],40308)

    def test_rom_not_an_identity(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(launcher,'USB',Path(tmp)):
            d=Path(tmp)/'1-1'
            d.mkdir()
            for k,v in dict(idVendor='18d1',idProduct='4f00',manufacturer='Google',
                            product='Pixel ROM Recovery',serial='untrusted',devnum='7').items():
                (d/k).write_text(v)
            with patch.object(launcher.sp,'run') as run:
                self.assertEqual(launcher.usb_mode('1-1','mock','fixture','4ee7'),('rom','7'))
                (d/'product').write_text('other')
                with self.assertRaises(Stop):launcher.usb_mode('1-1','mock','fixture','4ee7')
                run.assert_not_called()

    def test_reconnect(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            (p/'events').mkdir()
            (p/'events/events.jsonl').touch()
            (p/'hosts').touch()
            client=session.Session(p,'1-1','gpu',None)
            client.direct=True
            client.wire39='gpu'
            client.record=Mock()
            devices=[('usbtest',x) for x in (2,3)]
            current=devices[0]
            def probe(*args):
                nonlocal current
                current=devices[1]
                return (('DNS',True),('HTTPS APK',True))
            def advance(*args):
                if client.net39.get('https'):
                    client.cancel.set()
                return client.cancel.is_set()
            client.cancel.wait=advance
            buses=[Mock(),Mock()]
            with patch.multiple(session,ROOT=p,interface=lambda port:current,activate=Mock(),
                                ready=lambda name:True,default_safe=lambda name:True,internet_probe=probe), \
                 patch('dbus.Interface',return_value=Mock(Get=Mock(return_value=2))), \
                 patch('dbus.SystemBus',side_effect=buses),patch.object(session.sp,'run',return_value=Mock(returncode=0)):
                client.network(Mock())
            self.assertTrue(client.net39['reconnected'] and client.net39['https'])
            for b in buses:b.close.assert_called_once()


class KernelFault(unittest.TestCase):
    lines = [
        '3,275,160084,-;clk: probe with driver clk failed with error -22',
        '1,444,431303,-;Unable to handle kernel NULL pointer dereference at virtual address 0',
        '0,456,431342,-;Internal error: Oops: 96000004 [#1] SMP',
        '4,460,431380,-;Workqueue: events_unbound deferred_probe_work_func',
        '4,462,431418,-;pc : panfrost_devfreq_init+0x58/0x374',
        '4,475,431494,-;Call trace:',
        '12,532,12539215,-;NI031 ERROR stage=Receive code=Emergency_49 fn=gate31 errno=0 reason=7 bytes=176160768',
    ]
    gui = [dict(return_reason=7,mono_us=12496888,handoff=0)]

    def test_kernel_before_graphics_receive_and_heartbeat(self):
        end=termination(self.gui,True,self.lines)
        self.assertEqual(end['code'],'kernel')
        self.assertTrue(end['transport_lost'] and end['primary']['null'] and end['primary']['call_trace'])
        self.assertEqual(end['primary']['pc'],'panfrost_devfreq_init+0x58/0x374')
        self.assertEqual(len(end['kernel']['driver_errors']),1)
        self.assertFalse(end['thermal_recorded'])
        self.assertEqual(end['automatic_return'],'UNCONFIRMED')
        self.assertEqual(len(end['secondary']),2)
        self.assertIn('из-за отказа графики',end['secondary'][1])

    def test_gui_only(self):
        end=termination(self.gui,True,self.lines[-1:])
        self.assertEqual(end['code'],'graphics')
        self.assertIn('из-за отказа графики',end['secondary'][0])

    def test_panic_and_partial(self):
        panic='0,500,433000,-;Kernel panic - not syncing: Fatal exception'
        self.assertEqual(termination([],True,[panic])['primary']['kind'],'Kernel panic')
        self.assertEqual(termination([],kernel=self.lines[:2])['primary']['kind'],'NULL pointer dereference')
        end=termination([],kernel=self.lines+[panic])
        self.assertEqual(end['primary']['kind'],'Kernel Oops')
        self.assertIn('Затем Kernel panic',end['description'])
        self.assertNotIn('из-за отказа графики',end['description'])

    def test_no_forged_or_unrelated_fault(self):
        lines=[self.lines[0],self.lines[5],'12,4,512,-;Kernel panic','6,1,0,-;Kernel command line: oops=panic panic=5']
        self.assertEqual(termination([],True,lines)['code'],'transport')
        self.assertEqual(termination(self.gui,False,lines)['code'],'graphics')
        end=termination(self.gui,False,self.lines[:-1]+[self.lines[-1].replace('12539215','20')])
        self.assertEqual(len(end['secondary']),1)
