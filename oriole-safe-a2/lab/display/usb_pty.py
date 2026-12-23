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
monitor=Path(sys.argv[1]) if len(sys.argv)>1 else here.parent/'live/monitor.py'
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
    proc,m,s=make(3500)
    time.sleep(.65)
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
        beats=[int(n) for n in re.findall(r'NURA \S+ PID=1 beat=\d+ uptime_ms=(\d+)',data)]
        assert len(beats)>=3 and beats==sorted(set(beats)),beats
        for key in ('ORIOLE HEARTBEAT','FIRST-BOOT-MARKER','ufs=disabled','tty=PTY',
                    'fb_exit=1','fb_errno=19','dtbo=oriole-20304-10000','ATTR fixture=ok'):
            assert key in data,key
        assert any(x['text'].startswith('disconnected ') for x in rows)
        assert all('monotonic_ns' in r and 'utc' in r for r in rows)
        print('PASS late open, graphics failure, loss of cable, monotonic PID1',beats,flush=True)
        print('persisted bytes',len(data),'records',len(rows),flush=True)
        host.kill()
        host.wait(timeout=3)
        assert all(json.loads(line) for line in path.read_text().splitlines())
        print('PASS monitor hard stop after disconnect, JSONL retained')
    finally:
        if host.poll() is None:
            host.terminate()
            host.wait(timeout=3)
        os.close(s)
    summary=[sys.executable,here/'usb_summary.py',logs]
    sp.run(summary,check=True)
    saved=logs/'phone-kmsg.txt'
    assert b'FIRST-BOOT-MARKER' in saved.read_bytes()
    assert saved.stat().st_mode & 0o777==0o600
    assert b'unchanged' in sp.check_output(summary)
    print('PASS immutable extraction and PID1 evidence')
    import usb_summary
    synthetic=d/'fixture.jsonl'
    def line(source,text):
        return json.dumps({'source':source,'text':text})+'\n'
    frame='ORIOLE KMSG offset=0 bytes=6\nabc123\n'
    test=''.join(line('phone',c) for c in frame)
    test+=line('phone','ORIOLE KMSG offset=6 bytes=4\nab')+line('event','disconnected PTY')
    test+=line('phone','cd\nORIOLE KMSG offset=3 bytes=6\n123def\n')
    test+=line('phone','ORIOLE KMSG offset=3 bytes=6\nbadbad\n')
    test+=line('phone','ORIOLE KMSG offset=10 bytes=3\nxyz\n')
    synthetic.write_text(test+'{"source":"phone"')
    beats,blob,n,size,err,bad=usb_summary.analyze(synthetic)
    assert not beats and (n,size,bad)==(12,13,2)
    assert blob==b'abc123def\n[missing phone kmsg 9..9]\nxyz'
    print('PASS partial records, loss boundary, overlapping replay, conflict rejection, gap markers')
    pair=usb_summary.BEAT.search(data.encode()).group().decode()+'\n'
    synthetic.write_text(line('phone',pair*3))
    assert len(usb_summary.analyze(synthetic)[0])==1
    synthetic.write_text(line('phone',pair+pair.replace('01234567','fedcba98')))
    try:
        usb_summary.analyze(synthetic)
    except ValueError as exc:
        assert 'mixed boot IDs' in str(exc)
    else:
        raise AssertionError('mixed sessions accepted')
    print('PASS duplicate beats not counted, mixed boot IDs refused')
