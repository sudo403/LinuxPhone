"""NI-01 host-only integration. Fake USB sysfs, transport clients, monitor and time."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import launcher as app
from safe.installer import PROP, PROBE_PROPS, digest
from tests.test_ram_preflight import fixture

SERIAL = 'TESTONLY'
PORT = '2-4.1'


class Trial(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.usb = self.root/'usb'
        self.base = self.root/'baseline'
        for p in (self.usb, self.base, self.root/'logs'):
            p.mkdir()
        self.device()
        facts = fixture()
        identity = digest(SERIAL.encode())
        self.android = dict(facts['android'], id=identity, dtbo_idx='0')
        self.fb = dict(facts['before'], id=identity, max_download=261095424)
        for name, data in [('stock',dict(facts['stock'],id=identity,dtbo_idx='0')),
                           ('baseline',dict(self.fb,locked=True))]:
            (self.base/(name+'.json')).write_text(json.dumps(data))
        self.commands = []
        self.transfers = []
        self.answers = []
        self.reboots = 0
        self.checks = 0
        self.now = 100.
        self.tick = 0
        self.proc = Mock(pid=123456)
        self.proc.poll.return_value = None
        self.r = None
        self.failure = ''
        self.out = io.StringIO()
        self.manual = False

    def device(self, serial=SERIAL, port=PORT, pid='4ee7'):
        d = self.usb/port
        d.mkdir(exist_ok=True)
        for key,value in [('idVendor','18d1'),('idProduct',pid),('serial',serial)]:
            (d/key).write_text(value+'\n')

    def log(self, src, msg):
        with self.events.open('a') as f:
            print(json.dumps(dict(utc='TEST',source=src,text=msg)),file=f)

    def start_monitor(self, cmd, **kw):
        self.assertEqual(cmd[:2],['bash',app.V/'host-log.sh'])
        self.assertEqual(kw['env']['NURA_PORT'],PORT)
        self.r = cmd[2]
        self.assertTrue((self.r/'android.json').exists())
        self.pipe = os.open(self.r/'fb.pipe',os.O_RDONLY | os.O_NONBLOCK)
        self.addCleanup(os.close,self.pipe)
        self.events = self.r/'session/events.jsonl'
        self.events.parent.mkdir()
        self.log('host-usb','monitor will print the received events for:\n')
        self.log('event','kernel-ready')
        if self.failure=='stale':
            self.log('host-usb',f'KERNEL[90] remove /usb2/{PORT} (usb)\nKERNEL[91] add /usb2/{PORT} (usb)\n')
            self.log('host-kernel',json.dumps({'__MONOTONIC_TIMESTAMP':'91000000','MESSAGE':f'usb {PORT}: idVendor=18d1, idProduct=4ee0'}))
        if self.failure=='changed_before':
            self.device('another')
        return self.proc

    def sleep(self, seconds):
        self.assertLessEqual(seconds,.15)
        self.now += seconds
        self.tick += 1
        if self.failure=='interrupt':
            raise KeyboardInterrupt
        if self.failure in ('timeout','stale'):
            return
        if self.tick==1:
            (self.usb/PORT).rename(self.root/'gone')
            if self.failure!='missing_remove':
                self.log('host-usb',f'KERNEL[{self.now}] remove /usb2/{PORT} (usb)\n')
        if self.tick==2 and self.failure!='cable':
            self.device('different' if self.failure=='other' else SERIAL,
                        '2-3' if self.failure=='port' else PORT,'4ee0')
            # Delivery can split a udev line. The journal timestamp precedes add.
            self.log('host-usb',f'KERNEL[{self.now}] add /usb2/')
            self.log('host-usb',f'{PORT} (usb)\n')
        if self.tick==3 and self.failure not in ('cable','no_kernel'):
            self.log('host-kernel',json.dumps({
                '__MONOTONIC_TIMESTAMP': '100150000',
                'MESSAGE': f'usb {PORT}: New USB device found, idVendor=18d1, idProduct=4ee0'}))

    def check_output(self, argv, **kw):
        self.assertEqual(argv[1:3],['-s',SERIAL])
        if argv[0]==app.ADB:
            self.assertEqual(argv[3:5],['shell','getprop'])
            return 'test\n'
        self.assertEqual(argv[0],app.FB)
        self.assertEqual(argv[3],'getvar')
        self.assertIn('is-userspace',self.commands)
        key=argv[4]
        val={'enter-reason':'vol down pressed' if self.manual or self.failure=='reason' else 'reboot bootloader',
             'is-ramdump-mode':'yes' if self.failure=='ramdump' else 'no'}[key]
        return f'{key}: {val}\nFinished. Total time: 0.01s\n'

    def run_client(self, argv, **kw):
        def reply(stdout='',stderr='',code=0):
            return subprocess.CompletedProcess(argv,code,stdout,stderr)
        if argv==['bash',app.V/'host-check.sh'] or argv==['/usr/bin/sudo','-v']:
            return reply()
        self.assertEqual(argv[1:3],['-s',SERIAL])
        q=argv[-1]
        self.commands.append(q)
        if argv[0]==app.ADB:
            if q=='get-state':
                self.checks+=1
                if self.failure=='unauthorized' or self.failure=='expired' and self.checks==2:
                    return reply('','unauthorized',1)
                return reply('device\n')
            if q=='get-serialno':
                return reply(SERIAL+'\n')
            if q=='bootloader':
                self.assertEqual(argv[3:],['reboot','bootloader'])
                self.assertEqual(self.checks,2)
                self.assertEqual(self.answers,['ДА'])
                self.assertTrue(self.events.exists())
                self.reboots+=1
                if self.failure=='reboot':
                    return reply(b'',b'error',1)
                if self.failure=='reboot_timeout':
                    raise subprocess.TimeoutExpired(argv,6)
                return reply(b'',b'')
            if q=='battery':
                return reply('level: 90\nscale: 100\n')
            self.assertEqual(argv[3:5],['shell','getprop'])
            props={v:self.android[k] for k,v in {**PROP,**PROBE_PROPS}.items()}
            props.update({'ro.boot.flash.locked':'0','ro.boot.slot_suffix':'_a'})
            return reply(props[q]+'\n')
        self.assertEqual(argv[0],app.FB)
        if argv[3]!='getvar':
            self.assertIn('RAM NI-01',self.answers)
            self.assertIn(argv[3],('stage','boot'))
            self.transfers.append((argv[3],Path(q).name))
            if self.failure=='during_stage':
                raise KeyboardInterrupt
            if self.failure=='stage_failure':
                return reply(b'FAILED',b'',1)
            return reply(b'OKAY\n'+(b'Booting  OKAY\n' if argv[3]=='boot' else b''),b'')
        self.assertGreaterEqual(self.tick,3)
        values={'serialno':'foreign' if self.failure=='fb_serial' else SERIAL,
                'is-userspace':'yes' if self.failure=='fastbootd' else 'no',
                'product':'oriole','version-bootloader':app.BL,'version-baseband':app.RADIO,
                'current-slot':'a','unlocked':'yes','slot-count':'2',
                'snapshot-update-status':'none','max-download-size':'261095424'}
        if q.startswith('partition-size:'):
            value='0x10000000'
        elif q.startswith('slot-') and ':' in q:
            value=self.fb[q[5:].replace(':','')]
            if self.failure=='baseline' and q=='slot-retry-count:a':
                value='1'
        else:
            value=values[q]
        return reply('',f'{q}: {value}\nFinished. Total time: 0.01s\n')

    def answer(self, prompt):
        if 'Следите' in prompt:
            self.device()
            return 'A'
        if 'Оставьте монитор' in prompt:
            return ''
        if '[ДА]' in prompt:
            self.assertEqual(self.checks,1)
            self.answers.append('ДА')
            return 'ДА'
        if '[RAM NI-01]' in prompt:
            self.assertTrue((self.r/'reason-before.log').exists())
            if self.failure=='before_stage':
                raise KeyboardInterrupt
            if self.failure=='cancel':
                return ''
            if self.failure=='changed_after':
                self.log('host-usb',f'KERNEL[{self.now}] remove /usb2/{PORT} (usb)\n')
            self.answers.append('RAM NI-01')
            return 'RAM NI-01'
        self.assertIn('[ANDROID]',prompt)
        return 'ANDROID'

    def exercise(self, failure='', manual=False):
        self.failure=failure
        self.manual=manual
        clock=Mock(monotonic=lambda:self.now,sleep=self.sleep)
        cli=['nura-run','boot']+(['--manual-fastboot'] if manual else [])
        with contextlib.ExitStack() as stack:
            use=stack.enter_context
            use(patch.multiple(app,P=self.root,BASE=self.base,USB=self.usb,time=clock,
                               check=Mock(),files=Mock(return_value=67108864)))
            use(patch.object(app.os,'killpg'))
            use(patch.object(sys,'argv',cli))
            use(patch.object(sys.stdin,'isatty',return_value=True))
            use(patch('builtins.input',self.answer))
            use(patch.multiple(app.sp,run=self.run_client,check_output=self.check_output,Popen=self.start_monitor))
            use(contextlib.redirect_stdout(self.out))
            if failure:
                with self.assertRaises(SystemExit) as error:
                    app.main()
                after=failure in ('during_stage','stage_failure')
                self.assertIn('после начала' if after else 'до передачи',str(error.exception))
                if failure in ('interrupt','during_stage','before_stage'):
                    self.assertIn('Ctrl+C',str(error.exception))
                self.assertEqual(len(self.transfers),int(after))
            else:
                app.main()
                self.assertEqual(self.answers,['ДА','RAM NI-01'])
                self.assertEqual(self.transfers,[('stage','ram-overlays.img'),
                    ('stage','vendor_boot.img'),('boot','boot.img')])
                self.assertTrue((self.r/'after.json').exists())
        expected=0 if manual or failure in ('unauthorized','changed_before','expired') else 1
        self.assertEqual(self.reboots,expected)
        if self.r:
            self.proc.wait.assert_called_once()
            html=(self.r/'session-report.html').read_text()
            if failure:
                self.assertIn('STOP',html)
            else:
                self.assertIn('bootloader verified',html)
                self.assertIn('Android USB remove',html)
        if failure in ('timeout','cable','no_kernel'):
            self.assertAlmostEqual(self.now,130.)

    def test_normal(self):self.exercise()
    def test_manual_no_reboot(self):self.exercise(manual=True)
    def test_unauthorized(self):self.exercise('unauthorized')
    def test_lost_authorization(self):self.exercise('expired')
    def test_changed_before_reboot(self):self.exercise('changed_before')
    def test_disconnected_cable(self):self.exercise('cable')
    def test_stale_events(self):self.exercise('stale')
    def test_ctrl_c_before_stage(self):self.exercise('before_stage')
    def test_timeout(self):self.exercise('timeout')
    def test_missing_kernel_evidence(self):self.exercise('no_kernel')
    def test_missing_usb_remove(self):self.exercise('missing_remove')
    def test_different_device(self):self.exercise('other')
    def test_moved_port(self):self.exercise('port')
    def test_fastbootd(self):self.exercise('fastbootd')
    def test_wrong_fb_serial(self):self.exercise('fb_serial')
    def test_bad_reason(self):self.exercise('reason')
    def test_ramdump(self):self.exercise('ramdump')
    def test_changed_baseline(self):self.exercise('baseline')
    def test_reboot_error(self):self.exercise('reboot')
    def test_reboot_timeout(self):self.exercise('reboot_timeout')
    def test_cancel_confirmation(self):self.exercise('cancel')
    def test_disconnect_after_confirmation(self):self.exercise('changed_after')
    def test_ctrl_c_wait(self):self.exercise('interrupt')
    def test_ctrl_c_stage(self):self.exercise('during_stage')
    def test_stage_error(self):self.exercise('stage_failure')

if __name__=='__main__':
    unittest.main(verbosity=2)
