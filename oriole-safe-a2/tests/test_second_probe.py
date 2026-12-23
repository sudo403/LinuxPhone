import json
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock

from lab.live.monitor import KernelStream
from safe.first_probe import ROOT, NAMES

SAMPLE=b'{"__MONOTONIC_TIMESTAMP":"8587283446","_TRANSPORT":"kernel","MESSAGE":"sample USB"}\n'


class SecondProbe(unittest.TestCase):
    def test_pins(self):
        first,second=[json.loads((ROOT/'lab'/n/'images.json').read_text()) for n in ('first','second')]
        self.assertEqual(set(second),NAMES)
        self.assertEqual(first['ram-overlays.img'],second['ram-overlays.img'])
        for name in ('boot.img','vendor_boot.img'):
            self.assertNotEqual(first[name][0],second[name][0])

    def test_kernel_gate(self):
        log=Mock()
        stream=KernelStream(log)
        stream.feed(SAMPLE[:15])
        log.write.assert_not_called()
        stream.deadline=0
        with self.assertRaises(TimeoutError):stream.check()
        for bad in (b'Operation not permitted\n',b'{}\n',SAMPLE.replace(b'kernel',b'stdout')):
            with self.assertRaises(ValueError):KernelStream(log).feed(bad)
        with self.assertRaises(EOFError):KernelStream(log).feed(b'')
        self.assertFalse(stream.ready)

    def test_separate_pty_and_journal(self):
        # No USB, real journal, sudo or device commands in this test.
        with tempfile.TemporaryDirectory() as tmp:
            master,slave=os.openpty()
            rd,wr=os.pipe()
            for fd in (master,slave,rd,wr):self.addCleanup(os.close,fd)
            cmd=[sys.executable,'-I',ROOT/'lab/live/monitor.py','--logs',tmp,
                 '--kernel-stdin','--fastboot-fd',str(rd),'--test-pty',os.ttyname(slave)]
            with subprocess.Popen(cmd,pass_fds=(rd,),stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE,stderr=subprocess.PIPE) as proc:
                try:
                    def line():
                        self.assertTrue(select.select([proc.stdout],[],[],4)[0])
                        return proc.stdout.readline().strip()
                    path=Path(line().decode())/'events.jsonl'
                    proc.stdin.write(SAMPLE[:9])
                    proc.stdin.flush()
                    os.write(wr,b'FB test\n')
                    proc.stdin.write(SAMPLE[9:]+SAMPLE)
                    proc.stdin.flush()
                    self.assertEqual(line(),b'KERNEL READY')
                    proc.stdin.close()
                    def wait_for(word):
                        for _ in range(150):
                            if word in path.read_text():return
                            time.sleep(.02)
                        self.fail(word)
                    wait_for('kernel stream lost')
                    os.write(master,b'ORIOLE RAM ONLY probe=2\n')
                    wait_for('ORIOLE RAM ONLY')
                    wait_for('FB test')
                    proc.kill()
                    proc.wait(timeout=3)
                    rows=[json.loads(x) for x in path.read_text().splitlines()]
                    self.assertEqual([json.loads(r['text']) for r in rows if r['source']=='host-kernel'],
                                     [json.loads(SAMPLE)]*2)
                    self.assertEqual(0o600,path.stat().st_mode & 0o777)
                finally:
                    if proc.poll() is None:proc.kill()
