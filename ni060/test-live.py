"""Drive the two ARM64 receiver applets from init over the same non-seekable stream."""
from pathlib import Path
import fcntl, hashlib, json, os, subprocess as sp, sys, time
from concurrent.futures import ThreadPoolExecutor
n=Path(__file__).resolve().parent
sys.path.insert(0,str(n))
from live import transfer
p=n.parents[3]
lock=os.open(p,os.O_RDONLY)
fcntl.flock(lock,fcntl.LOCK_SH|fcntl.LOCK_NB)
o=p/'outputs/oriole-interactive-06.0'
q=p/'work/dependencies/mesa/host/usr'
busy=p/'work/build2/guest/initrd/bin/busybox'
cmd=['/usr/lib/ld-linux-x86-64.so.2','--library-path',str(q/'lib')+':/usr/lib',q/'bin/qemu-aarch64',busy]
if hashlib.sha256(busy.read_bytes()).hexdigest()!='09f52d938190b3b101505c4011ee1a611c5a61ea745008aa6b37bc8f3cdc0345':
    raise ValueError('unexpected BusyBox')
pins=json.loads((o/'installed-A/manifest.json').read_text())
files=[(o/'userspace/rootfs.sqfs',pins['root.sqfs']),(o/'native/modules.sqfs',pins['modules.sqfs'])]
sizes=[file.stat().st_size for file,_ in files]
if sizes[0]%4096: raise ValueError('unaligned rootfs')
ready=b'NI060-READY\r\n'
def send(fd):
    try:
        return transfer(ready,fd,files,time.monotonic()+190)
    finally:
        os.close(fd)

def rejects(error,fn):
    try: fn()
    except error: return
    raise AssertionError(error)

r,w=os.pipe()
os.set_blocking(w,False)
rejects(ValueError,lambda:transfer(b'wrong',w,files,time.monotonic()+2))
rejects(TimeoutError,lambda:transfer(ready,w,files,time.monotonic()-1))
os.close(r)
rejects(BrokenPipeError,lambda:transfer(ready,w,files,time.monotonic()+2))
os.close(w)
print('PASS handshake, timeout, disconnect')
r,w=os.pipe()
os.set_blocking(w,False)
with ThreadPoolExecutor(max_workers=1) as pool:
    job=pool.submit(send,w)
    try:
        for args,(_,expected) in zip([['dd','bs=4096','iflag=fullblock','count='+str(sizes[0]//4096)],
                                      ['head','-c',str(sizes[1])]],files):
            with sp.Popen(cmd+args,stdin=r,stdout=sp.PIPE) as proc:
                if hashlib.file_digest(proc.stdout,'sha256').hexdigest()!=expected or proc.wait(timeout=5):
                    raise RuntimeError(args)
    finally:
        os.close(r)
    if job.result()!=sum(sizes): raise ValueError('length')
print('PASS ARM64 Live bytes',sum(sizes))
