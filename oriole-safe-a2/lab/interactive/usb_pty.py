"""Test the production encoder through a pseudoterminal. No USB devices."""
import json
import os
from pathlib import Path
import pty
import re
import subprocess as sp
import sys
import tempfile
import time
import tty

here=Path(__file__).resolve().parent
monitor=Path(sys.argv[1]) if len(sys.argv)>1 else here/'monitor.py'
with tempfile.TemporaryDirectory() as temp:
    d=Path(temp)
    writer=d/'writer'
    sp.run(['clang','-O1','-std=c11','-Wall','-Wextra','-Werror',
            '-fsanitize=address,undefined',str(here/'usb_pty.c'),'-o',writer],check=True)
    def make(ms):
        master,slave=pty.openpty()
        tty.setraw(slave)
        p=sp.Popen([writer,str(master),str(ms)],pass_fds=[master],env={**os.environ,"ASAN_OPTIONS":"detect_leaks=0:halt_on_error=1","UBSAN_OPTIONS":"halt_on_error=1"})
        return p,master,slave
    proc,m,s=make(900)
    assert proc.wait(timeout=4)==0
    os.close(m)
    os.close(s)
    print("PASS nonblocking timeout, no reader, no USB10 receipt, invalid bounds",flush=True)
    proc,m,s=make(6400)
    old=os.ttyname(s)
    time.sleep(.12)
    logs=d/'logs'
    host=sp.Popen([sys.executable,monitor,'--logs',logs,'--test-pty',os.ttyname(s)],stdout=sp.DEVNULL)
    try:
        assert proc.wait(timeout=10)==0
        os.close(m)
        time.sleep(.35)
        assert host.poll() is None
        path,=logs.glob('*/events.jsonl')
        rows=[json.loads(line) for line in path.read_text().splitlines()]
        data=''.join(x['text'] for x in rows if x['source']=='phone')
        beats=[int(n) for n in re.findall(r'NURA \S+ SUP=1 beat=\d+ uptime_ms=(\d+)',data)]
        assert len([x for x in rows if x['source']=='performance' and x['text'].startswith('N32 flight ')])==80
        assert len(beats)>=3 and beats==sorted(set(beats)),beats
        for key in ('ORIOLE HEARTBEAT','FIRST-BOOT-MARKER','ufs=disabled','tty=PTY',
                    'fb_exit=1','fb_errno=19','dtbo=oriole-20304-10000','ATTR fixture=ok'):
            assert key in data,key
        assert any(x['text'].startswith('disconnected ') for x in rows)
        assert all('monotonic_ns' in r and 'utc' in r for r in rows)
        print('PASS late open, graphics failure, loss of cable, monotonic supervisor',beats,flush=True)
        print('persisted bytes',len(data),'records',len(rows),flush=True)
        os.close(s);time.sleep(.25)
        again,m,s=make(1700)
        assert old==os.ttyname(s) and again.wait(timeout=4)==0
        os.close(m);time.sleep(.25)
        assert path.read_text().count("connected /dev/pts/")>=2
        print("PASS reconnect, same PTY number")
        host.kill()
        host.wait(timeout=3)
        assert all(json.loads(line) for line in path.read_text().splitlines())
        print('PASS monitor hard stop after disconnect, JSONL retained')
    finally:
        if host.poll() is None:
            host.terminate()
            host.wait(timeout=3)
        os.close(s)
    from report import report,parse
    report(logs)
    assert list((logs/'screenshots').glob('*.png'))
    assert (logs/'phone-kmsg.txt').read_bytes().startswith(b'6,0,123,-;FIRST-BOOT-MARKER')
    report(logs)
    # Reconnect in the same session. Discard an incomplete frame and reject a conflicting replay.
    q=d/'fragment'
    def msg(src,v):
        return json.dumps(dict(utc='TEST',source=src,text=v))+'\n'
    q.write_text(msg('phone','ORIOLE KMSG offset=0 bytes=4\nab')+msg('event','disconnected tty')+
        msg('phone','ab\nORIOLE KMSG offset=0 bytes=4\ncdef\nORIOLE KMSG offset=0 bytes=4\nxxxx\n')+'{')
    a=parse(q)
    assert a[1]==b'cdef' and 'bad=1' in a[-1]
    print('PASS screenshot CRC, extraction, idempotence, torn JSON, conflicting replay and loss boundary')
    with tempfile.TemporaryDirectory() as test:
        root=Path(test)
        # No real USB enumeration or kernel access in vm-stdin mode.
        proc=sp.Popen([sys.executable,'-B',monitor,'--logs',root,'--vm-stdin'],
                      stdin=sp.PIPE,stdout=sp.PIPE)
        try:
            assert proc.stdout.readline()
            proc.stdin.write(b'partial-data\n')
            proc.stdin.flush()
            until=time.monotonic()+3
            path,=root.glob('*/events.jsonl')
            while 'partial-data' not in path.read_text() and time.monotonic()<until:
                time.sleep(.02)
            proc.terminate()
            assert proc.wait(timeout=4)==0
            rows=[json.loads(line) for line in path.read_text().splitlines()]
            assert rows[-1]['text']=='session-stop' and rows[-2]['text']=='partial-data\n'
        finally:
            if proc.poll() is None:proc.kill();proc.wait()
            proc.stdin.close()
            proc.stdout.close()
    print('PASS orderly SIGTERM, final JSONL record and session-stop')
