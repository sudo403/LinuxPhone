"""Independent ACM diagnostics against the actual monitor parser, offline."""
import delivery,monitor,os,threading,pty,tty,tempfile,time,secrets
from pathlib import Path

def run(fail):
 with tempfile.TemporaryDirectory() as td:
    d=Path(td);path=d/'root';path.write_bytes(b'x')
    log=monitor.Log(d);wire=monitor.Wire(log,None)
    rows=[]
    journal=delivery.Journal(d,rows.append)
    calls=[]
    m,s=pty.openpty();tty.setraw(s)
    def connect(port):
        calls.append(port)
        return os.dup(m)
    delivery.connect=connect
    def event(status,stage,stamp):
        b=f'NI031 {status} stage={stage} code=fixture_42 fn=fixture errno=0 soc_mC=72000 batt_dC=220 limited=1 reason=0 ram_KiB=6500000 bytes=1 mono_ms={stamp} pct=50 rate_KiBs=12345\n'.encode()
        wire.ingest(b[:18],False);wire.ingest(b[18:],False)
    def device():
        os.read(s,100)
        digest=delivery.hashlib.sha256(b'x').hexdigest()
        os.write(s,f'NURA3 {digest} 1 {"a"*36} 0\n'.encode())
        os.read(s,200)
        os.write(s,b'NEXT 0\n');assert os.read(s,1)==b'x'
        event('VERIFYING','SHA256',1)
        event('COOLING','Cooling',2)
        time.sleep(.3)
        if fail:event('ERROR','SHA256',3)
        else:
            event('PROGRESS','Systemd',3);event('READY','Desktop',4)
        # no final ACM02 response
    t=threading.Thread(target=device,daemon=True);t.start()
    start=time.monotonic()
    try:
        delivery.send('fixture',path,'offline','',threading.Event(),str(100000+secrets.randbelow(900000)),journal)
        assert not fail and journal.state=='READY'
    except RuntimeError as e:
        assert fail and str(e)=='target stopped'
    finally:
        t.join(2);os.close(m);os.close(s);log.close()
    assert len(calls)==1 and time.monotonic()-start<3 and len(rows)==(3 if fail else 4)
    print('PASS split ACM00',journal.state,'without ACM02 reply, no reconnect')
run(True);run(False)
