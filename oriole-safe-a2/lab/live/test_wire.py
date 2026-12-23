"""Linux mock wire only. A pair of PTYs connects host collector to native link.c."""
import os,tty,time,subprocess,sys,signal,threading,hashlib,json,uuid,select,tempfile
from pathlib import Path
from monitor import SHA,SIZE,Log,Wire
here=Path(__file__).resolve().parent
def pairs():
    a,b=os.openpty()
    tty.setraw(b)
    return a,b,os.ttyname(b)
def cp(a,b,stop):
    try:
        while not stop.is_set():
            if not select.select([a],[],[],.1)[0]:continue
            data=os.read(a,65536)
            if not data:return
            while data:
                n=os.write(b,data); data=data[n:]
    except OSError:pass
def waitmsg(path,st,limit=8):
    start=time.monotonic()
    while time.monotonic()-start<limit:
        if path.exists() and st in path.read_text():return
        time.sleep(.05)
    raise RuntimeError(st)
def main():
    a,b,name=pairs()
    c,d,peer=pairs()
    stop=threading.Event()
    relay=[threading.Thread(target=cp,args=(x,y,stop),daemon=True) for x,y in [(a,c),(c,a)]]
    for t in relay:t.start()
    with tempfile.TemporaryDirectory(dir=os.environ['D']) as temp:
        root=Path(temp)
        img=Path(os.environ['O'])/'nura.sqfs'
        host=subprocess.Popen([sys.executable,here/'monitor.py','--image',img,'--test-pty',name,'--fastboot-stdin','--logs',root/'logs'],stdout=subprocess.PIPE,stdin=subprocess.PIPE,text=True)
        try:
            log=Path(host.stdout.readline().strip())/'events.jsonl'
            host.stdin.write('SIMULATED FASTBOOT stream\n');host.stdin.flush()
            waitmsg(log,'connected')
            bid=str(uuid.uuid4())
            output=root/'file'
            start=time.monotonic()
            rc=subprocess.run(['./native',peer,'receive',str(SIZE),SHA,output,bid],timeout=125)
            assert rc.returncode==0,rc
            with output.open('rb') as f: assert hashlib.file_digest(f,'sha256').hexdigest()==SHA
            assert output.stat().st_size==SIZE
            print('PTY bytes and SHA-256 OK',SIZE,SHA,'seconds',round(time.monotonic()-start,2))
            os.write(d,('ORIOLE VERIFIED '+SHA+'\nORIOLE HEARTBEAT '+bid+' 14\n').encode())
            waitmsg(log,'hash-confirmed-by-target')
            assert 'SIMULATED FASTBOOT' in log.read_text()
            stop.set()
            for t in relay:t.join(timeout=2);assert not t.is_alive()
            os.close(a);os.close(b)
            waitmsg(log,'disconnected')
            print('disconnect OK')
            # Linux can recycle the original PTY number once its last fd closes.
            time.sleep(.25)
            aa,bb,newname=pairs()
            assert name==newname,(name,newname)
            for _ in range(6):
                os.write(aa,b'AFTER_RECONNECT\n');time.sleep(.25)
                if 'AFTER_RECONNECT' in log.read_text():break
            waitmsg(log,'AFTER_RECONNECT')
            print('reconnect OK')
            newbid=str(uuid.uuid4())
            os.write(aa,('ORIOLE HEARTBEAT '+newbid+' 1\n').encode())
            log2=Path(host.stdout.readline().strip())/'events.jsonl'
            assert log!=log2
            waitmsg(log2,newbid)
            os.write(aa,b'FINAL DURABLE RECORD\n')
            waitmsg(log2,'FINAL DURABLE RECORD')
            time.sleep(.2)
            host.kill();host.wait()
            assert host.returncode==-signal.SIGKILL
            for p in (log,log2):
                rows=[json.loads(x) for x in p.read_text().splitlines()]
                assert all('utc' in r and 'monotonic_ns' in r for r in rows)
            assert 'FINAL DURABLE RECORD' in log2.read_text()
            print('new boot directory + SIGKILL recovery OK')
        finally:
            if host.poll() is None:host.kill();host.wait()
    class Recorder:
        def __init__(self): self.rows=[]
        def write(self,*v):self.rows.append(str(v))
        def identify(self,_):pass
    r=Recorder();w=Wire(r,True)
    for size,h in ((SIZE+1,SHA),(SIZE,'0'*64)):
        w.ingest(f'ORIOLE READY live1 {size} {h} {bid}\n'.encode(),True)
        assert not w.out
    w.ingest(f'ORIOLE READY live1 {SIZE} {SHA} {bid}\n'.encode(),False)
    assert not w.out
    w.heartbeat=w.last=time.monotonic()-30
    w.watch()
    assert any('silent' in row for row in r.rows) and any('heartbeat-missing' in row for row in r.rows)
    print('reject wrong size, wrong hash, diagnostic-only interface + detect silence OK')
if __name__=='__main__':main()
