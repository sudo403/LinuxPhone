"""Second ACM only. Receiver owns the committed offset. No shell protocol."""
import hashlib,os,re,select,time,termios,tty,fcntl
from pathlib import Path
BLOCK=2**20

def connect(port):
    for p in Path('/sys/class/tty').glob('ttyACM*'):
        chain=(p/'device').resolve(strict=True)
        if (chain/'bInterfaceNumber').read_text().strip()!='02':continue
        u=chain.parent
        if u.name!=port or [(u/k).read_text().strip() for k in ('idVendor','idProduct','manufacturer','product')]!=['1d6b','0104','Oriole Linux lab','RAM status only']:continue
        fd=os.open('/dev/'+p.name,os.O_RDWR|os.O_NONBLOCK|os.O_NOCTTY|os.O_NOFOLLOW)
        try:
            r=os.fstat(fd).st_rdev
            if (p/'dev').read_text().strip()!=f'{os.major(r)}:{os.minor(r)}' or (p/'device').resolve()!=chain:raise RuntimeError('ACM changed')
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            tty.setraw(fd,termios.TCSANOW)
            return fd
        except BaseException:
            os.close(fd)
            raise
    raise OSError('waiting for ACM 02')

def send(port,path,mode,public_key,cancel,pin):
    if mode not in ('software','offline','gpu') or not re.fullmatch('[0-9]{6}',pin):raise ValueError('mode/pin')
    if public_key and not re.fullmatch(r'ssh-ed25519 [a-zA-Z0-9+/]{68}',public_key):raise ValueError('public key')
    with path.open('rb') as f:
        digest=hashlib.file_digest(f,'sha256').hexdigest()
        size=os.fstat(f.fileno()).st_size
        start=time.monotonic(); notice=start+5
        session=None
        def wait(write=False):
            while time.monotonic()<min(limit,start+900) and not cancel.is_set():
                if select.select([] if write else [fd],[fd] if write else [],[],.2)[int(write)]:return
            raise TimeoutError('USB')
        def line():
            s=bytearray()
            while len(s)<256:
                wait()
                c=os.read(fd,1)
                if not c:raise OSError('EOF')
                if c==b'\n':return s.decode('ascii')
                s.extend(c)
            raise ValueError('invalid reply')
        def push(data):
            view=memoryview(data)
            while view:
                wait(True)
                n=os.write(fd,view)
                if not n:raise OSError('stalled')
                view=view[n:]
        while not cancel.is_set() and time.monotonic()<start+900:
            fd=None
            try:
                fd=connect(port)
                limit=time.monotonic()+30
                push(b'HELLO\n')
                parts=line().split()
                if len(parts)!=5 or parts[:3]!=['NURA3',digest,str(size)] or not re.fullmatch('[a-f0-9-]{36}',parts[3]):raise RuntimeError('unexpected receiver')
                if session and session!=parts[3]:raise RuntimeError('different session')
                session=parts[3]
                pos=int(parts[4])
                if not 0<=pos<=size or (pos!=size and pos%BLOCK):raise RuntimeError('bad offset')
                push(f'{mode} {pin} {public_key[12:] or "-"}\n'.encode())
                f.seek(pos)
                while True:
                    limit=time.monotonic()+60
                    ack=line()
                    if ack=='OK' and pos==size:
                        print(f'\nSquashFS verified {size} bytes {time.monotonic()-start:.1f}s',flush=True)
                        return
                    if ack!=f'NEXT {pos}' or pos>=size:raise RuntimeError('receiver refused image')
                    chunk=f.read(min(BLOCK,size-pos))
                    if not chunk:raise RuntimeError('short file')
                    push(chunk)
                    pos+=len(chunk)
                    if pos%(8*BLOCK)==0 or pos==size:print(f'\rSquashFS {pos*100//size}% · {time.monotonic()-start:.1f}s',end='',flush=True)
            except OSError as e:
                if time.monotonic()>=notice:
                    print(f"Ожидание ACM 02 {time.monotonic()-start:.0f} с · {type(e).__name__}",flush=True)
                    notice=time.monotonic()+10
                cancel.wait(.5)
            finally:
                if fd is not None:os.close(fd)
        raise RuntimeError('transfer stopped')
