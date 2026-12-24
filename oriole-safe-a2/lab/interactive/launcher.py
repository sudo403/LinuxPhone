"""Local release checks, one attended NI-01 boot, or offline reports."""
import argparse, fcntl, hashlib, json, os, re, shutil, signal, subprocess as sp, sys, tempfile, time
from pathlib import Path
F=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(F))
from safe.first_probe import files, compare, capture, unique, require, Stop
from safe.installer import verify_file, BL, RADIO, BUILD
from safe.ram_preflight import VBMETA
from lab.interactive.report import report
P=F.parents[3]
V=P/'outputs/oriole-interactive'
BASE=P/'logs/first.atvDR5eW'
FB='/usr/bin/fastboot'
ADB='/usr/bin/adb'

def read(p):return json.loads(p.read_text(),object_pairs_hook=unique)
def save(p,data):
    with p.open('x') as h:h.write(data);h.flush();os.fsync(h.fileno())
def yes(prompt,token):
    require(sys.stdin.isatty() and input(prompt+'  ['+token+'] ')==token,'отменено')
def check():
    rev=(V/'REVISION').read_text().strip()
    require(sp.check_output(['git','rev-parse','HEAD'],cwd=F,text=True).strip()==rev and not
            sp.check_output(['git','status','--porcelain','--untracked-files=normal'],cwd=F),'revision or dirty tree')
    for name in ('monitor.py','host-log.sh','host-check.sh','nura-run','70-nura-pixel6.rules'):
        require((V/name).read_bytes()==(F/'lab/interactive'/name).read_bytes(),'host tool '+name)
    for d in (V,P/'recovery'):
        sp.run(['sha256sum','--quiet','--strict','-c','SHA256SUMS'],cwd=d,check=True)
    verify_file(P/'recovery/oriole-cp3a.261005.002.a2-factory-3213dfd8.zip',
        '3213dfd84c0a555fed72bc46d1bb1f276076210815b16316be1083c097b807e8',3759378442)
    sp.run(['sha256sum','-c',V/'checks/client.sha256'],check=True)
    sp.run(['avbtool','verify_image','--image',V/'boot.img','--key',V/'test-public.pem'],check=True)
    require(files(V,interactive=True)==67108864,'images')
    require(read(BASE/'stock.json')['id']==read(BASE/'baseline.json')['id'],'baseline')
    print('NI-01 · offline OK',rev)

def detect(mode,identity,root=Path('/sys/bus/usb/devices')):
    found=[]
    for p in root.glob('*'):
        try:
            if (p/'idVendor').read_text().strip()!='18d1':continue
            pid=(p/'idProduct').read_text().strip()
            serial=(p/'serial').read_text().strip()
        except OSError:continue
        if hashlib.sha256(serial.encode()).hexdigest()==identity:found.append((serial,p.name,pid))
    require(len(found)==1,'нет единственного ранее проверенного Pixel')
    serial,port,pid=found[0]
    require(re.fullmatch('[A-Za-z0-9]{4,64}',serial) and re.fullmatch(r'\d+-[\d.]+',port)
            and (pid=='4ee0')==(mode=='fastboot'),'USB mode')
    return serial,port

def reasons(r,s,label):
    text=''
    for k in ('enter-reason','is-ramdump-mode'):
        v=sp.check_output([FB,'-s',s,'getvar',k],stderr=sp.STDOUT,text=True,timeout=6)
        text+=v
    save(r/('reason-'+label+'.log'),text)
    require(re.search('^is-ramdump-mode: no$',text,re.M) and
            re.search('^enter-reason: (vol down pressed|reboot bootloader)$',text,re.M),'unexpected reason, STOP')

def ready(proc,r,port=None):
    require(proc.poll() is None,'monitor exited')
    paths=list(r.glob('*/events.jsonl'))
    if not paths:return False
    require(len(paths)==1,'смена сеанса')
    events=[];usb='';kernel=''
    for line in paths[0].open('rb'):
        if not line.endswith(b'\n'):break
        row=json.loads(line)
        if row['source']=='event':events.append(row['text'])
        if row['source']=='host-usb':usb+=row['text']
        if row['source']=='host-kernel':kernel+=row['text']
    require(not any(e.startswith(('kernel stream lost','ambiguous-device','host-usb EOF','host-usb unavailable','open error','connected ')) for e in events),'monitor/USB')
    if 'kernel-ready' not in events:return False
    return not port or ('/'+port+' (usb)' in usb and re.search(r'usb '+re.escape(port)+r': .*idVendor=18d1, idProduct=4ee0',kernel))

def transmit(r,s,gate):
    save(r/'attempt','NI-01\n')
    pipe=os.open(r/'fb.pipe',os.O_WRONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
    try:
        for op,name,sec in [('stage','ram-overlays.img',15),('stage','vendor_boot.img',15),('boot','boot.img',45)]:
            gate()
            cmd=[FB,'-s',s,op,str(V/name)]
            try:
                res=sp.run(cmd,stdout=sp.PIPE,stderr=sp.STDOUT,timeout=sec)
                data=res.stdout
            except sp.TimeoutExpired as e:
                data=(e.stdout or b'')+b'\nTIMEOUT\n'
                res=None
            with (r/'fb.raw').open('ab') as h:h.write(data);h.flush();os.fsync(h.fileno())
            require(os.write(pipe,data)==len(data),'monitor pipe')
            print(data.decode(errors='replace'),flush=True)
            require(res and res.returncode==0 and data.count(b'OKAY')==(2 if op=='boot' else 1)
                    and b'FAILED' not in data and (op!='boot' or re.search(rb'Booting\s+OKAY',data)),'STOP '+op)
    finally:os.close(pipe)

def trial():
    check()
    sp.run(['bash',V/'host-check.sh'],check=True)
    lock=(P/'logs/.ni-lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    require(shutil.disk_usage(P).free>1024**3,'мало места под журналы')
    yes('Проверены личная копия и возврат, холодный Pixel с ADB, один кабель без других клиентов, OTA простаивает?','ДА')
    r=Path(tempfile.mkdtemp(prefix='ni.',dir=P/'logs'))
    print('Сеанс',r,flush=True)
    for n in ('stock.json','baseline.json'):shutil.copyfile(BASE/n,r/n)
    identity=read(r/'baseline.json')['id']
    s,port=detect('adb',identity)
    print('Порт',port,flush=True)
    def same(mode):require(detect(mode,identity)==(s,port),'смена порта или устройства')
    def snap(mode,name):
        same(mode)
        d=capture(mode,s)
        if mode=='adb':d['ota']='idle'
        save(r/(name+'.json'),json.dumps(d,sort_keys=True))
        return d
    android=snap('adb','android')
    require(android['battery']>=70 and android['boot_completed']=='1' and android['slot']=='a'
        and android['product']=='oriole' and android['dtbo_idx']=='0' and not android['locked']
        and android['bootloader']==BL and android['radio']==RADIO and android['vbmeta_digest']==VBMETA
        and android['build']==BUILD,'Android A2')
    os.mkfifo(r/'fb.pipe',0o600)
    sp.run(['/usr/bin/sudo','-v'],check=True)
    proc=sp.Popen(['bash',V/'host-log.sh',r],process_group=0,env=dict(os.environ,NURA_PORT=port))
    try:
        for _ in range(100):
            if ready(proc,r):break
            time.sleep(.15)
        else:raise Stop('нет kernel-ready')
        yes('Вручную войдите в Fastboot, отпустите кнопки, проверьте меню и включите видео.','ГОТОВО')
        snap('fastboot','before')
        reasons(r,s,'before')
        require(ready(proc,r,port),'нет двух журналов Fastboot')
        def preflight():
            records={k:read(r/(k+'.json')) for k in ('stock','baseline','android','before')}
            records['now']=capture('fastboot',s)
            require(compare(records,s,files(V,interactive=True))=='0','board')
            return records
        records=preflight()
        yes('NI-01, одна временная загрузка. Нет таймера возврата. Разрешаете?','RAM NI-01')
        sp.run(['bash',V/'host-check.sh'],check=True)
        same('fastboot')
        records=preflight()
        save(r/'now.json',json.dumps(records['now']))
        def gate():
            same('fastboot')
            require(ready(proc,r,port),'monitor')
        try:
            transmit(r,s,gate)
        except (Stop,OSError,sp.SubprocessError):
            print('STOP. Передачу не повторять. Действуйте по RECOVERY.md.')
            input('Оставьте монитор до завершения возврата. Затем Enter для сохранения отчёта. ')
            raise
        answer=input('Следите за телефоном. После возврата введите A для Android или F для Fastboot. Иначе STOP. ')
        require(answer in ('A','F'),'неопределённый исход')
        if answer=='F':
            records['now']=snap('fastboot','return')
            reasons(r,s,'return')
            require(compare(records,s,files(V,interactive=True))=='0','return')
            yes('При штатном меню выберите Start. Дождитесь Android и проверьте отсутствие OTA.','ANDROID')
        else:yes('Android загрузился, OTA простаивает?','ANDROID')
        same('adb')
        reason=''
        for k in ('ro.boot.bootreason','sys.boot.reason','sys.boot_completed'):
            reason+=k+'='+sp.check_output([ADB,'-s',s,'shell','getprop',k],timeout=6,text=True).strip()+'\n'
        save(r/'reasons-complete.log',reason)
        after=snap('adb','after')
        changed=[k for k in android.keys()|after.keys() if k!='battery' and android.get(k)!=after.get(k)]
        save(r/'result.txt','Android changed except battery: '+str(changed))
        require(not changed,'Android changed '+str(changed))
        print('Поля Android совпали, кроме отдельно учитываемого заряда.')
    finally:
        if proc.poll() is None:
            try:os.killpg(proc.pid,signal.SIGTERM)
            except (ProcessLookupError,PermissionError):pass
            try:proc.wait(timeout=8)
            except sp.TimeoutExpired:print('STOP · проверьте остановку monitor')
        if list(r.glob('*/events.jsonl')):report(r)

def main():
    os.umask(0o077)
    require(os.geteuid()!=0,'не запускайте от root')
    ap=argparse.ArgumentParser()
    ap.add_argument('op',choices=['check','prepare','boot','report'])
    ap.add_argument('run',nargs='?',type=Path)
    a=ap.parse_args()
    require((a.op=='report')==bool(a.run),'укажите каталог только для report')
    if a.op=='report':report(a.run)
    elif a.op=='boot':trial()
    else:
        check()
        if a.op=='prepare':sp.run(['bash',V/'host-check.sh'],check=True)
if __name__=='__main__':
    try:main()
    except (Exception,KeyboardInterrupt) as e:sys.exit('STOP · не повторять передачу · '+str(e))
