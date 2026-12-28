"""Fake client and immutable fixtures only, no host USB access."""
import hashlib
import json
import subprocess
from contextlib import redirect_stdout
from io import StringIO
import tempfile
from pathlib import Path
from unittest import TestCase,main
from unittest.mock import patch

import owner


class Checks(TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.usb=self.root/'usb'
        self.port=self.usb/'1-2.3'
        self.port.mkdir(parents=True)
        (self.port/'idVendor').write_text('18d1')
        (self.port/'serial').write_text('fixture')
        (self.port/'idProduct').write_text('4ee0')
        self.enterContext(patch.object(owner,'USB',self.usb))
        self.enterContext(patch.object(owner.os,'access',return_value=True))
        self.enterContext(redirect_stdout(StringIO()))
        self.props=dict(owner.ANDROID,**{'gsm.version.baseband':owner.factory.RADIO})
        self.battery='level: 85\nscale: 100\ntemperature: 310\nhealth: 2'
        self.thermal='Thermal Status: 0'
        self.update='CURRENT_OP: UPDATE_STATUS_IDLE'
        self.auth=['device']
        self.after='fixture'
        self.result={'steps':[]}
        self.pins={}
        self.actions=[]
        for _,name in owner.STEPS:
            (self.root/name).write_bytes(name.encode())
            self.pins[name]=(hashlib.sha256(name.encode()).hexdigest(),len(name))
        self.vars=dict(owner.EXPECTED,serialno='fixture')
        self.vars['max-download-size']='0xf900000'
        self.real_client=owner.client
        mock=patch.object(owner,'client',side_effect=self.client)
        mock.start()
        self.addCleanup(mock.stop)

    def client(self,args,seconds=6):
        if args[0]==owner.ADB:
            if args[1:]==['devices']:
                state=self.auth.pop(0) if len(self.auth)>1 else self.auth[0]
                return 'List of devices attached\nfixture\t'+state
            self.assertEqual(args[1:3],['-s','fixture'])
            if args[3:]==['get-serialno']:
                return 'fixture'
            if args[3:]==['reboot','bootloader']:
                self.actions.append(('adb','bootloader'))
                if self.after is not None:
                    (self.port/'idProduct').write_text('4ee0')
                    (self.port/'serial').write_text(self.after)
                return ''
            self.assertEqual(args[3],'shell')
            if args[4]=='getprop':
                return self.props[args[5]]
            self.assertEqual(args[4],'dumpsys')
            return {'battery':self.battery,'thermalservice':self.thermal,
                    'android.os.UpdateEngineService':self.update}[args[-1]]
        self.assertEqual(args[0],owner.FASTBOOT)
        if args[1:]==['devices']:
            return 'fixture\tfastboot' if (self.port/'idProduct').read_text()=='4ee0' else ''
        self.assertEqual(args[1:3],['-s','fixture'])
        op,name=args[3:]
        if op=='getvar':
            return name+': '+self.vars[name]+'\nFinished. Total time: 0.01s'
        self.actions.append((op,Path(name).name))
        return 'Sending OKAY'+ ('\nBooting OKAY' if op=='boot' else '')

    def android(self):
        (self.port/'idProduct').write_text('4ee7')

    def launch(self):
        s,port=owner.enter_bootloader(self.result)
        owner.send(self.root,s,self.pins,self.result['steps'],port)

    def test_automatic(self):
        self.android()
        self.props['gsm.version.baseband']+=','+owner.factory.RADIO
        self.launch()
        self.assertEqual(tuple(self.actions),(('adb','bootloader'),*owner.STEPS))
        self.assertNotIn('fixture',json.dumps(self.result))

    def test_main_authorizes_both_paths_once(self):
        def observe(s,port,result):
            self.assertEqual((s,port),('fixture',self.port))
            result.update(android='PASS',acm='PASS',samples=[[85,310,40000,4000000]]*2)
        (self.root/'SHA256SUMS').touch()
        for entry in ('android','fastboot'):
            self.actions.clear()
            if entry=='android':
                self.android()
            with patch.object(owner,'ROOT',self.root),patch.object(Path,'home',return_value=self.root), \
                 patch.object(owner,'check',return_value=self.pins),patch.object(owner.os,'getuid',return_value=1000), \
                 patch.object(owner.sys.stdin,'isatty',return_value=True),patch.object(owner.sys.stdout,'isatty',return_value=True), \
                 patch.object(owner,'observe',side_effect=observe),patch('builtins.input',return_value=' RESCUE ') as ask, \
                 patch.object(owner.sys,'argv',['owner.py','rescue']):
                owner.main()
            ask.assert_called_once()
            self.assertEqual(self.actions.count(('adb','bootloader')),int(entry=='android'))
            self.assertEqual(tuple(self.actions[-3:]),owner.STEPS)
        reports=[json.loads(p.read_text()) for p in self.root.glob('nura-rescue-*/report.json')]
        self.assertEqual({r['entry'] for r in reports if r['status']=='PASS'},{'android','fastboot'})
        self.assertNotIn('fixture',json.dumps(reports))

    def test_port_change_before_send(self):
        old=self.port
        self.port=old.rename(self.usb/'2-3')
        with self.assertRaises(ValueError):
            owner.send(self.root,'fixture',self.pins,[],old)
        self.assertFalse(self.actions)

    def test_snapshot_after_reboot(self):
        self.android()
        self.vars['snapshot-update-status']='merging'
        with self.assertRaisesRegex(ValueError,'snapshot'):
            self.launch()
        self.assertEqual(self.actions,[('adb','bootloader')])

    def test_direct_without_adb(self):
        run=owner.client
        with patch.object(owner.os,'access',return_value=False):
            self.launch()
        self.assertTrue(all(c.args[0][0]==owner.FASTBOOT for c in run.call_args_list))
        self.assertEqual(tuple(self.actions),owner.STEPS)

    def test_wrong_android(self):
        self.android()
        for key in self.props:
            with self.subTest(key=key),patch.dict(self.props,{key:'wrong'}),self.assertRaises(ValueError):
                self.launch()
        self.assertFalse(self.actions)

    def test_unsafe_android(self):
        self.android()
        for key,value in [('battery',self.battery.replace('85','69')),
                          ('battery',self.battery.replace('310','351')),
                          ('thermal','Thermal Status: 2'),('thermal',''),
                          ('update','status: UPDATE_STATUS_UPDATED_NEED_REBOOT'),
                          ('update','CURRENT_OP: UPDATE_STATUS_DOWNLOADING'),
                          ('update',self.update+'\n'+self.update),
                          ('update',self.update+'\nUPDATE_STATUS_VERIFYING')]:
            with self.subTest(key=key),patch.object(self,key,value),self.assertRaises(ValueError):
                self.launch()
        self.assertFalse(self.actions)

    def test_authorization_and_restricted_update_engine(self):
        self.android()
        self.update=''
        self.auth=['unauthorized','device']
        with patch.object(owner.time,'sleep'):
            self.launch()
        self.assertEqual(self.actions.count(('adb','bootloader')),1)

    def simulate_process(self,reply):
        # Keep the actual client parser in the loop, including stderr and exit codes.
        def run(args,**kw):
            out=self.client(args)
            if args[-1]=='android.os.UpdateEngineService':
                return subprocess.CompletedProcess(args,*reply)
            return subprocess.CompletedProcess(args,0,out,'')
        self.enterContext(patch.object(owner.subprocess,'run',side_effect=run))
        self.enterContext(patch.object(owner,'client',self.real_client))

    def test_update_dump_failed_transaction(self):
        self.android()
        self.simulate_process((0,'',"Error with service 'android.os.UpdateEngineService' while dumping: FAILED_TRANSACTION\n"))
        self.launch()
        self.assertEqual(self.result['ota'],'unavailable')
        self.assertEqual(tuple(self.actions),(('adb','bootloader'),*owner.STEPS))

    def test_failed_transaction_cannot_mask_ota_or_usb_failure(self):
        self.android()
        for reply in [(1,'',owner.UPDATE_FAILED),(0,self.update,owner.UPDATE_FAILED),
                      (0,'status: UPDATE_STATUS_DOWNLOADING',owner.UPDATE_FAILED),
                      (0,'',owner.UPDATE_FAILED+'\nadb: device fixture offline'),
                      (0,'','unexpected fixture'),(1,'','adb: device fixture offline')]:
            with self.subTest(reply=reply):
                self.simulate_process(reply)
                with self.assertRaisesRegex(ValueError,'UpdateEngineService') as error:
                    self.launch()
                self.assertNotIn('fixture',str(error.exception))
        self.assertFalse(self.actions)

    def test_stderr_is_scoped_and_redacted(self):
        for cmd in [['shell','dumpsys','battery'],['shell','getprop','ro.product.device'],
                    ['reboot','bootloader']]:
            for error in (owner.UPDATE_FAILED,'unexpected fixture'):
                with patch.object(owner.subprocess,'run',return_value=subprocess.CompletedProcess([],0,'',error)), \
                     self.assertRaisesRegex(ValueError,' '.join(cmd)) as caught:
                    self.real_client([owner.ADB,'-s','fixture',*cmd])
                self.assertNotIn('fixture',str(caught.exception))

    def test_check_android_never_reboots_or_invokes_fastboot(self):
        self.android()
        self.simulate_process((0,'',owner.UPDATE_FAILED))
        with patch.object(owner,'check',return_value=self.pins),patch.object(owner.os,'getuid',return_value=1000), \
             patch('builtins.input') as ask,patch.object(owner.sys,'argv',['owner.py','rescue','--check-android']):
            owner.main()
        ask.assert_not_called()
        self.assertFalse(self.actions)
        calls=[c.args[0] for c in owner.subprocess.run.call_args_list]
        self.assertEqual(calls[-1][-1],'android.os.UpdateEngineService')
        self.assertTrue(all(a[0]==owner.ADB for a in calls))
        self.assertIn('статус недоступен',owner.sys.stdout.getvalue())

    def test_wrong_device_after_reboot(self):
        self.android()
        self.after='other'
        with self.assertRaises(ValueError):
            self.launch()
        self.assertEqual(self.actions,[('adb','bootloader')])

    def test_no_retry(self):
        self.android()
        self.after=None
        with patch.object(owner.time,'monotonic',side_effect=[0,1,32]),self.assertRaisesRegex(ValueError,'30 с'):
            self.launch()
        self.assertEqual(self.actions,[('adb','bootloader')])

    def test_no_usb_or_many(self):
        for count in (0,2):
            ports=[self.usb/'2-1',self.port]
            for n,port in enumerate(ports):
                port.mkdir(exist_ok=True)
                (port/'idVendor').write_text('18d1' if n<count else '')
            with self.assertRaises(ValueError):
                self.launch()
        self.assertFalse(self.actions)
        owner.client.assert_not_called()

    def test_cancel_and_dry_run_never_probe(self):
        self.android()
        with patch.object(owner,'check',return_value=self.pins),patch.object(owner.os,'getuid',return_value=1000), \
             patch.object(owner.sys.stdin,'isatty',return_value=True),patch.object(owner.sys.stdout,'isatty',return_value=True), \
             patch('builtins.input',return_value='no'), \
             patch.object(owner.sys,'argv',['owner.py','rescue']):
            with self.assertRaisesRegex(ValueError,'Отменено'):
                owner.main()
            owner.sys.argv.append('--dry-run')
            owner.main()
        owner.client.assert_not_called()

    def test_one(self):
        owner.send(self.root,'fixture',self.pins,[],self.port)
        self.assertEqual(tuple(self.actions),owner.STEPS)

    def test_gate(self):
        for k in self.vars:
            with self.subTest(k=k),patch.dict(self.vars,{k:'0'}),self.assertRaises(ValueError):
                owner.send(self.root,'fixture',self.pins,[],self.port)
        self.assertFalse(self.actions)

    def test_tamper(self):
        (self.root/'boot.img').write_bytes(b'bad')
        with self.assertRaises(ValueError):
            owner.send(self.root,'fixture',self.pins,[],self.port)
        self.assertEqual(tuple(self.actions),owner.STEPS[:2])

    def test_multiple(self):
        with patch.object(owner,'client',return_value='fixture fastboot\nx fastboot'),self.assertRaises(ValueError):
            owner.select()


class Telemetry52(TestCase):
    def test_events(self):
        result=dict(menu=[],samples=[],exit='not received')
        for state in (b'0 0 0',b'0 0 0',b'1 1 0',b'1 1 2'):
            owner.receive52(b'NURA52 RESCUE 70 260 45000 3900000 '+state,result)
        owner.receive52(b'NURA52 RESCUE 70 260 45000 3900000 0 1 9',result)
        self.assertEqual(len(result['samples']),4)
        self.assertEqual([m['page'] for m in result['menu']],['health','return'])
        self.assertEqual(result['exit'],'owner')


if __name__=='__main__':
    main()
