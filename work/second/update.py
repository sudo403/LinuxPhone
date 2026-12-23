import json, hashlib, os
from pathlib import Path
t=Path(os.environ['T'])
p=Path('safe/first_probe.py')
s=p.read_text().replace("def files(kit):\n    pins=json.loads((ROOT/'lab/first/images.json')","def files(kit, second=False):\n    manifest = 'lab/second/images.json' if second else 'lab/first/images.json'\n    pins=json.loads((ROOT/manifest)").replace("    check.add_argument('--returning'", "    check.add_argument('--second',action='store_true',help='require the pinned second diagnostic kit')\n    check.add_argument('--returning'").replace('n=files(a.kit)','n=files(a.kit,a.second)')
p.write_text(s)
names=json.loads(Path('lab/first/images.json').read_text())
pins={k:[hashlib.sha256((t/k).read_bytes()).hexdigest(), (t/k).stat().st_size] for k in names}
Path('lab/second/images.json').write_text(json.dumps(pins,indent=2)+'\n')
p=Path('lab/live/monitor.py')
s=p.read_text().replace('def main():', '''class KernelStream:
    """Receive journalctl -k -o json over a pipe. No trusted paths from sender."""
    def __init__(self,log):
        self.log=log
        self.buffer=b''
        self.ready=False
        self.deadline=time.monotonic()+10

    def feed(self,data):
        if not data: raise EOFError('journalctl EOF')
        self.buffer+=data
        while b'\\n' in self.buffer:
            line,self.buffer=self.buffer.split(b'\\n',1)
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

def main():''')
s=s.replace("    a=ap.parse_args()", """    ap.add_argument('--kernel-stdin',action='store_true',help='require kernel JSON from separate journalctl')
    ap.add_argument('--fastboot-fd',type=int,help='independent Fastboot log pipe, fd >= 3')
    a=ap.parse_args()
    if os.geteuid()==0:ap.error('run the monitor as an ordinary user')
    if a.kernel_stdin and (a.fastboot_stdin or a.vm_stdin):ap.error('stdin conflict')
    if a.fastboot_fd is not None:
        if not a.kernel_stdin or a.fastboot_fd<3 or not stat.S_ISFIFO(os.fstat(a.fastboot_fd).st_mode):
            ap.error('expected Fastboot pipe and --kernel-stdin')""")
s=s.replace("        if a.fastboot_stdin or", """        kernel=KernelStream(log) if a.kernel_stdin else None
        if kernel:sources[0]='journal'
        if a.fastboot_fd is not None:sources[a.fastboot_fd]='fastboot'
        if a.fastboot_stdin or""")
s=s.replace("                try:\n                    proc=", "                if kernel and tag=='host-kernel':continue\n                try:\n                    proc=")
s=s.replace("            if fd is None and not", """            if kernel:
                try:kernel.check()
                except TimeoutError:
                    log.write('event','kernel startup timeout')
                    raise SystemExit('STOP: kernel startup timeout')
            if fd is None and not""")
s=s.replace('                if b:log.write(sources[x],b)',"""                if sources[x]=='journal':
                    try:kernel.feed(b)
                    except (EOFError,ValueError) as exc:
                        del sources[x]
                        msg='kernel stream lost '+str(exc)
                        log.write('event',msg)
                        print('STOP:',msg,file=sys.stderr,flush=True)
                        if not kernel.ready:raise SystemExit(2)
                        # Preserve ACM and USB evidence even after journal failure.
                        kernel=None
                elif b:log.write(sources[x],b)""")
p.write_text(s)
