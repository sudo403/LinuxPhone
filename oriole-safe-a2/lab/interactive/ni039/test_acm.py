"""Only pseudoterminals and temporary files. No USB or boot operations."""
import errno
import json
import os
from pathlib import Path
import pty
import select
import subprocess
import tempfile
import time
import tty
import unittest
from unittest.mock import patch
from lab.interactive import monitor, stability351
from lab.interactive.ni039 import evidence as ev, suite, test_suite


class TestCapture(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)

    def test_slow_disk(self):
        writer=self.root/'writer'
        subprocess.run(['clang','-O1','-std=c11','-Wall','-Wextra','-Werror',
                        '-fsanitize=address,undefined',Path(__file__).with_suffix('.c'),'-o',writer],check=True)
        master,slave=pty.openpty()
        tty.setraw(slave)
        os.set_blocking(slave,False)
        log=monitor.Log(self.root)
        wire=monitor.Wire(log,None)
        reader=monitor.ACMReader(slave)
        sync=os.fdatasync
        def delayed(fd):
            if not delayed.once and time.monotonic()>=begin+.2:
                delayed.once=True
                time.sleep(3.919)
            sync(fd)
        delayed.once=False
        with subprocess.Popen([writer,str(master)],pass_fds=[master],stderr=subprocess.PIPE,
                              env=dict(os.environ,ASAN_OPTIONS='detect_leaks=0:halt_on_error=1',UBSAN_OPTIONS='halt_on_error=1')) as proc:
            os.close(master)
            begin=time.monotonic()
            with patch.object(os,'fdatasync',delayed):
                while select.select([reader.notify],[],[],6)[0] and reader.receive(wire):
                    pass
            reader.close(wire)
            os.close(slave)
            log.close()
            err=proc.stderr.read().decode()
            self.assertEqual(proc.wait(2),0,err)
            self.assertEqual(reader.total,int(err.split()[0].split('=')[1]))
        self.assertTrue(delayed.once)
        # A Linux PTY hangup can race read(2), returning EIO instead of EOF.
        # Accept both only here, after comparing the writer's exact byte count.
        # Real transport errors still require an incomplete receipt.
        if reader.read_errno:
            self.assertEqual(reader.read_errno,errno.EIO)
            self.assertEqual(reader.end,'read-error-'+str(errno.EIO))
            self.assertIn('acm-incomplete '+reader.end,(log.run/'events.jsonl').read_text())
        else:
            self.assertEqual(reader.end,'tty EOF')
        self.assertGreater(log.max_sync_ns,3900000000)
        path=log.run/'events.jsonl'
        _,life=stability351.wire_records(path)
        life=[r for r in life if 'return_reason' in r]
        self.assertEqual([r['return_reason'] for r in life],[0,1])
        self.assertEqual(life[-1]['return_source'],1)
        print('PTY bytes',reader.total,'peak',reader.peak,'sync ms',log.max_sync_ns//1000000,'L351 received')
        self.assertGreater(reader.max_delay_ns,1_500_000_000)
        # The receipt checks read termination before checking delivery lag.
        reason='потеря данных ACM' if reader.read_errno else 'устаревшая очередь'
        with path.open() as f,self.assertRaisesRegex(suite.Stop,reason):
            ev.receipt(f)

    def test_overflow(self):
        m,s=pty.openpty()
        tty.setraw(s)
        os.set_blocking(s,False)
        log=monitor.Log(self.root)
        reader=monitor.ACMReader(s,limit=1)
        os.write(m,b'a'*8192)
        reader.thread.join(2)
        os.close(m)
        reader.close(monitor.Wire(log,None))
        log.close()
        os.close(s)
        self.assertEqual(reader.end,'queue-overflow')
        self.assertIn('acm-incomplete queue-overflow',(log.run/'events.jsonl').read_text())

    def test_accounting(self):
        phone=dict(source='phone',monotonic_ns=100,acm_rx_ns=80,text='test')
        totals=dict(end='tty EOF',last_ns=80,end_ns=300,bytes=4)
        def read(p=phone,t=totals):
            last=dict(source='acm-rx',monotonic_ns=301,text=json.dumps(t))
            return ev.receipt(map(json.dumps,[p,last]))
        self.assertEqual(read()['silence_ns'],220)
        for bad in [dict(totals,bytes=3),dict(totals,end='queue-overflow'),dict(totals,last_ns=81)]:
            with self.assertRaises(suite.Stop):read(t=bad)
        for rx in [None,-1,101,True]:
            with self.assertRaises(suite.Stop):read(p=dict(phone,acm_rx_ns=rx))

    def test_no_inferred_return(self):
        d=self.root/'fixture'
        with patch.object(ev.report,'one'):
            path=test_suite.synthetic(d,False)
        path.write_text(path.read_text().replace('L351','Z351'))
        ev.report.one(path,d)
        with self.assertRaisesRegex(suite.Stop,'Supervisor L351.*CONFIRMED_SOFTWARE_RETURN_MISSING'):
            ev.verify(d,'power','f'*64,'mock')


if __name__=='__main__':
    unittest.main()
