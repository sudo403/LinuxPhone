"""Native PTY, no devices. Exercise production SHA, receiver and client."""
import hashlib,subprocess as sp,sys,tempfile,os,pty,tty,threading,time
from pathlib import Path
import delivery
here=Path(__file__).resolve().parent
avb=Path.home()/'Apps/LinuxPhone/work/no-ufs-avb/avb/libavb'
def test(corrupt=False,interrupt=False,low=False):
 with tempfile.TemporaryDirectory() as d:
    d=Path(d)
    blob=os.urandom(4*delivery.BLOCK+256)
    path=d/'source'
    path.write_bytes(blob)
    (d/'root03.h').write_text(f'#define ROOT_SIZE {len(blob)}\n#define ROOT_HASH "{hashlib.sha256(blob).hexdigest()}"\n')
    source=(here/'receive03.c').read_text()
    source=source.replace('"/dev/ttyGS1"','getenv("PTY")').replace('#include "diag.h"','#include "diag.h"\n#include <stdlib.h>\n#undef BACK03\n#define BACK03 "result"')
    source=source[:source.index('   CHECK03(mkdir')]+source[source.index('   file=open'):]
    source=source.replace(' CHECK03(handoff03(mode,pin,key));',' if(strcmp(mode,"offline")||*key)return -1;')
    source+='int main(void){static struct shared s;s.start_ns=mono_ns();s.l.avail='+str(1 if low else 4000000)+';s.delivery=1;return transfer03(&s)!=0;}'
    (d/'test.c').write_text(source)
    sp.run(['cc','-DAVB_COMPILATION','-I',avb,'-I',avb/'crypto','-I',here,d/'test.c',avb/'crypto/sha256_impl.c','-o',d/'receive'],check=True)
    m,s=pty.openpty();tty.setraw(s)
    proc=sp.Popen([d/'receive'],cwd=d,env=dict(os.environ,PTY=os.ttyname(s)))
    send=os.write
    delivery.connect=lambda port:os.dup(m)
    hit=False
    def write(fd,b):
        nonlocal hit
        if len(b)>1000 and not hit:
            if corrupt:
                hit=True
                b=bytearray(b);b[0]^=1
            elif interrupt and (d/'result').stat().st_size>=delivery.BLOCK:
                hit=True
                send(fd,b[:200])
                time.sleep(8.6)
                raise OSError('disconnect')
        return send(fd,b)
    os.write=write
    stop=threading.Event()
    def wait():
        proc.wait()
        if proc.returncode:stop.set()
    t=threading.Thread(target=wait);t.start()
    try:
        delivery.send('fixture',path,'offline','',stop,str(100000+__import__('secrets').randbelow(900000)))
        assert not corrupt and not low and (d/'result').read_bytes()==blob
    except RuntimeError:
        assert (corrupt or low) and proc.returncode==1
    finally:
        os.write=send
        if proc.poll() is None:
            try:proc.wait(2)
            except sp.TimeoutExpired:proc.kill()
        t.join()
        os.close(m);os.close(s)
    assert not interrupt or hit
    print('PASS',corrupt,interrupt,low)
if __name__=='__main__':
 test();test(corrupt=True);test(low=True);test(interrupt=True)
