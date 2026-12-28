#!/usr/bin/env python3
"""Oriole USB observer. No adb, fastboot, root escalation or shell execution."""
import queue,threading
from contextlib import contextmanager
import argparse,datetime,fcntl,hashlib,json,os,re,select,signal,stat,subprocess,sys,termios,time,tty,uuid
from pathlib import Path

SIZE=446554112
SHA='ff80ea8bada002d5fb9f1babba432c1e67437f2a1e694533100ad8ae099ddd3c'
ID=rb'[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}'
READY=re.compile(rb'ORIOLE READY live1 (\d+) ([a-f0-9]{64}) ('+ID+rb')')
BEAT=re.compile(rb'ORIOLE (?:BOOT|HEARTBEAT|HANDOFF systemd|VERIFY) ('+ID+rb')\b')
def syncdir(path):
    fd=os.open(path,os.O_DIRECTORY|os.O_RDONLY)
    try: os.fsync(fd)
    finally: os.close(fd)

class Log:
    def __init__(self,base):
        self.base=base
        self.base.mkdir(parents=True,exist_ok=True,mode=0o700)
        self.fd=None
        self.max_sync_ns=self.sync_ns=self.sync_count=0
        self.dirty=self.batching=False
        self.boot=None
        self.rotate()
    def rotate(self):
        if self.fd is not None:
            self.flush()
            os.close(self.fd)
        stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
        self.run=self.base/(stamp+'-'+uuid.uuid4().hex[:8])
        self.run.mkdir(mode=0o700)
        self.fd=os.open(self.run/'events.jsonl',os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_APPEND,0o600)
        # Parent waits for this lock, including when the shell exits before us.
        fcntl.flock(self.fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        syncdir(self.run);syncdir(self.base);syncdir(self.base.parent)
        print(self.run,flush=True)
        self.write('event','session-start')
    def identify(self,boot):
        if self.boot and boot!=self.boot:
            self.write('event','boot-id-changed')
            self.rotate()
        if boot!=self.boot:self.write('event','boot-id '+boot)
        self.boot=boot
    def write(self,source,msg,rx=None):
        item={'utc':datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='microseconds'),
              'monotonic_ns':time.monotonic_ns(),'source':source,
              'text':msg.decode('utf-8','backslashreplace') if isinstance(msg,bytes) else msg}
        if rx is not None:item['acm_rx_ns']=rx
        if source=='phone' and isinstance(msg,bytes) and item['text'].encode()!=msg:
            import base64
            item['raw']=base64.b64encode(msg).decode()
        data=(json.dumps(item,ensure_ascii=True,separators=(',',':'))+'\n').encode()
        while data:
            n=os.write(self.fd,data)
            if not n:raise OSError('short log write')
            data=data[n:]
        self.dirty=True
        if not self.batching:self.flush()
    def flush(self):
        if not self.dirty:return
        begin=time.monotonic_ns()
        os.fdatasync(self.fd)
        duration=time.monotonic_ns()-begin
        self.max_sync_ns=max(self.max_sync_ns,duration)
        self.sync_ns+=duration
        self.sync_count+=1
        self.dirty=False
    @contextmanager
    def batch(self):
        # Append every record immediately. Commit one bounded group before
        # returning to select, including on EOF, shutdown and parser errors.
        self.batching=True
        try:yield
        finally:
            self.batching=False
            self.flush()
    def close(self):
        self.write('event','session-stop')
        os.close(self.fd)

def devices():
    matches=[]
    for path in Path('/sys/class/tty').glob('ttyACM*'):
        try:
            interface=(path/'device').resolve(strict=True)
            if (interface/'bInterfaceNumber').read_text().strip()!='00':continue
            for p in interface.parents:
                if not (p/'idVendor').is_file():continue
                if not os.environ.get("NURA_PORT") or p.name!=os.environ["NURA_PORT"]:break
                attrs=[(p/x).read_text().strip() for x in ('idVendor','idProduct','manufacturer','product')]
                if attrs[:3]==['1d6b','0104','Oriole Linux lab'] and attrs[3]=='RAM status only':
                    matches.append(('/dev/'+path.name,attrs[3]))
                break
        except (OSError,UnicodeError):continue
    return matches

def open_port(path,virtual=False,send=False):
    if virtual and not re.fullmatch('/dev/pts/[0-9]+',path): raise ValueError('PTY required')
    fd=os.open(path,(os.O_RDWR if send else os.O_RDONLY)|os.O_NOCTTY|os.O_NONBLOCK|os.O_NOFOLLOW)
    try:
        if not os.isatty(fd):raise ValueError('not tty')
        if not virtual:
            dev=os.fstat(fd).st_rdev
            actual=f'{os.major(dev)}:{os.minor(dev)}'
            if (Path('/sys/class/tty')/Path(path).name/'dev').read_text().strip()!=actual:
                raise ValueError('device changed')
            fcntl.ioctl(fd,termios.TIOCEXCL)
        tty.setraw(fd,termios.TCSANOW)
        return fd
    except BaseException:os.close(fd);raise

def source(path):
    if not path:return None
    if not stat.S_ISREG(path.lstat().st_mode) or path.stat().st_size!=SIZE:raise ValueError('wrong image size/type')
    f=path.open('rb')
    if hashlib.file_digest(f,'sha256').hexdigest()!=SHA:raise ValueError('wrong image SHA-256')
    f.seek(0)
    return f

class ACMReader:
    """Single nonblocking reader. The logger alone parses and commits records.

    eventfd wakes the existing selector, including on EOF. Queue order is wire
    order. Never drop old packets to make room or silently accept an overrun.
    """
    def __init__(self,fd,limit=4096):
        self.fd=fd
        self.notify=os.eventfd(0,os.EFD_CLOEXEC|os.EFD_SEMAPHORE|os.EFD_NONBLOCK)
        self.pending=queue.Queue(limit)
        self.stop=threading.Event()
        self.peak=self.total=self.last=self.max_poll_ns=self.max_delay_ns=0
        self.max_ingest_ns=self.max_batch=self.batches=0
        self.end=None
        self.read_errno=0
        self.thread=threading.Thread(target=self.read,name='acm-rx',daemon=True)
        self.thread.start()

    def read(self):
        previous=time.monotonic_ns()
        try:
            while True:
                ready=select.select([self.fd],[],[],0 if self.stop.is_set() else .1)[0]
                now=time.monotonic_ns()
                self.max_poll_ns=max(self.max_poll_ns,now-previous)
                previous=now
                if not ready:
                    if self.stop.is_set():
                        self.end='monitor-stop'
                        break
                    continue
                try:
                    data=os.read(self.fd,4096)
                except BlockingIOError:
                    continue
                if not data:
                    self.end='tty EOF'
                    break
                self.last=time.monotonic_ns()
                self.pending.put_nowait((self.last,data))
                self.total+=len(data)
                self.peak=max(self.peak,self.pending.qsize())
                os.eventfd_write(self.notify,1)
        except queue.Full:
            self.end='queue-overflow'
        except OSError as exc:
            self.read_errno=exc.errno
            self.end='read-error-'+str(exc.errno)
        finally:
            self.ended=time.monotonic_ns()
            os.eventfd_write(self.notify,1)

    def receive(self,wire):
        # Consume one semaphore unit per chunk. Leave the terminal wakeup
        # queued for the caller if we just processed the last data chunk.
        begin=time.monotonic_ns()
        with wire.log.batch():
            for count in range(1,33):
                try:os.eventfd_read(self.notify)
                except BlockingIOError:break
                try:stamp,chunk=self.pending.get_nowait()
                except queue.Empty:return False
                now=time.monotonic_ns()
                self.max_delay_ns=max(self.max_delay_ns,now-stamp)
                wire.ingest(chunk,False,stamp)
                end=time.monotonic_ns()
                self.max_ingest_ns=max(self.max_ingest_ns,end-now)
                self.max_batch=max(self.max_batch,count)
                if self.pending.empty() or end-begin>=4000000:break
            self.batches+=1
        return True

    def close(self,wire):
        self.stop.set()
        self.thread.join(1)
        try:
            if self.thread.is_alive():
                raise RuntimeError('ACM reader failed to stop')
            while not self.pending.empty():
                self.receive(wire)
            wire.log.write('acm-rx',json.dumps(dict(
                end=self.end,read_errno=self.read_errno,bytes=self.total,queued_peak=self.peak,last_ns=self.last,
                end_ns=self.ended,max_poll_ns=self.max_poll_ns,max_delay_ns=self.max_delay_ns,
                max_sync_ns=wire.log.max_sync_ns,sync_count=wire.log.sync_count,
                sync_ns=wire.log.sync_ns,max_ingest_ns=self.max_ingest_ns,
                max_batch=self.max_batch,batches=self.batches),separators=(',',':')))
            if self.end!='tty EOF':
                wire.log.write('event','acm-incomplete '+str(self.end))
        finally:
            os.close(self.notify)


class Wire:
    def __init__(self,log,image):
        self.log=log
        self.image=image
        self.sent=False
        self.reset()
    def reset(self):

        self.stage='listen'
        self.buf=b''
        self.out=b''
        self.n=0
        self.last=time.monotonic()
        self.warn=False
        self.heartbeat=None
        self.stale=False
    def ingest(self,b,allow,rx=None):
        self.last=time.monotonic()
        if self.warn:self.log.write('event','traffic-resumed')
        self.warn=False
        # Attribute a reappearing interface to its new boot before persisting
        # the first complete greeting. Never hold an incomplete record in RAM only.
        data=self.buf+b
        for line in data.split(b'\n')[:-1]:
            m=BEAT.match(line) or READY.fullmatch(line.rstrip(b'\r'))
            if m:
                self.log.identify(m.groups()[-1].decode())
                break
        if rx is None:self.log.write('phone',b)
        else:self.log.write('phone',b,rx)
        lines=data.split(b'\n')
        self.buf=lines.pop()[-4096:]
        for raw in lines:
            line=raw.rstrip(b'\r')
            if re.fullmatch(rb'(?:X036(?: -?[0-9]{1,20}){32}|X352(?: -?[0-9]{1,20}){28}|C351(?: -?[0-9]{1,20}){32}|L351(?: -?[0-9]{1,20}){9}|S351(?: -?[0-9]{1,20}){27})',line):
                self.log.write('stability',line.decode('ascii'))
            if re.fullmatch(rb'N39 (?:meta [012] [a-zA-Z0-9+/=]{1,3600}|intent [0-9]{1,20}|scene(?: -?[0-9]{1,20}){11})',line):
                self.log.write('ni039',line.decode('ascii'))
            if re.fullmatch(rb'N32 (?:state|lat|tasks|proof|frame|layer|sched|worst|pending|kms|motion|boot|limits|counters|thermal|flight|leaders|budget)(?: -?[0-9]{1,20}){3,20}',line):
                self.log.write('performance',line.decode('ascii'))
            if re.fullmatch(rb'NI031 (?:PROGRESS|VERIFYING|COOLING|READY|ERROR) stage=[A-Za-z0-9]+ code=[A-Za-z0-9]+_[0-9]+ fn=[a-zA-Z0-9_]+ errno=-?\d+ soc_mC=-?\d+ batt_dC=-?\d+ limited=\d+ reason=\d+ ram_KiB=-?\d+ bytes=\d+ mono_ms=\d+ pct=-?\d+ rate_KiBs=\d+',line):
                if line!=getattr(self,'last_live',None):
                    self.log.write('desktop',line.decode('ascii'))
                    self.last_live=line
            r=READY.fullmatch(line)
            match=BEAT.match(line)
            if match:
                self.log.identify(match[1].decode())
                if b'HEARTBEAT' in line:
                    self.heartbeat=time.monotonic()
                    if self.stale:self.log.write('event','heartbeat-resumed')
                    self.stale=False
            if r:
                self.log.identify(r[3].decode())
                if r[1]!=str(SIZE).encode() or r[2]!=SHA.encode():
                    self.log.write('event','refuse-image-mismatch')
                    continue
                if allow and self.image and not self.sent and self.stage=='listen':
                    self.out=b'SEND live1 '+b' '.join(r.groups())+b'\n'
                    self.stage='request'
            elif line==b'ORIOLE GO live1' and self.stage=='wait' and allow and not self.sent:
                self.sent=True
                self.stage='send'
                self.log.write('event','sending-verified-root')
            elif line.startswith(b'ORIOLE STOP'):
                self.stage='stopped'; self.out=b''
                self.log.write('event','device-stop')
            elif line==b'ORIOLE VERIFIED '+SHA.encode():self.log.write('event','hash-confirmed-by-target')
    def pump(self,fd):
        if not self.out and self.stage=='send':
            self.out=self.image.read(min(131072,SIZE-self.n))
            if not self.out:
                if self.n!=SIZE:raise ValueError('changed image')
                self.out=b'END live1\n';self.stage='trailer'
        if self.out:
            n=os.write(fd,self.out)
            if not n:raise OSError('write failed')
            if self.stage=='send':self.n+=n
            self.out=self.out[n:]
            if not self.out and self.stage=='request':self.stage='wait'
            if not self.out and self.stage=='trailer':
                self.stage='listen'
                self.log.write('event',f'sent {self.n} bytes, awaiting verification')
    def watch(self):
        now=time.monotonic()
        if now-self.last>20 and not self.warn:
            print('USB · нет данных 20 с, проверьте экран и кабель. Причина неизвестна.',flush=True)
            self.log.write('event','silent-20s: connection or stall, cause unknown');self.warn=True
        if self.heartbeat and now-self.heartbeat>15 and not self.stale:
            print('USB · нет heartbeat 15 с. Возможна остановка Linux.',flush=True)
            self.log.write('event','heartbeat-missing: possible stall');self.stale=True

class KernelStream:
    """Receive journalctl -k -o json over a pipe. No trusted paths from sender."""
    def __init__(self,log):
        self.log=log
        self.buffer=b''
        self.ready=False
        self.deadline=time.monotonic()+10

    def feed(self,data):
        if not data: raise EOFError('journalctl EOF')
        self.buffer+=data
        while b'\n' in self.buffer:
            line,self.buffer=self.buffer.split(b'\n',1)
            record=json.loads(line)
            if (not isinstance(record,dict) or record.get('_TRANSPORT')!='kernel'
                    or not isinstance(record.get('MESSAGE'),(str,list))
                    or not str(record.get('__MONOTONIC_TIMESTAMP','')).isdigit()):
                raise ValueError('bad kernel journal record')
            self.log.write('host-kernel',line)
            if not self.ready:
                self.ready=True
                self.log.write('event','kernel-ready')
                print('KERNEL READY',flush=True)
        if len(self.buffer)>1048576:raise ValueError('oversized journal record')

    def check(self):
        if not self.ready and time.monotonic()>=self.deadline:
            raise TimeoutError('journalctl startup')

def main():
    ap=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    ap.add_argument('--logs',type=Path,required=True)
    ap.add_argument('--image',type=Path,help='opt in to a single pinned Live transfer')
    ap.add_argument('--fastboot-stdin',action='store_true',help='record operator-provided combined stdout and stderr')
    ap.add_argument('--test-pty',help='test only: path under /dev/pts, disables host event sources')
    ap.add_argument('--vm-stdin',action='store_true',help='record QEMU output only')
    ap.add_argument('--kernel-stdin',action='store_true',help='require kernel JSON from separate journalctl')
    ap.add_argument('--fastboot-fd',type=int,help='independent Fastboot log pipe, fd >= 3')
    a=ap.parse_args()
    if a.image:ap.error("NI-03 receive only")
    if os.geteuid()==0:ap.error('run the monitor as an ordinary user')
    if a.kernel_stdin and (a.fastboot_stdin or a.vm_stdin):ap.error('stdin conflict')
    if a.fastboot_fd is not None:
        if not a.kernel_stdin or a.fastboot_fd<3 or not stat.S_ISFIFO(os.fstat(a.fastboot_fd).st_mode):
            ap.error('expected Fastboot pipe and --kernel-stdin')
    if a.vm_stdin and (a.test_pty or a.image or a.fastboot_stdin):ap.error('conflicting modes')
    os.umask(0o077)
    img=source(a.image)
    log=Log(a.logs)
    wire=Wire(log,img)
    sources={};jobs=[];fd=None;lastscan=0;status=None;allow=False
    reader=None
    stopping=False
    def stop(*_):
        # Finish the current fdatasynced JSON record before writing session-stop.
        nonlocal stopping
        stopping=True
    signal.signal(signal.SIGTERM,stop)
    try:
        kernel=KernelStream(log) if a.kernel_stdin else None
        if kernel:sources[0]='journal'
        if a.fastboot_fd is not None:sources[a.fastboot_fd]='fastboot'
        if a.fastboot_stdin or a.vm_stdin:sources[0]='vm' if a.vm_stdin else 'fastboot'
        if not (a.test_pty or a.vm_stdin):
            for tag,cmd in [('host-kernel',['/usr/bin/dmesg','--follow-new','--time-format','iso']),
                            ('host-usb',['/usr/bin/udevadm','monitor','--kernel','--udev','--subsystem-match=usb'])]:
                if kernel and tag=='host-kernel':continue
                try:
                    proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL)
                    jobs.append(proc); sources[proc.stdout.fileno()]=tag
                except OSError as exc: log.write('event',tag+' unavailable '+str(exc))
        while not stopping:
            if kernel:
                try:kernel.check()
                except TimeoutError:
                    log.write('event','kernel startup timeout')
                    raise SystemExit('STOP: kernel startup timeout')
            if fd is None and not a.vm_stdin and time.monotonic()-lastscan>0.45:
                lastscan=time.monotonic()
                found=[(a.test_pty,'test')] if a.test_pty else devices()
                if len(found)!=1:
                    state='ambiguous-device' if found else 'waiting'
                    if status!=state:log.write('event',state)
                    status=state
                else:
                    path,model=found[0]
                    allow=model in ('Oriole Live v1','test')
                    try: fd=open_port(path,bool(a.test_pty),False)
                    except (OSError,termios.error,ValueError) as exc:
                        if status!=str(exc):log.write('event','open error '+str(exc))
                        status=str(exc)
                    else:
                        if not a.test_pty and devices()!=found:
                            os.close(fd);fd=None;continue
                        wire.reset()
                        reader=ACMReader(fd)
                        log.write('event','connected '+path+' '+model);status='connected'
                        if not a.test_pty:
                            access=os.access(path,os.R_OK|os.W_OK)
                            log.write("event","ACL read-write="+str(access))
                            print("ACM connected, ACL read-write",access,flush=True)
            rd=list(sources)
            if reader is not None:rd.append(reader.notify);wire.watch()
            reads,_,_=select.select(rd,[],[],0.25)
            for x in reads:
                if reader is not None and x==reader.notify:continue
                b=os.read(x,65536)
                if sources[x]=='journal':
                    try:
                        with log.batch():kernel.feed(b)
                    except (EOFError,ValueError) as exc:
                        del sources[x]
                        msg='kernel stream lost '+str(exc)
                        log.write('event',msg)
                        print('STOP:',msg,file=sys.stderr,flush=True)
                        if not kernel.ready:raise SystemExit(2)
                        # Preserve ACM and USB evidence even after journal failure.
                        kernel=None
                elif b:log.write(sources[x],b)
                else:
                    log.write('event',sources.pop(x)+' EOF')
                    if a.vm_stdin:return
            if reader is not None and reader.notify in reads:
                if not reader.receive(wire):
                    ended,reader=reader,None
                    ended.close(wire)
                    log.write('event','disconnected '+str(ended.end)+' phase='+wire.stage)
                    os.close(fd);fd=None;status=None
                    if ended.end!='tty EOF':
                        raise RuntimeError('ACM '+str(ended.end))
    except KeyboardInterrupt:pass
    finally:
        if reader is not None:reader.close(wire)
        if fd is not None:os.close(fd)
        if img:img.close()
        for job in jobs:
            if job.poll() is None:job.terminate()
            try: job.wait(timeout=2)
            except subprocess.TimeoutExpired:job.kill();job.wait()
        log.close()
if __name__=='__main__':main()
