"""Local release checks, one attended NI-05.2 boot, or offline reports."""
import argparse, errno, fcntl, hashlib, json, os, re, shutil, signal, subprocess as sp, sys, tempfile, time
from pathlib import Path
F=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(F))
from safe.first_probe import files, compare, capture, unique, require, Stop
from safe.installer import verify_file, read_command, BL, RADIO, BUILD
from safe.ram_preflight import VBMETA
from lab.interactive.report import report,one
from lab.interactive.gate34 import build34,eligible34
from lab.interactive.host03 import session
from lab.interactive.ni039 import evidence
P=F.parents[3]
V=P/'outputs/oriole-interactive-05.2/desktop'
sys.path.insert(1,str(F.parent))
selection52=None
def pins52():
    return F/'lab/interactive'/('connectivity' if V.name=='connectivity' else '')
BASE=P/'logs/first.atvDR5eW'
FB='/usr/bin/fastboot'
ADB='/usr/bin/adb'

def read(p):return json.loads(p.read_text(),object_pairs_hook=unique)
def save(p,data):
    with p.open('x') as h:h.write(data);h.flush();os.fsync(h.fileno())
def yes(prompt,token):
    require(sys.stdin.isatty() and input(prompt+'  ['+token+'] ')==token,'отменено')
def host_revision():
    def git(*args):
        return sp.check_output(['git',*args],cwd=F,text=True).strip()
    require(not git('status','--porcelain','--untracked-files=normal'),'изменено дерево хоста')
    return git('rev-parse','HEAD')


def check_host():
    rev=(V/'REVISION').read_text().strip()
    require(re.fullmatch('[0-9a-f]{40}',rev) and host_revision()==rev,'ревизия NI-05.2')
    pin=F.parents[1]/('CONNECTIVITY_SHA256' if V.name=='connectivity' else 'RELEASE_SHA256')
    require(pin.is_file() and not pin.is_symlink() and evidence.sha(V/'SHA256SUMS')==pin.read_text().strip(),
            'изменён манифест NI-05.2')
    for name in ('monitor.py','host-log.sh','host-check.sh','nura-run','70-nura-pixel6.rules','images.json','root03.digest'):
        require((V/name).read_bytes()==((pins52() if name in ('images.json','root03.digest') else F/'lab/interactive')/name).read_bytes(),'host tool '+name)
    return rev


def check():
    rev=check_host()
    for d in (V,P/'recovery'):
        sp.run(['sha256sum','--quiet','--strict','-c','SHA256SUMS'],cwd=d,check=True)
    verify_file(P/'recovery/oriole-cp3a.261005.002.a2-factory-3213dfd8.zip',
        '3213dfd84c0a555fed72bc46d1bb1f276076210815b16316be1083c097b807e8',3759378442)
    sp.run(['sha256sum','-c',V/'checks/client.sha256'],check=True)
    sp.run(['avbtool','verify_image','--image',V/'boot.img','--key',V/'test-public.pem'],check=True)
    size,digest=(pins52()/'root03.digest').read_text().split()
    verify_file(V/'nura.sqfs',digest,int(size))
    require(files(V,interactive=True)==67108864,'images')
    require(read(BASE/'stock.json')['id']==read(BASE/'baseline.json')['id'],'baseline')
    print('NI-05.2 · offline OK',rev)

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

def remaining(deadline, cap=6):
    if deadline is None:
        return 6
    left = deadline - time.monotonic()
    require(left > 0, 'истекли 30 с ожидания загрузчика')
    return min(left, cap)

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
        # adb may wait for USB disconnect. Share the original deadline with
        # enumeration and verification. Never retry or accept an ambiguous exit.
        try:
            result = sp.run([ADB,'-s',s,'reboot','bootloader'],stdin=sp.DEVNULL,
                            capture_output=True,timeout=remaining(deadline, WAIT),env=CLIENT_ENV)
        except sp.TimeoutExpired:
            trace('ADB reboot bootloader timeout')
            raise Stop('истекли 30 с на ADB reboot bootloader, режим телефона неизвестен') from None
        trace(f'ADB reboot bootloader exit={result.returncode}')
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


# Return monitoring is read-only. USB loss alone never proves a phone restart.
RETURN_WAIT = 120
ANDROID_WAIT = 180
AUTH_WAIT = 120

class PendingAuthorization(Exception):
    pass

def android_extra(s, run):
    def get(*args):
        result = run([ADB, '-s', s, 'shell', *args], capture_output=True, text=True,
                     timeout=6, stdin=sp.DEVNULL, env=CLIENT_ENV)
        if result.returncode or result.stderr.strip():
            return ''
        return result.stdout.strip()

    fields = {}
    for name in ('ro.boot.bootreason', 'sys.boot.reason', 'ro.build.fingerprint'):
        value = get('getprop', name)
        require(len(value.splitlines())<=1 and len(value)<512,'неоднозначный ответ '+name)
        fields[name] = value or None
    require(fields['ro.build.fingerprint'], 'нет fingerprint Android')
    # Keep only specific fields, never copy the entire dumpsys output into the report.
    batt = get('dumpsys', 'battery')
    for name in ('level','scale','status','health','voltage','temperature','Charge counter','USB powered'):
        values = re.findall(r'(?mi)^\s*'+name+r':\s*(-?\d+|true|false)\s*$',batt)
        if len(values)==1:
            fields['battery.'+name] = values[0]
    # Pixel user builds may deny DUMP or expose no authoritative current status.
    try:
        status = get('dumpsys', '-t', '2', 'android.os.UpdateEngineService')
    except sp.TimeoutExpired:
        status = ''
    ops = re.findall(r'(?im)^\s*(?:CURRENT_OP|current status|status)\s*[:=]\s*(UPDATE_STATUS_[A-Z_]+)\s*$',status)
    if len(ops)>1:
        fields['update_engine']='ambiguous'
    else:
        fields['update_engine']=ops[0].upper() if ops else None
    return fields


def usb_mode(port, s, identity, android_pid):
    # Never open a client on the anonymous Linux gadget. Match both strings and
    # the exact path used by monitor.py, then wait for a serial-bearing device.
    devices = candidates(identity, USB)
    require(len(devices)<=1 and all(d[:2]==(s,port) for d in devices),
            'несколько устройств или смена порта при возврате')
    node = USB/port
    def attr(name):
        return (node/name).read_text().strip()
    try:
        vendor, pid, number = attr('idVendor'), attr('idProduct'), attr('devnum')
        if (vendor,pid)==('1d6b','0104'):
            require((attr('manufacturer'),attr('product'))==('Oriole Linux lab','RAM status only'),
                    'неожиданный USB gadget')
            mode='linux'
        elif (vendor,pid)==('18d1','4f00'):
            require(not devices and (attr('manufacturer'),attr('product'))==('Google','Pixel ROM Recovery'),
                    'неожиданный промежуточный режим USB')
            # Observation only. No client and no trust in the recovery serial.
            mode='rom'
        else:
            require(vendor=='18d1', 'чужое USB-устройство при возврате')
            require(attr('serial')==s, 'другой serial при возврате')
            require(pid in (FB_PID,android_pid,'4ee7'), 'неожиданный режим Google USB '+pid)
            if devices!=[(s,port,pid)]:
                return None,None
            mode='fastboot' if pid==FB_PID else 'android'
        require(number.isdecimal(), 'неверный USB devnum')
        if attr('devnum')==number:
            return mode,number
    except OSError as exc:
        if exc.errno not in (errno.ENOENT,errno.ENOTDIR,errno.ENODEV,errno.ENXIO):
            raise
    return None,None


def watch_return(proc, r, s, port, identity, android_pid, boot_number, records, snap, desktop):
    start=time.monotonic()
    deadline=start+RETURN_WAIT
    android_deadline=None
    authorized_once=False
    noted=False
    fb_return=None
    last=None
    linux=False
    rom=False
    saw_linux=False
    def trace(text):
        from datetime import datetime, timezone
        stamp=datetime.now(timezone.utc).isoformat(timespec='microseconds')
        with (r/'return.log').open('a') as f:
            print(stamp,f'+{time.monotonic()-start:.3f}s',text,file=f,flush=True)
            os.fsync(f.fileno())
        print(text,flush=True)

    collector_lost=False
    trace('Booting OKAY получен. Ожидаю Linux или возврат телефона.')
    while True:
        if not collector_lost and proc.poll() is not None:
            collector_lost=True
            trace('INCOMPLETE · сборщик остановился. Завершите сеанс. Продолжаю сверку Android.')
            save(r/'collector-failed','monitor exited')
        now=time.monotonic()
        require(deadline is None or now<deadline, 'тайм-аут USB при возврате, результат неизвестен')
        require(android_deadline is None or now<android_deadline, 'тайм-аут ожидания sys.boot_completed=1')
        mode,number=usb_mode(port,s,identity,android_pid)
        if mode=='linux':
            require(not rom and fb_return is None and android_deadline is None, 'повторное появление Linux после возврата')
            if not linux:
                trace('Linux USB на исходном порту. Для проб ждите автовозврат. Интерактивный стол завершайте через меню Nura.')
                linux=True
                saw_linux=True
                desktop.start()
            # No session timeout for Linux. The observer logs loss of heartbeat separately.
            deadline=None
        elif linux:
            from lab.interactive.diagnosis35 import live
            try:
                diagnosis=live(r)
            except Exception:
                diagnosis=None
            trace('Linux USB отключён. '+(diagnosis or 'Причина не установлена'))
            linux=False
            deadline=now+RETURN_WAIT

        if mode=='rom':
            require(android_deadline is None and fb_return is None and saw_linux,
                    'ROM Recovery вне возврата Linux')
            desktop.cancel.set()
            if not rom:
                trace('Pixel ROM Recovery 18d1:4f00 · только наблюдение, жду исходный Android')
                rom=True
        if mode=='fastboot' and number!=boot_number:
            desktop.cancel.set()
            require(android_deadline is None, 'Fastboot после появления Android')
            if fb_return is None:
                trace('Fastboot вернулся. Не выбирайте Start до окончания сверки.')
                records['now']=snap('fastboot','return')
                require(records['now']['userspace']=='no','fastbootd при возврате')
                require(usb_mode(port,s,identity,android_pid)==('fastboot',number),'смена Fastboot до проверки причин')
                reasons(r,s,'return')
                require(compare(records,s,files(V,interactive=True))=='0','return')
                require(usb_mode(port,s,identity,android_pid)==('fastboot',number),'смена Fastboot')
                fb_return=number
                trace('Fastboot сверён. Только при штатном меню без ошибок выберите Start вручную.')
                deadline=time.monotonic()+RETURN_WAIT
            require(number==fb_return,'повторный вход в Fastboot')
        elif mode=='android':
            if android_deadline is None:
                trace('USB Android на исходном порту. Ожидаю ADB и sys.boot_completed=1.')
                android_deadline=now+ANDROID_WAIT
                auth_deadline=now+AUTH_WAIT
                desktop.cancel.set()
                deadline=None

            require(authorized_once or now < auth_deadline,'нет авторизации ADB за 120 с')
            def probe(*args):
                require(usb_mode(port,s,identity,android_pid)==('android',number),'смена устройства при проверке Android')
                left=(android_deadline if authorized_once else auth_deadline)-time.monotonic()
                require(left>0,'тайм-аут запуска Android')
                result=sp.run([ADB,'-s',s,*args],capture_output=True,text=True,timeout=min(3,left),
                              stdin=sp.DEVNULL,env=CLIENT_ENV)
                value=result.stdout.strip()
                require(usb_mode(port,s,identity,android_pid)==('android',number),'смена устройства при проверке Android')
                if 'unauthorized' in (value+result.stderr).lower():
                    raise PendingAuthorization
                if not result.returncode and not result.stderr.strip():
                    return value
                return None
            try:
                state=probe('get-state')
                require(state in (None,'offline','device'),'неожиданный режим ADB')
                if state=='device':
                    require(probe('get-serialno')==s, 'другой serial после возврата')
                    require(authorized_once or time.monotonic()<auth_deadline,'авторизация позже 120 с')
                    authorized_once=True
                    completed=probe('shell','getprop','sys.boot_completed')
                    require(completed in (None,'','0','1'),'неожиданное значение sys.boot_completed')
                    if completed=='1':
                        require(time.monotonic()<android_deadline,'тайм-аут запуска Android')
                        trace('Android полностью загружен. Сравниваю состояние до и после.')
                        return
            except PendingAuthorization:
                require(time.monotonic()<auth_deadline,'ADB не авторизован за 120 с')
                authorized_once=False
                if not noted:
                    trace('Временное unauthorized. Ожидаю восстановления ADB без изменения ключей до 120 с от USB.')
                    noted=True
            except sp.TimeoutExpired:
                pass  # transient ADB startup; bounded by android_deadline
        elif mode is None and last and last[0]=='fastboot' and fb_return:
            trace('Загрузчик отключился. Ожидаю Android.')
        if deadline is not None or android_deadline is not None:
            key=(mode,int(now-start))
            if key!=last:
                end=android_deadline if android_deadline is not None else deadline
                print(f'Ожидание возврата · осталось до {max(0,int(end-now))} с',flush=True)
                last=key
        time.sleep(.5 if mode in ('linux','android') else .2)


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
    save(r/'attempt','NI-05.2\n')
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

def trial(attempt, manual=False, mode='software'):
    print('Проверяю релиз, резервный образ и доступ к USB', flush=True)
    check()
    sp.run(['bash',V/'host-check.sh'],check=True)
    with (P/'logs/.ni-lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        return locked_trial(attempt, manual, mode)

def eligibility_report(identity,run=None):
    try:
        prefix=evidence.chain(P/'logs',identity,(V/'REVISION').read_text().strip())
        return 'Проверено '+str(len(prefix))+' · далее '+(evidence.ORDER[len(prefix)] if len(prefix)<len(evidence.ORDER) else 'конец')
    except Exception as exc:
        return 'STOP · '+str(exc)

def locked_trial(attempt, manual, mode):
    require(shutil.disk_usage(P).free>1024**3,'мало места под журналы')
    identity=read(BASE/'baseline.json')['id']
    wire=mode
    mode=evidence.PLAN.get(wire,(wire,))[0]
    direct=getattr(attempt,'direct',False) is True
    if direct:
        require(wire==mode=='gpu' and not manual and not getattr(attempt,'standalone',False),
                'только согласованный прямой сеанс')
        evidence.desktop_chain(P/'logs',identity,check_host(),wire)
    elif mode not in ('power','diagnostics'):
        from lab.interactive.stability351 import power_eligible
        require(power_eligible(P/'logs',identity,build34(),(V/'REVISION').read_text().strip()),'Сначала требуется успешная Power Probe этой сборки с проверенным возвратом Android')
    if not direct and mode!='diagnostics':
        require(wire in evidence.ORDER,'Сетевой или устаревший режим недоступен')
        try:
            evidence.chain(P/'logs',identity,(V/'REVISION').read_text().strip(),wire)
        except Exception as exc:
            raise Stop(('Сетевой режим закрыт · ' if mode=='gpu' else 'допуск · ')+str(exc)) from exc
    if not direct and mode in ('display','gpu','goff'):
        if not eligible34(P/'logs',identity,mode,(V/'REVISION').read_text().strip()):
            print(eligibility_report(identity))
            require(False,'режим '+mode+' закрыт по условиям выше')
    s,port=detect('adb',identity)
    android_pid=(USB/port/'idProduct').read_text().strip()
    print('Проверяю ADB на порту',port,flush=True)
    authorized(s)
    print('Режим',mode,flush=True)
    if mode in ('software','gpu'):
        print('После доставки будет временный общий доступ через NetworkManager на USB, SSH по ключу и проверка HTTPS.',flush=True)
    if mode!='diagnostics':
        with open('/dev/tty','w'):pass
        print('Терминал покажет одноразовый PIN. Не записывайте экран ноутбука.',flush=True)
    action = 'ручной вход в Fastboot' if manual else 'автоматический переход в Fastboot через ADB'
    yes('Копия и возврат проверены, Pixel холодный, один кабель, нет других клиентов и OTA? '
        'Включите видео. Разрешаете '+action+'?', 'ДА')
    r=Path(tempfile.mkdtemp(prefix='ni.',dir=P/'logs'))
    print('Сеанс',r,flush=True)
    proc=None
    desktop=session.Session(r,port,mode,V/'nura.sqfs')
    desktop.wire39=wire
    desktop.direct=direct
    desktop.radio52=V.name=='connectivity'
    desktop.selection52=selection52
    try:
        save(r/'ni03.json',json.dumps(dict(release='NI-05.2',transport='physical-usb',profile=V.name,build=build34(V.name),revision=(V/'REVISION').read_text().strip() if (V/'REVISION').is_file() else '',mode=mode,wire39=wire,direct=direct,port=port,pid=android_pid,acm_reader=1)))
        desktop.prepare()
        for n in ('stock.json','baseline.json'):shutil.copyfile(BASE/n,r/n)
        require(read(r/'baseline.json')['id']==identity, 'смена baseline')
        print('Сохраняю состояние Android', flush=True)
        def same(mode):require(detect(mode,identity)==(s,port),'смена порта или устройства')
        def snap(mode,name):
            same(mode)
            expected='android' if mode=='adb' else 'fastboot'
            initial=usb_mode(port,s,identity,android_pid)
            require(initial[0]==expected,'неожиданный режим при получении снимка')
            def checked(*args,**kwargs):
                require(usb_mode(port,s,identity,android_pid)==initial,'смена USB при получении снимка')
                return sp.run(*args,**kwargs)
            d=capture(mode,s,checked)
            if mode=='adb':
                extra=android_extra(s,checked)
                save(r/(name+'-details.json'),json.dumps(extra,sort_keys=True))
                d['fingerprint']=extra['ro.build.fingerprint']
                if name=='android':
                    # The preflight requires an independent owner attestation at ДА.
                    require(extra['update_engine'] in (None,'UPDATE_STATUS_IDLE'),'активное обновление Android')
                    # Preflight field includes the owner's explicit attestation.
                    # Preserve the machine outcome separately, including UNKNOWN.
                    save(r/'ota-source.txt',('UpdateEngine' if extra['update_engine'] else
                         'Owner attestation, UpdateEngine UNKNOWN')+'\n')
                    d['ota']='idle'
                else:
                    d['ota']='idle' if extra['update_engine']=='UPDATE_STATUS_IDLE' else extra['update_engine']
            require(usb_mode(port,s,identity,android_pid)==initial,'смена USB после снимка')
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
        proc=sp.Popen(['bash',Path(__file__).resolve().with_name('host-log.sh'),r],process_group=0,env=dict(os.environ,NURA_PORT=port))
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
        timing='Автовозврат после пробы, возможен отказ.' if mode in ('power','probe','display') else 'Нет таймера возврата.'
        yes(f'NI-05.2 · {mode}, одна временная загрузка. {timing} Разрешаете?','RAM NI-05.2')
        sp.run(['bash',V/'host-check.sh'],check=True)
        print('Повторно проверяю Fastboot перед передачей',flush=True)
        records=preflight()
        save(r/'now.json',json.dumps(records['now']))
        boot_number=(USB/port/'devnum').read_text().strip()
        try:
            transmit(r,s,gate,attempt)
        except (Stop,OSError,sp.SubprocessError):
            if not attempt.started:
                raise
            print('Передача прервана. Не повторять. Действуйте по RECOVERY.md.')
            input('Оставьте монитор до завершения возврата. Затем Enter для сохранения отчёта. ')
            raise
        returning=True
        watch_return(proc,r,s,port,identity,android_pid,boot_number,records,snap,desktop)
        after=snap('adb','after')
        info=read(r/'after-details.json')
        save(r/'reasons-complete.log',''.join(k+'='+(info[k] or 'N/A')+'\n'
            for k in ('ro.boot.bootreason','sys.boot.reason'))+'sys.boot_completed='+after['boot_completed']+'\n')
        result=compare_return(android,after)
        save(r/'result.txt',result)
        print(result)
    except (Exception, KeyboardInterrupt) as error:
        if locals().get('returning') and not (r/'result.txt').exists():print('Не подтверждён возврат Android')
        save(r/'stop.txt',attempt.stop(error))
        raise
    finally:
        # Finish flushing even when the operator presses Ctrl+C twice.
        old=signal.signal(signal.SIGINT,signal.SIG_IGN)
        try:
            try:desktop.close()
            finally:
                finish(proc,r)
                try:
                    from lab.interactive.ni039.outcomes import outcomes
                    save(r/'observations.json',json.dumps(outcomes(r),indent=2)+'\n')
                    kmsg=r/'phone-kmsg.txt'
                    if kmsg.is_file() and not kmsg.is_symlink():
                        tool=F.parent/'ni050/mesa/summary.py'
                        output=sp.check_output([sys.executable,'-IB',tool,kmsg],timeout=15,text=True)
                        save(r/'app-renderers.json',output)
                except Exception as exc:
                    print('Не сформированы независимые наблюдения',type(exc).__name__)
        finally:
            signal.signal(signal.SIGINT,old)
    if getattr(attempt,'standalone',False) and wire in evidence.PLAN:
        evidence.verify(r,wire,identity,(V/'REVISION').read_text().strip())
        print('PASS ·',wire,r)
    return r


def finish(proc,r):
    if proc is not None and proc.poll() is None:
        try:
            os.killpg(proc.pid,signal.SIGTERM)
        except (ProcessLookupError,PermissionError):
            pass
        try:
            proc.wait(timeout=8)
        except sp.TimeoutExpired:
            print('STOP · проверьте остановку monitor')
    try:
        report(r)
        if (r/'session-status.json').is_file():print(read(r/'session-status.json')['phase'])
    except Exception as exc:
        warning='Ошибка формирования отчёта · '+type(exc).__name__
        print(warning,'· сверка Android сохранена' if (r/'result.txt').is_file() else '· сверку Android проверить отдельно')
        try:save(r/'report-error.txt',warning)
        except OSError:pass

def compare_return(android,after):
    changed=sorted(k for k in android.keys()|after.keys() if k not in ('battery','ota')
                   and android.get(k)!=after.get(k))
    require(not changed,'Android changed '+str(changed))
    require(after['ota'] in (None,'idle'),'активное обновление при возврате')
    result='Идентификатор и параметры Android совпали. Заряд учитывается отдельно. '
    result+='OTA недоступно, проверьте обновления вручную.' if after['ota'] is None else 'Update Engine IDLE.'
    return result


def latest(*,optional=False):
    paths=[x for x in (P/'logs').glob('ni.*') if x.is_dir() and not x.is_symlink() and
           (x/'ni03.json').is_file() and not (x/'ni03.json').is_symlink()]
    def current(x):
        try:return read(x/'ni03.json').get('release')=='NI-05.2'
        except (OSError,ValueError,AttributeError):return False
    paths=list(filter(current,paths))
    if optional and not paths:return None
    require(paths,'нет локального сеанса NI-05.2')
    return max(paths,key=lambda x:(x/'ni03.json').stat().st_mtime_ns)


def verify_return():
    # Explicit, read-only recovery after monitor interruption. No new reboot,
    # no attempt to fill gaps in the original host log, no overwrite.
    with (P/'logs/.ni-lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        r=latest()
        require((r/'attempt').read_text().strip()=='NI-05.2','не было передачи')
        identity=read(BASE/'baseline.json')['id']
        before=read(r/'android.json')
        config=read(r/'ni03.json')
        s,port=detect('adb',identity)
        require(identity==before['id'] and config['port']==port,'другой порт или телефон')
        expected=usb_mode(port,s,identity,config['pid'])
        require(expected[0]=='android','Android не обнаружен')

        def checked(*args,**kwargs):
            require(usb_mode(port,s,identity,config['pid'])==expected,'смена Android')
            proc=sp.run(*args,**kwargs)
            require(usb_mode(port,s,identity,config['pid'])==expected,'смена Android')
            return proc

        authorized(s)
        after=capture('adb',s,checked)
        extra=android_extra(s,checked)
        after['fingerprint']=extra['ro.build.fingerprint']
        after['ota']='idle' if extra['update_engine']=='UPDATE_STATUS_IDLE' else extra['update_engine']
        evidence=Path(tempfile.mkdtemp(prefix='verify.',dir=r))
        save(evidence/'after.json',json.dumps(after,sort_keys=True))
        save(evidence/'after-details.json',json.dumps(extra,sort_keys=True))
        print('Сопоставляю с',r)
        result=compare_return(before,after)
        save(evidence/'result.txt',result)
        print(result,evidence)


def prepare_usb():
    # uaccess rule only. Never trigger re-enumeration on a running device.
    name='70-nura-pixel6.rules'
    data=(V/name).read_bytes()
    require(hashlib.sha256(data).hexdigest()=='9fabf2475b8deb3164743ba112b27c7b8184fd26f53dc778ac165f64e3cec29a','правило udev')
    rule=Path('/run/udev/rules.d')/name
    if not rule.exists() and not rule.is_symlink():
        require(not os.path.lexists('/etc/udev/rules.d/'+name),'конфликт правила в /etc')
        sp.run(['/usr/bin/udevadm','verify',V/name],check=True)
        sp.run(['/usr/bin/sudo','/usr/bin/install','-D','-o','root','-g','root','-m','0644','/dev/stdin',rule],
               input=data,check=True)
        sp.run(['/usr/bin/sudo','/usr/bin/udevadm','control','--reload-rules'],check=True)
    sp.run(['bash',V/'host-check.sh'],check=True)


def main():
    os.umask(0o077)
    require(os.geteuid()!=0,'не запускайте от root')
    global V
    if sys.argv[1:]==['chime']:
        from ni050.audio import chime
        sys.exit(chime.main())
    if sys.argv[1:]==['listen']:
        from ni050.audio import listen
        sys.exit(listen.main())
    if sys.argv[1:2] in (['check-connectivity'],['connectivity']):
        V=V.with_name('connectivity')
        sys.argv[1]='check' if sys.argv[1]=='check-connectivity' else 'desktop'
    if sys.argv[1:2] in (['test-all'],['desktop']):
        from lab.interactive.ni039 import suite
        return suite.main(sys.modules[__name__],sys.argv[2:],desktop=sys.argv[1]=='desktop')
    ap=argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument('--manual-fastboot',action='store_true',
                    help='только для boot — войти вручную без команды перезагрузки ADB')
    modes=ap.add_mutually_exclusive_group()
    for flag,mode in [('gpu-devfreq-probe','devfreq'),('native-desktop-online','gpu'),
                      ('diagnostics','diagnostics'),('power-probe','power'),('gpu-display-probe','display')]:
        modes.add_argument('--'+flag,dest='mode',action='store_const',const=mode)
    ap.add_argument('--speed', action='store_true', help='только status — короткий ограниченный iperf3')
    ap.add_argument('op',choices=['diagnose','eligibility','check','prepare','boot','report','logs','status','ssh','push','pull','verify-return'])
    ap.add_argument('run',nargs='?',type=Path)
    a=ap.parse_args()
    require(not (a.manual_fastboot or a.mode) or a.op=='boot','параметры запуска только для boot')
    require(not a.speed or a.op=='status','--speed только для status')
    if a.op in ('push','pull'):
        require(a.run,'укажите файл')
        session.transfer(a.op,a.run)
        return
    require(a.op in ('report','eligibility','diagnose') or not a.run,'каталог только для report / eligibility / diagnose')
    if a.op=='diagnose':
        from lab.interactive.diagnosis35 import summarize
        logs=P/'logs'
        run=a.run or max((x for x in logs.glob('ni.*') if not x.is_symlink() and (x/'attempt').is_file()),
                         key=lambda x:(x/'attempt').stat().st_mtime_ns,default=None)
        require(run and not run.is_symlink() and run.resolve().parent==logs.resolve() and run.name.startswith('ni.') and run.is_dir(),'укажите каталог logs/ni.*')
        marker=(run/'attempt').read_text().strip()
        if marker!='NI-05.2':
            print('Исторический сеанс',marker,'· без переноса допуска на NI-05.2')
        print(summarize(run))
        if marker=="NI-05.2":
            from lab.interactive.host03 import hardware52
            hardware52.review(run)
        print(eligibility_report(read(BASE/'baseline.json')['id'],run).splitlines()[-1])
        return
    if a.op=='eligibility':
        if a.run:
            require(not a.run.is_symlink() and a.run.resolve().parent==(P/'logs').resolve()
                    and a.run.name.startswith('ni.') and a.run.is_dir(),'укажите каталог logs/ni.*')
        print(eligibility_report(read(BASE/'baseline.json')['id'],a.run))
        return
    if a.op=='report':
        run=a.run or latest(optional=True)
        if run is None:
            summary=V.parent/'reports/NI-05.2.html'
            require(summary.is_file(),'нет локального отчёта NI-05.2')
            print('Физического сеанса NI-05.2 ещё нет. Сводный отчёт', summary)
            return
        if a.run or (run/'report-error.txt').exists():
            require(not run.is_symlink() and run.resolve().parent==(P/'logs').resolve(),'требуется каталог сеанса в logs')
            streams=list(run.glob('*/events.jsonl'))
            require(len(streams)==1,'нужен один поток событий')
            out=Path(tempfile.mkdtemp(prefix='reprocessed-',dir=P/'logs'))
            one(streams[0],out)
        elif (run/'session-report.html').exists():
            print(run/'session-report.html')
        else:
            report(run)
    elif a.op=='verify-return':
        verify_return()
    elif a.op=='ssh':
        sp.run(['/usr/bin/ssh',*session.options(),session.target()],check=True)
    elif a.op=='logs':
        run=latest()
        print(run)
        for path in run.glob('*/events.jsonl'):print(path)
    elif a.op=='status':
        run=latest(optional=not a.speed)
        if run is None:
            print('NI-05.2 · физических сеансов Desktop пока нет. Проверка комплекта — ./nura-run check')
            return
        print(run,read(run/'ni03.json')['mode'])
        for item in ('desktop.log','return.log','result.txt','stop.txt'):
            if (run/item).is_file():
                for line in (run/item).read_text().splitlines()[-4:]:print(line)
        if a.speed:session.speed()
    elif a.op=='boot':
        require(a.mode is not None,'укажите режим явно; первая проба NI-05.2 — --power-probe')
        attempt=Attempt()
        attempt.standalone=True
        try:
            if a.mode in evidence.PLAN:
                with (P/'logs/.suite39.lock').open('a') as guard:
                    fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    trial(attempt,a.manual_fastboot,a.mode)
            else:
                trial(attempt,a.manual_fastboot,a.mode)
        except (Exception,KeyboardInterrupt) as exc:
            sys.exit(attempt.stop(exc))
    else:
        check()
        if a.op=='prepare':prepare_usb()


if __name__=='__main__':
    def stop_gracefully(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,stop_gracefully)
    signal.signal(signal.SIGHUP,stop_gracefully)
    try:main()
    except (Exception,KeyboardInterrupt) as e:sys.exit('STOP · '+('Ctrl+C' if isinstance(e,KeyboardInterrupt) else str(e)))
