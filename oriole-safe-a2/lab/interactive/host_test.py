"""Strictly offline. Never call a client, touch /sys, or start a monitor on a real tty."""
from pathlib import Path
import hashlib, os, tempfile, json
from unittest.mock import patch,Mock
from launcher import detect,transmit,transition,Stop,Attempt
def refused(fn):
    try:fn()
    except (Stop,FileExistsError):return
    raise AssertionError('accepted')
with tempfile.TemporaryDirectory() as t:
    d=Path(t)
    s='SYNTHETIC'
    digest=hashlib.sha256(s.encode()).hexdigest()
    def device(name,s):
        p=d/name;p.mkdir()
        for key,v in [('idVendor','18d1'),('idProduct','4ee0'),('serial',s)]:(p/key).write_text(v)
    device('2-3','different')
    refused(lambda:detect('fastboot',digest,d))
    device('2-4',s)
    assert detect('fastboot',digest,d)==(s,'2-4')
    refused(lambda:detect('adb',digest,d))
    device('2-5',s)
    refused(lambda:detect('fastboot',digest,d))
    log=d/'2-3/events.jsonl'
    log.write_text(''.join(json.dumps(dict(source=src,text=text))+'\n' for src,text in [
        ('event','kernel-ready'),('host-usb','KERNEL[5.1] remove /usb2/2-4 (usb)\nKERNEL[5.3] add /usb2/2-4 (usb)'),
        ('host-kernel',json.dumps(dict(__MONOTONIC_TIMESTAMP='5200000',MESSAGE='usb 2-4: new idVendor=18d1, idProduct=4ee0')))]))
    proc=Mock();proc.poll.return_value=None
    assert transition(proc,d,'2-4',5)==(2,True)
    assert transition(proc,d,'2-3',5)==(0,False)
    assert transition(proc,d,'2-4',6)==(0,False)
    with log.open('a') as out:out.write(json.dumps(dict(source='event',text='kernel stream lost'))+'\n')
    refused(lambda:transition(proc,d,'2-4',5))
    for fail in range(4):
        r=d/str(fail);r.mkdir()
        os.mkfifo(r/'fb.pipe')
        fd=os.open(r/'fb.pipe',os.O_RDONLY|os.O_NONBLOCK)
        calls=[]
        def fake(cmd,**kwargs):
            assert cmd[:3]==['/usr/bin/fastboot','-s',s]
            calls.append((cmd[3],Path(cmd[4]).name))
            bad=len(calls)==fail
            return Mock(returncode=int(bad),stdout=b'FAILED' if bad else b'OKAY\n'+(b'Booting    OKAY\n' if cmd[3]=='boot' else b''))
        with patch('launcher.sp.run',fake):
            test=lambda:transmit(r,s,lambda:None,Attempt())
            if fail:refused(test)
            else:test()
            refused(test)
        assert calls==[('stage','ram-overlays.img'),('stage','vendor_boot.img'),('boot','boot.img')][:(fail or 3)]
        os.close(fd)
print('PASS isolated selection, port, readiness, success, failure at each step, no retry')
