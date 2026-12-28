"""Portable, attended Rescue mode of nura-run. No dependency on Android for boot."""
from pathlib import Path
import argparse
import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import tty

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
import factory

USB=Path('/sys/bus/usb/devices')
FASTBOOT='/usr/bin/fastboot'
ADB='/usr/bin/adb'
UPDATE_QUERY=['shell','dumpsys','-t','2','android.os.UpdateEngineService']
UPDATE_FAILED="Error with service 'android.os.UpdateEngineService' while dumping: FAILED_TRANSACTION"
ANDROID={'ro.product.device':'oriole','sys.boot_completed':'1','ro.boot.slot_suffix':'_a',
         'ro.build.id':factory.BUILD.upper().removeprefix('ORIOLE-'),
         'ro.bootloader':factory.BL,'ro.boot.flash.locked':'0','ro.boot.vbmeta.device_state':'unlocked',
         'ro.boot.verifiedbootstate':'orange','ro.boot.dtbo_idx':'0','ro.virtual_ab.enabled':'true',
         'ro.boot.dynamic_partitions':'true',
         'ro.boot.vbmeta.digest':'502a7043479019440632504b565b66fb21cddda5953f2de2e6264c1984b8eeb8'}
STEPS=(('stage','ram-overlays.img'),('stage','vendor_boot.img'),('boot','boot.img'))
EXPECTED={'product':'oriole','version-bootloader':factory.BL,'version-baseband':factory.RADIO,
          'current-slot':'a','slot-count':'2','is-userspace':'no','unlocked':'yes',
          'slot-successful:a':'yes','slot-unbootable:a':'no','snapshot-update-status':'none'}


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def digest(path):
    require(path.is_file() and not path.is_symlink(),'Нет обычного файла')
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def check(root):
    # Verify exact membership, including this client, not just the boot image.
    sums={}
    for line in (root/'SHA256SUMS').read_text().splitlines():
        h,name=line.split('  ',1)
        require(re.fullmatch('[a-f0-9]{64}',h) and re.fullmatch(r'\./[A-Za-z0-9._-]+',name)
                and name[2:] not in sums,'Манифест')
        sums[name[2:]]=h
    require(set(sums)=={x.name for x in root.iterdir()}-{'SHA256SUMS'},'Изменился состав комплекта')
    for name,h in sums.items():
        require(digest(root/name)==h,'Изменён '+name)
    pins=json.loads((root/'images.json').read_text())
    require(set(pins)=={n for _,n in STEPS},'Состав образов')
    for name,(h,n) in pins.items():
        require(sums[name]==h and (root/name).stat().st_size==n and 0<n<=67108864,'Образ '+name)
    require(digest(Path(FASTBOOT))==(root/'client.sha256').read_text().strip(),'Версия fastboot')
    # AVB is independently rechecked by the release builder. Recheck on the
    # recovery laptop as well when avbtool is present.
    if Path('/usr/bin/avbtool').is_file():
        subprocess.run(['/usr/bin/avbtool','verify_image','--image',root/'boot.img',
                        '--key',root/'test-public.pem'],check=True,timeout=30,capture_output=True)
    return pins


def client(args,seconds=6):
    # Only local command names go into reports. Never log -s, paths or raw replies.
    adb=args[0]==ADB
    cmd=args[3:] if args[1]=='-s' else args[1:]
    label='ADB · '+' '.join(cmd) if adb else 'Fastboot · '+cmd[0]
    try:
        r=subprocess.run(args,stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=seconds,
                         env={'PATH':'/usr/bin','LC_ALL':'C'})
    except subprocess.TimeoutExpired:
        raise ValueError(label+' · истекло время ожидания') from None
    if adb and cmd==UPDATE_QUERY and not r.stdout.strip():
        # Stock Android may restrict DUMP. Only an unavailable service may
        # fall back to the explicit OTA confirmation, never a transport failure.
        if r.returncode==0 and r.stderr.strip()==UPDATE_FAILED:
            print('UpdateEngine · FAILED_TRANSACTION при чтении статуса OTA.',flush=True)
            return ''
        if re.fullmatch(
                r"(?:Can't find service: android\.os\.UpdateEngineService|Permission Denial: [^\n]+)",
                r.stderr.strip(),re.I):
            return ''
    require(r.returncode==0,label+' · код выхода '+str(r.returncode))
    if adb:
        # A newly started local server can print its startup notices on stderr.
        require(not r.stderr.strip() or cmd==['devices'],label+' · неожиданное сообщение в stderr')
        return r.stdout.strip()
    return (r.stdout+'\n'+r.stderr).strip()


def select():
    rows=client([FASTBOOT,'devices']).splitlines()
    require(len(rows)==1,'Нужен ровно один Pixel в штатном Fastboot')
    m=re.fullmatch(r'([a-zA-Z0-9_.-]{1,96})\s+fastboot',rows[0])
    require(m,'Режим Fastboot')
    return m[1]


def getvar(s,key):
    out=client([FASTBOOT,'-s',s,'getvar',key])
    lines=[v.strip() for v in out.splitlines() if v.strip() and
           not re.fullmatch(r'Finished\. Total time: [0-9.]+s',v.strip())]
    require(len(lines)==1 and lines[0].startswith(key+': '),'Ответ '+key)
    return lines[0][len(key)+2:]


def gate(s):
    require(select()==s and getvar(s,'serialno')==s,'Смена устройства')
    for k,v in EXPECTED.items():
        require(getvar(s,k)==v,'Нет допуска · '+k)
    limit=getvar(s,'max-download-size')
    require(re.fullmatch('(?:0[xX])?[0-9a-fA-F]+',limit) and int(limit,0)>=67108864,'Лимит RAM')


def attr(path):
    try:
        return path.read_text().strip()
    except OSError:
        return ''


def pixel_port():
    ports=[x for x in USB.iterdir() if attr(x/'idVendor')=='18d1' and
           re.fullmatch(r'\d+-[\d.]+',x.name)]
    require(len(ports)==1,'Подключите один Pixel по USB в Android или штатном Fastboot')
    return ports[0]


def same_port(port,s,fastboot):
    pid=attr(port/'idProduct')
    require(pixel_port()==port and attr(port/'serial')==s and pid and
            (pid=='4ee0')==fastboot,'Смена устройства, USB-порта или режима')


def authorized(port,s):
    deadline=time.monotonic()+120
    notified=False
    while True:
        same_port(port,s,False)
        lines=client([ADB,'devices']).splitlines()
        require(len(lines)==2 and lines[0].strip()=='List of devices attached',
                'Нужен один Pixel с USB-отладкой. Проверьте кабель и разрешение ADB')
        fields=lines[1].split()
        require(len(fields)==2 and fields[0]==s,'ADB не совпадает с USB-портом')
        if fields[1]=='device':
            require(client([ADB,'-s',s,'get-serialno'])==s,'Смена устройства ADB')
            return
        require(fields[1] in ('offline','unauthorized') and time.monotonic()<deadline,
                'Нет авторизации ADB. Разблокируйте Pixel и проверьте USB-отладку')
        if not notified:
            print('Разблокируйте Pixel и разрешите отладку по USB. Ожидаю до 120 с.',flush=True)
            notified=True
        time.sleep(2)


def android_checks(s):
    def shell(*args):
        return client([ADB,'-s',s,'shell',*args])
    for key,value in ANDROID.items():
        require(shell('getprop',key)==value,'Android A2 · '+key)
    require(set(shell('getprop','gsm.version.baseband').split(','))=={factory.RADIO},
            'Android A2 · версия модема')
    battery=shell('dumpsys','battery')
    def number(text,key):
        values=re.findall(r'(?mi)^\s*'+key+r':\s*(-?\d+)\s*$',text)
        require(len(values)==1,'Нет достоверного показания · '+key)
        return int(values[0])
    require('UPDATES STOPPED' not in battery.upper() and number(battery,'health')==2 and
            number(battery,'scale')==100 and 70<=number(battery,'level')<=100,
            'Проверьте состояние батареи и заряд Pixel от 70%')
    thermal=shell('dumpsys','thermalservice')
    require(100<=number(battery,'temperature')<=350 and number(thermal,'Thermal Status')==0
            and not re.search(r'(?i)override\s*[:=]\s*true',thermal),'Дайте Pixel остыть')
    status=client([ADB,'-s',s,*UPDATE_QUERY])
    ops=re.findall(r'(?im)^\s*(?:CURRENT_OP|current status|status)\s*[:=]\s*(\S+)\s*$',status)
    if not ops:
        require(not re.search(r'UPDATE_STATUS_|(?:CURRENT_OP|current status|status)\s*[:=]',status,re.I),
                'Неоднозначный статус OTA')
        return 'unavailable'
    require(ops==['UPDATE_STATUS_IDLE'] and
            re.findall(r'UPDATE_STATUS_[A-Z_]+',status,re.I)==ops,'Обновление Android активно или ожидает перезапуска')
    return 'idle'


def connected_pixel():
    port=pixel_port()
    s=attr(port/'serial')
    require(re.fullmatch(r'[a-zA-Z0-9_.-]{1,96}',s),'Недоступен идентификатор USB')
    return port,s


def preflight(port,s):
    print('Проверяю Android A2, батарею, температуру и OTA.',flush=True)
    require(os.access(ADB,os.X_OK),'Для входа из Android необходим /usr/bin/adb')
    authorized(port,s)
    return android_checks(s)


def enter_bootloader(result):
    port,s=connected_pixel()
    if attr(port/'idProduct')=='4ee0':
        result['entry']='fastboot'
        print('Pixel уже в Fastboot. Проверяю загрузчик.',flush=True)
    else:
        result['entry']='android'
        result['ota']=preflight(port,s)
        if result['ota']=='unavailable':
            print('Статус OTA недоступен. Использую подтверждение владельца об отсутствии OTA.',flush=True)
        require(not client([FASTBOOT,'devices']),'Обнаружено другое устройство в Fastboot')
        same_port(port,s,False)
        print('Перевожу Pixel в Fastboot через ADB. Ожидаю до 30 с.',flush=True)
        deadline=time.monotonic()+30
        result['steps'].append('adb reboot bootloader requested')
        require(not client([ADB,'-s',s,'reboot','bootloader'],30),'Неоднозначный ответ на переход в Fastboot')
        while True:
            remaining=deadline-time.monotonic()
            require(remaining>0,'Fastboot не появился за 30 с. Проверьте экран Pixel и подключение')
            vendor,serial=attr(port/'idVendor'),attr(port/'serial')
            require(vendor in ('','18d1') and serial in ('',s),'Смена устройства при переходе')
            if vendor=='18d1' and serial==s and attr(port/'idProduct')=='4ee0':
                listing=client([FASTBOOT,'devices'],min(6,remaining))
                if listing:
                    require(re.fullmatch(re.escape(s)+r'\s+fastboot',listing),'Неоднозначный Fastboot')
                    break
            time.sleep(.25)
    same_port(port,s,True)
    gate(s)
    result['steps'].append('fastboot verified')
    return s,port


def send(root,s,pins,events,port):
    for op,name in STEPS:
        gate(s)
        require(digest(root/name)==pins[name][0],'Подмена '+name)
        same_port(port,s,True)
        ack=client([FASTBOOT,'-s',s,op,str(root/name)],45 if op=='boot' else 15)
        require('FAILED' not in ack and ack.count('OKAY')==(2 if op=='boot' else 1)
                and (op!='boot' or re.search(r'Booting\s+OKAY',ack)),op)
        events.append(op+' '+name)


def receive52(line,result):
    m=re.fullmatch(rb'NURA52 RESCUE (-?\d{1,3}) (-?\d{1,4}) (-?\d{1,6}) (-?\d{1,8}) ([012]) (\d{1,4}) ([0-4])',line.rstrip())
    if not m:return
    bat,temp,peak,uv,page,changes,why=map(int,m.groups())
    menu=['health','return','no-display'][page]
    item=dict(page=menu,sequence=changes)
    if len(result['menu'])<256 and (not result['menu'] or result['menu'][-1]!=item):
        result['menu'].append(item)
    if why:
        result['exit']=['unknown','timer','owner','health','sensor-stream'][why]
    if len(result['samples'])<160:
        result['samples'].append([bat,temp,peak,uv])
    result['acm']='PASS'


def observe(s,port,result):
    deadline=time.monotonic()+190
    fd=None
    data=b''
    try:
        while time.monotonic()<deadline:
            time.sleep(.25)
            if attr(port/'idVendor')=='1d6b' and attr(port/'idProduct')=='0104' and \
               attr(port/'product')=='RAM status only':
                if fd is None:
                    nodes=[d for d in Path('/sys/class/tty').glob('ttyACM*') if port.resolve() in d.resolve().parents]
                    if len(nodes)==1:
                        try:
                            fd=os.open('/dev/'+nodes[0].name,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW|os.O_NOCTTY)
                            tty.setraw(fd)
                        except OSError:
                            result['acm']='INCOMPLETE'
                if fd is not None:
                    try:
                        data+=os.read(fd,2048)
                    except OSError:
                        continue
                    lines=data.split(b'\n')
                    data=lines.pop()[-128:]
                    for line in lines:
                        receive52(line,result)
                continue
            if attr(port/'idVendor')!='18d1' or attr(port/'serial')!=s or attr(port/'idProduct')=='4ee0':
                continue
            # Optional return proof only. Do not require a running Android at entry.
            try:
                def prop(k):
                    return client([ADB,'-s',s,'shell','getprop',k])
                if prop('sys.boot_completed')=='1' and prop('ro.product.device')=='oriole' and \
                   prop('ro.boot.slot_suffix')=='_a' and prop('ro.build.id')==ANDROID['ro.build.id']:
                    result['android']='PASS'
                    return
            except (ValueError,OSError,subprocess.SubprocessError):
                time.sleep(1)
    finally:
        if fd is not None:
            os.close(fd)


def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(allow_abbrev=False)
    p.add_argument('mode',choices=['check','rescue','factory-check'])
    options=p.add_mutually_exclusive_group()
    options.add_argument('--dry-run',action='store_true')
    options.add_argument('--check-android',action='store_true')
    p.add_argument('--archive',type=Path)
    a=p.parse_args()
    require(not a.check_android or a.mode=='rescue','--check-android только для Rescue')
    if a.mode=='factory-check':
        require(a.archive is not None,'Укажите --archive с исходным ZIP A2')
        return factory.check(a.archive)
    require(a.archive is None,'Архив только для factory-check')
    pins=check(ROOT)
    if a.check_android:
        require(os.getuid()!=0,'Запустите без root')
        print('Только чтение через ADB. Без перезагрузки и Fastboot.',flush=True)
        port,s=connected_pixel()
        require(attr(port/'idProduct')!='4ee0','Для проверки нужен Pixel в Android')
        ota=preflight(port,s)
        print('PASS · Android A2, батарея и температура.')
        print('OTA · IDLE' if ota=='idle' else 'OTA · статус недоступен. Проверьте обновления в Android перед запуском Rescue.')
        return
    print('PASS · автономный комплект Rescue. Одна RAM-загрузка без UFS. Из Android переход в Fastboot автоматический.')
    if a.mode=='check' or a.dry_run:
        print('Офлайн · без USB. Android A2 → ADB → Fastboot или прямой вход из Fastboot. Проверки слота A, snapshot и лимита RAM.')
        return
    require(os.getuid()!=0 and sys.stdin.isatty() and sys.stdout.isatty(),'Только терминал владельца без root')
    print('Только для своего Pixel 6 oriole A2, один кабель, резервная копия проверена. '
          'OTA не идёт и не ожидает перезапуска, батарея ≥70%, аппарат холодный. '
          'Fastboot не подтверждает температуру и полный статус OTA. При сомнениях остановитесь. '
          'При зависании может потребоваться ручной перезапуск. Диагностика до 30 с, затем обычный restart.')
    print('В Android проверю состояние Pixel и один раз перезагружу его через ADB в Fastboot. '
          'Если Fastboot уже открыт, сразу проверю загрузчик.')
    require(input('Для подтверждения отсутствия OTA и разрешения одной загрузки Rescue введите RESCUE  ').strip()=='RESCUE','Отменено')
    import uuid
    result=dict(version='NI-05.2',run=uuid.uuid4().hex,boot_sha256=digest(ROOT/'boot.img'),
                ufs='disabled',generations=[],menu=[],exit='not received',acm='NOT TESTED',android='INCOMPLETE',steps=[],samples=[],status='INCOMPLETE')
    dest=Path(tempfile.mkdtemp(prefix='nura-rescue-',dir=Path.home()))/'report.json'
    print('Отчёт',dest,flush=True)
    try:
        with (ROOT/'SHA256SUMS').open() as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            s,port=enter_bootloader(result)
            print('Fastboot проверен. Передаю Rescue в RAM.',flush=True)
            send(ROOT,s,pins,result['steps'],port)
            print('Ожидаю диагностику ACM и возврат Android. Не отключайте кабель.',flush=True)
            observe(s,port,result)
            require(result['android']=='PASS' and len(result['samples'])>=2,'Нет доказательства ACM или возврата')
            result['status']='PASS'
            print('PASS · ACM и возврат Android A2')
    except ValueError as exc:
        result['status']='STOP'
        result['reason']=str(exc)
        raise
    except (OSError,KeyboardInterrupt,subprocess.SubprocessError):
        result['status']='STOP'
        result['reason']='Операция прервана или USB недоступен'
        raise
    finally:
        dest.write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':
    try:
        main()
    except ValueError as e:
        sys.exit('STOP · '+str(e)+' · не повторяйте загрузку автоматически')
    except (OSError,EOFError,KeyboardInterrupt,subprocess.SubprocessError):
        sys.exit('STOP · прервано или отказ транспорта. Не повторяйте загрузку автоматически.')
