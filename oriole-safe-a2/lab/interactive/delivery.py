"""Second ACM only. Receiver owns the committed offset. No shell protocol."""
import json,hashlib,os,re,select,time,termios,tty,fcntl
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

class Mounted(Exception):
    """The pinned transfer already ended and ACM00 observed handoff."""

class Journal:
    """Tail only the current trial's independent ACM00 events, including split writes."""
    def __init__(self,run,record):
        self.run,self.record=run,record
        self.offset=0
        self.state=''
        self.mounted=False
        self.changed=self.scan=0
        self.stamp=-1
        self.path=None
        try:self.mode=json.loads((run/'ni03.json').read_text()).get('mode')
        except (OSError,ValueError):self.mode=None
        if self.mode=='power':
            from lab.interactive.power352 import Progress
            self.power=Progress(record)

    def poll(self):
        now=time.monotonic()
        if now-self.scan<.1:return self.state
        self.scan=now
        paths=list(self.run.glob('*/events.jsonl'))
        if len(paths)>1 or (paths and self.path and paths[0]!=self.path):
            raise RuntimeError('diagnostic session changed')
        if not paths:return self.state
        self.path=paths[0]
        with self.path.open('rb') as f:
            f.seek(self.offset)
            for row in f:
                if not row.endswith(b'\n'):break
                self.offset+=len(row)
                event=json.loads(row)
                if self.mode=='power':self.power.feed(event)
                if event['source']=='performance' and self.mode!='power':
                    from lab.interactive.report import perf32,RENDER32,gpu_reason
                    r=perf32(event)
                    if r and r['kind']=='boot':
                        labels=('ожидание','Systemd · базовые службы','Hardware · DRM и ввод подготовлены',
                                'Thermal · стабилизация','GPU · проверка','Phoc · запуск','Phosh · запуск',
                                'Phosh · оболочка активна','Desktop · READY')
                        phase=r['phase']
                        if phase!=getattr(self,'phase342',None) and 0<phase<len(labels):
                            self.record(labels[phase]);self.phase342=phase
                        if phase==3 and r['sensor_us']!=getattr(self,'thermal342',None):
                            self.thermal342=r['sensor_us']
                            def temp(t):return f'{t/1000:g}°C' if -40000<=t<=200000 else 'N/A'
                            self.record(f"CPU Big {temp(r['big'])} · GPU {temp(r['gpu'])} · {r['stable']}/3 · mask={r['mask']}")
                        if r['stop']:self.record(f"STOP · стабилизация · mask={r['stop']}")
                        if r['fault']:self.record('STOP · GPU/MMU fault')
                    if r and r['kind']=='state' and r['status']!=getattr(self,'gpu_status',-1):
                        self.gpu_status=r['status']
                        self.record('GPU · GLES и DMA-BUF завершены · exit=0' if self.gpu_status==0 else 'GPU · '+gpu_reason(self.gpu_status))
                    if r and r['kind']=='frame' and (now>=getattr(self,'due',0) or r['renderer']!=self.renderer):
                        self.due=now+10
                        self.renderer=r['renderer']
                        self.record('Phoc · '+RENDER32.get(self.renderer,'?')+' · '+(str(r['fps10']/10)+' FPS' if r['samples'] else 'нет серии кадров'))
                if event['source']!='desktop':continue
                line=event['text']
                parts=line.split()
                fields=dict(x.split('=',1) for x in parts[2:])
                stamp=int(fields['mono_ms'])
                if stamp<self.stamp and parts[1]!='ERROR':continue
                self.stamp=stamp
                self.state=parts[1]
                self.changed=now
                self.record(line)
                self.stage=fields['stage']
                self.failure=fields['code']
                if self.state=='ERROR':raise RuntimeError('target stopped')
                if fields['stage'] in ('Systemd','Compositor','Phosh','Desktop'):self.mounted=True
        return self.state

def send(port,path,mode,public_key,cancel,pin,journal=None):
    if mode not in ('thermA','thermB','thermC','thermD','thermG','devfreq','daily','netprobe','power','software','offline','gpu','goff','probe','display','safe') or not re.fullmatch('[0-9]{6}',pin):raise ValueError('mode/pin')
    if public_key and mode not in ("software","gpu","netprobe"):raise ValueError("offline key")
    if public_key and not re.fullmatch(r'ssh-ed25519 [a-zA-Z0-9+/]{68}',public_key):raise ValueError('public key')
    with path.open('rb') as f:
        digest=hashlib.file_digest(f,'sha256').hexdigest()
        size=os.fstat(f.fileno()).st_size
        start=time.monotonic(); notice=start+5
        session=None
        activity=start
        def check():
            nonlocal limit
            if journal:
                status=journal.poll()
                if journal.mounted and session:raise Mounted
                if status in ('COOLING','VERIFYING','PROGRESS'):
                    limit=max(limit,journal.changed+65)
        def wait(write=False):
            while time.monotonic()<min(limit,start+900) and not cancel.is_set():
                check()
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
            limit=time.monotonic()+30
            try:check()
            except Mounted:return
            if journal and journal.state in ('VERIFYING','COOLING'):
                if time.monotonic()-journal.changed>65:raise RuntimeError('no verification progress')
                cancel.wait(.2)
                continue
            fd=None
            try:
                fd=connect(port)
                limit=time.monotonic()+30
                push(b'HELLO\n')
                parts=line().split()
                if len(parts)!=5 or parts[:3]!=['NURA3',digest,str(size)] or not re.fullmatch('[a-f0-9-]{36}',parts[3]):raise RuntimeError('unexpected receiver')
                if session and session!=parts[3]:raise RuntimeError('different session')
                session=parts[3]
                activity=time.monotonic()
                pos=int(parts[4])
                if not 0<=pos<=size or (pos!=size and pos%BLOCK):raise RuntimeError('bad offset')
                push(f'{mode} {pin} {public_key[12:] or "-"}\n'.encode())
                f.seek(pos)
                while True:
                    limit=time.monotonic()+65
                    ack=line()
                    if ack=='ERROR':
                        # A final rejection is never a transient cable failure.
                        if journal:
                            for _ in range(15):
                                if cancel.wait(.1):break
                                journal.poll()
                        raise RuntimeError('target stopped')
                    if ack=='OK' and pos==size:
                        print(f'\nSquashFS verified {size} bytes {time.monotonic()-start:.1f}s',flush=True)
                        return
                    if ack!=f'NEXT {pos}' or pos>=size:raise RuntimeError('receiver refused image')
                    chunk=f.read(min(BLOCK,size-pos))
                    if not chunk:raise RuntimeError('short file')
                    push(chunk)
                    pos+=len(chunk)
                    activity=time.monotonic()
                    if pos%(8*BLOCK)==0 or pos==size:print(f'\rSquashFS {pos*100//size}% · {time.monotonic()-start:.1f}s',end='',flush=True)
            except Mounted:
                return
            except TimeoutError as exc:
                if cancel.is_set():break
                try:check()
                except Mounted:return
                raise RuntimeError('ACM deadline') from exc
            except OSError as e:
                if time.monotonic()-max(activity,journal.changed if journal else 0)>65:
                    raise RuntimeError('ACM disconnected') from e
                if time.monotonic()>=notice:
                    print(f"Ожидание ACM 02 {time.monotonic()-start:.0f} с · {type(e).__name__}",flush=True)
                    notice=time.monotonic()+10
                cancel.wait(.5)
            finally:
                if fd is not None:os.close(fd)
        raise RuntimeError('transfer stopped')
