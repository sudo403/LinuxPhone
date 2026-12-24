"""Local release checks, one attended NI-01 boot, or offline reports."""
import argparse, fcntl, hashlib, json, os, re, shutil, signal, subprocess as sp, sys, tempfile, time
from pathlib import Path
F=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(F))
from safe.first_probe import files, compare, capture, unique, require, Stop
from safe.installer import verify_file, read_command, BL, RADIO, BUILD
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

USB = Path('/sys/bus/usb/devices')
CLIENT_ENV = {'PATH': '/usr/bin', 'LC_ALL': 'C'}
FB_PID = '4ee0'
WAIT = 30

def candidates(identity, root):
    found = []
    for p in root.glob('*'):
        try:
            if (p/'idVendor').read_text().strip() != '18d1':
                continue
            pid = (p/'idProduct').read_text().strip()
            serial = (p/'serial').read_text().strip()
        except OSError:
            continue
        if hashlib.sha256(serial.encode()).hexdigest() == identity:
            found.append((serial, p.name, pid))
    return found

def detect(mode, identity, root=None):
    found = candidates(identity, root if root is not None else USB)
    require(len(found)==1,'нет единственного ранее проверенного Pixel')
    serial,port,pid=found[0]
    require(re.fullmatch('[A-Za-z0-9]{4,64}',serial) and re.fullmatch(r'\d+-[\d.]+',port)
            and (pid==FB_PID)==(mode=='fastboot'),'USB mode')
    return serial,port

def authorized(s):
    result = sp.run([ADB, '-s', s, 'get-state'], capture_output=True, text=True,
                    timeout=6, stdin=sp.DEVNULL, env=CLIENT_ENV)
    require(result.returncode == 0 and result.stdout.strip() == 'device',
            'ADB не авторизован или устройство недоступно. Нужен ранее разрешённый ADB')
    require(read_command('adb', s, 'identity', sp.run) == s, 'ADB вернул другой serial')

def remaining(deadline):
    if deadline is None:
        return 6
    left = deadline - time.monotonic()
    require(left > 0, 'истекли 30 с ожидания загрузчика')
    return min(left, 6)

def reasons(r, s, label, *, automatic=False, deadline=None):
    values = {}
    with (r/('reason-'+label+'.log')).open('x') as log:
        for k in ('enter-reason','is-ramdump-mode'):
            v = sp.check_output([FB,'-s',s,'getvar',k], stderr=sp.STDOUT, text=True,
                                timeout=remaining(deadline), stdin=sp.DEVNULL, env=CLIENT_ENV)
            log.write(v)
            log.flush()
            os.fsync(log.fileno())
            lines = [line.strip() for line in v.splitlines() if line.strip() and
                     not re.fullmatch(r'Finished\. Total time: [0-9.]+s',line.strip())]
            require(len(lines)==1 and lines[0].startswith(k+': '),'неоднозначный ответ '+k)
            values[k] = lines[0].split(': ',1)[1]
    expected = ('reboot bootloader',) if automatic else ('vol down pressed','reboot bootloader')
    require(values['is-ramdump-mode']=='no','активен ramdump или статус неизвестен')
    require(values['enter-reason'] in expected,'неожиданная причина входа в Fastboot')

def monitor_state(proc, r):
    require(proc.poll() is None,'monitor exited')
    paths=list(r.glob('*/events.jsonl'))
    if not paths:
        return False, '', []
    require(len(paths)==1,'смена сеанса')
    events=[]; usb=[]; kernel=[]
    with paths[0].open('rb') as log:
        for line in log:
            if not line.endswith(b'\n'):
                break
            row=json.loads(line)
            if row['source']=='event':events.append(row['text'])
            if row['source']=='host-usb':usb.append(row['text'])
            if row['source']=='host-kernel':kernel.append(json.loads(row['text']))
    require(not any(e.startswith(('kernel stream lost','ambiguous-device','host-usb EOF',
            'host-usb unavailable','open error','connected ')) for e in events),'monitor/USB')
    return 'kernel-ready' in events and bool(usb), ''.join(usb), kernel

def transition(proc, r, port, start):
    """Use the original event clocks, not the time when monitor flushed a batch."""
    active, usb, kernel = monitor_state(proc, r)
    require(active,'потеря журнала')
    match = r'KERNEL\[\s*([0-9.]+)\]\s+(remove|add)\s+\S+/'+re.escape(port)+r' \(usb\)'
    changes = [action for t,action in re.findall(match,usb) if float(t)>=start]
    require(changes in ([], ['remove'], ['remove','add']),
            'неожиданная последовательность подключений USB')
    pattern = r'usb '+re.escape(port)+r': .*idVendor=18d1, idProduct=4ee0\b'
    seen = any(int(k['__MONOTONIC_TIMESTAMP'])/1e6 >= start and
               re.search(pattern,str(k['MESSAGE'])) for k in kernel)
    return len(changes), seen

def wait_bootloader(proc, r, s, port, identity, manual, attempt):
    require(detect('adb',identity)==(s,port),'смена устройства перед проверкой ADB')
    authorized(s)
    require(monitor_state(proc, r)[0], 'журнал недоступен')
    require(detect('adb',identity)==(s,port),'Android сменил устройство или порт')
    start = time.monotonic()
    deadline = start + WAIT
    def trace(step):
        with (r/'transition.log').open('a') as h:
            print(f'{time.monotonic()-start:.3f} s   {step}',file=h)
    trace('manual' if manual else 'ADB reboot bootloader requested')
    if manual:
        print('Войдите в загрузчик вручную. Ожидаю смену режима USB.',flush=True)
    else:
        print('Запрашиваю переход в загрузчик через ADB. Лимит 30 с.',flush=True)
        attempt.requested=True
        result = sp.run([ADB,'-s',s,'reboot','bootloader'],stdin=sp.DEVNULL,
                        capture_output=True,timeout=remaining(deadline),env=CLIENT_ENV)
        require(result.returncode==0 and not result.stderr.strip(),
                'ошибка ADB reboot bootloader. Проверьте экран, команду не повторяйте')

    last = None
    observed = 0
    while True:
        remaining(deadline)
        changes, logged = transition(proc,r,port,start)
        if changes > observed:
            for event in ('Android USB remove', 'USB add')[observed:changes]:
                trace(event)
            observed = changes
        found = candidates(identity,USB)
        require(len(found)<=1 and all(d[:2]==(s,port) for d in found),
                'смена USB-порта или несколько устройств с одним serial')
        # sysfs attributes can briefly be absent while the device re-enumerates.
        try:
            vendor = (USB/port/'idVendor').read_text().strip()
            require(vendor=='18d1','другое устройство на выбранном порту')
            require((USB/port/'serial').read_text().strip()==s,
                    'другой serial на выбранном порту')
        except FileNotFoundError:
            found = []
        if changes==2 and logged and found and found[0][2]==FB_PID:
            break
        stage = ('отключения Android' if not changes else
                 'Fastboot на том же порту' if changes==1 else 'USB 18d1:4ee0 и записи ядра')
        elapsed = int(time.monotonic()-start)
        if (stage,elapsed)!=last:
            print(f'Ожидаю {stage} · {elapsed}/{WAIT} с',flush=True)
            last = stage,elapsed
        time.sleep(min(.1,remaining(deadline)))

    def timed_run(cmd, **kwargs):
        kwargs['timeout'] = remaining(deadline)
        return sp.run(cmd,**kwargs)
    print(f'Fastboot на {port} через {time.monotonic()-start:.1f} с. Проверяю загрузчик.',flush=True)
    require(read_command('fastboot',s,'serialno',timed_run)==s,'Fastboot вернул другой serial')
    require(read_command('fastboot',s,'is-userspace',timed_run)=='no','обнаружен fastbootd')
    reasons(r,s,'before',automatic=not manual,deadline=deadline)
    remaining(deadline)
    trace('bootloader verified')
    return start


class Attempt:
    started = False
    requested = False

    def stop(self, error):
        if isinstance(error, KeyboardInterrupt):
            reason = 'Ctrl+C'
        elif isinstance(error, EOFError):
            reason = 'закрыт ввод'
        elif isinstance(error, sp.TimeoutExpired):
            reason = 'тайм-аут команды'
        elif isinstance(error, sp.CalledProcessError):
            reason = 'сбой внешней команды'
        else:
            reason = str(error)
        if self.started:
            return 'STOP после начала передачи образов · не повторять, см. RECOVERY.md · '+reason
        detail = ' · проверьте режим телефона, повторно reboot не отправлять' if self.requested else ''
        return 'STOP до передачи образов · образы не отправлены'+detail+' · '+reason

def transmit(r,s,gate,attempt):
    save(r/'attempt','NI-01\n')
    pipe=os.open(r/'fb.pipe',os.O_WRONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
    try:
        for op,name,sec in [('stage','ram-overlays.img',15),('stage','vendor_boot.img',15),('boot','boot.img',45)]:
            gate()
            print(op, name, flush=True)
            cmd=[FB,'-s',s,op,str(V/name)]
            try:
                attempt.started=True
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

def trial(attempt, manual=False):
    print('Проверяю релиз, резервный образ и доступ к USB', flush=True)
    check()
    sp.run(['bash',V/'host-check.sh'],check=True)
    with (P/'logs/.ni-lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        locked_trial(attempt, manual)

def locked_trial(attempt, manual):
    require(shutil.disk_usage(P).free>1024**3,'мало места под журналы')
    identity=read(BASE/'baseline.json')['id']
    s,port=detect('adb',identity)
    print('Проверяю ADB на порту',port,flush=True)
    authorized(s)
    action = 'ручной вход в Fastboot' if manual else 'автоматический переход в Fastboot через ADB'
    yes('Копия и возврат проверены, Pixel холодный, один кабель, нет других клиентов и OTA? '
        'Включите видео. Разрешаете '+action+'?', 'ДА')
    r=Path(tempfile.mkdtemp(prefix='ni.',dir=P/'logs'))
    print('Сеанс',r,flush=True)
    for n in ('stock.json','baseline.json'):shutil.copyfile(BASE/n,r/n)
    require(read(r/'baseline.json')['id']==identity, 'смена baseline')
    print('Сохраняю состояние Android', flush=True)
    def same(mode):require(detect(mode,identity)==(s,port),'смена порта или устройства')
    def snap(mode,name):
        same(mode)
        d=capture(mode,s,sp.run)
        if mode=='adb':d['ota']='idle'
        save(r/(name+'.json'),json.dumps(d,sort_keys=True))
        return d
    android=snap('adb','android')
    require(70<=android['battery']<=100 and android['boot_completed']=='1' and android['slot']=='a'
        and android['id']==identity and android['verified']=='orange' and android['vbstate']=='unlocked'
        and android['virtual_ab']=='true' and android['dynamic']=='true'
        and android['product']=='oriole' and android['dtbo_idx']=='0' and not android['locked']
        and android['bootloader']==BL and android['radio']==RADIO and android['vbmeta_digest']==VBMETA
        and android['build']==BUILD,'Android A2')
    os.mkfifo(r/'fb.pipe',0o600)
    sp.run(['/usr/bin/sudo','-v'],check=True)
    print("Запускаю журналирование", flush=True)
    proc=sp.Popen(['bash',V/'host-log.sh',r],process_group=0,env=dict(os.environ,NURA_PORT=port))
    try:
        waiting=time.monotonic()
        shown=-1
        while not monitor_state(proc,r)[0]:
            elapsed=int(time.monotonic()-waiting)
            require(elapsed<15,'нет KERNEL READY или udev monitor')
            if elapsed!=shown:
                print(f'Ожидаю KERNEL READY и udev · {elapsed}/15 с',flush=True)
                shown=elapsed
            time.sleep(.1)
        start=wait_bootloader(proc,r,s,port,identity,manual,attempt)
        def gate():
            same('fastboot')
            require(transition(proc,r,port,start)==(2,True),'потеря подтверждения USB')
        gate()
        print('Сохраняю Fastboot и сравниваю с baseline',flush=True)
        snap('fastboot','before')
        def preflight():
            records={k:read(r/(k+'.json')) for k in ('stock','baseline','android','before')}
            gate()
            records['now']=capture('fastboot',s,sp.run)
            require(compare(records,s,files(V,interactive=True))=='0','board')
            gate()
            return records
        records=preflight()
        yes('NI-01, одна временная загрузка. Нет таймера возврата. Разрешаете?','RAM NI-01')
        sp.run(['bash',V/'host-check.sh'],check=True)
        print('Повторно проверяю Fastboot перед передачей',flush=True)
        records=preflight()
        save(r/'now.json',json.dumps(records['now']))
        try:
            transmit(r,s,gate,attempt)
        except (Stop,OSError,sp.SubprocessError):
            if not attempt.started:
                raise
            print('Передача прервана. Не повторять. Действуйте по RECOVERY.md.')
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
            reason+=k+'='+sp.check_output([ADB,'-s',s,'shell','getprop',k],timeout=6,
                                          text=True,env=CLIENT_ENV,stdin=sp.DEVNULL).strip()+'\n'
        save(r/'reasons-complete.log',reason)
        after=snap('adb','after')
        changed=[k for k in android.keys()|after.keys() if k!='battery' and android.get(k)!=after.get(k)]
        save(r/'result.txt','Android changed except battery: '+str(changed))
        require(not changed,'Android changed '+str(changed))
        print('Поля Android совпали, кроме отдельно учитываемого заряда.')
    except (Exception, KeyboardInterrupt) as error:
        if isinstance(error,(KeyboardInterrupt,Stop,sp.SubprocessError,EOFError)):
            save(r/'stop.txt',attempt.stop(error))
        raise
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
    ap=argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument('--manual-fastboot',action='store_true',
                    help='только для boot — войти вручную без команды перезагрузки ADB')
    ap.add_argument('op',choices=['check','prepare','boot','report'])
    ap.add_argument('run',nargs='?',type=Path)
    a=ap.parse_args()
    require(not a.manual_fastboot or a.op=='boot','--manual-fastboot только для boot')
    require((a.op=='report')==bool(a.run),'укажите каталог только для report')
    if a.op=='report':report(a.run)
    elif a.op=='boot':
        attempt=Attempt()
        try:
            trial(attempt,a.manual_fastboot)
        except (Exception,KeyboardInterrupt) as exc:
            sys.exit(attempt.stop(exc))
    else:
        check()
        if a.op=='prepare':sp.run(['bash',V/'host-check.sh'],check=True)
if __name__=='__main__':
    try:main()
    except (Exception,KeyboardInterrupt) as e:sys.exit('STOP · '+('Ctrl+C' if isinstance(e,KeyboardInterrupt) else str(e)))
