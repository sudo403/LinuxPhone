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
    r=subprocess.run(args,stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=seconds,
                     env={'PATH':'/usr/bin','LC_ALL':'C'})
    require(r.returncode==0,'Ошибка клиента USB')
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


def send(root,s,pins,events):
    for op,name in STEPS:
        gate(s)
        require(digest(root/name)==pins[name][0],'Подмена '+name)
        ack=client([FASTBOOT,'-s',s,op,str(root/name)],45 if op=='boot' else 15)
        require('FAILED' not in ack and ack.count('OKAY')==(2 if op=='boot' else 1)
                and (op!='boot' or re.search(r'Booting\s+OKAY',ack)),op)
        events.append(op+' '+name)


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
                        m=re.fullmatch(rb'NURA50 RESCUE (\d{1,3}) (\d{1,3}) (\d{1,5}) (\d{7})',line.rstrip())
                        if m:
                            sample=list(map(int,m.groups()))
                            if len(result['samples'])<160:
                                result['samples'].append(sample)
                            result['acm']='PASS'
                continue
            if attr(port/'idVendor')!='18d1' or attr(port/'serial')!=s or attr(port/'idProduct')=='4ee0':
                continue
            # Optional return proof only. Do not require a running Android at entry.
            try:
                def prop(k):
                    return client(['/usr/bin/adb','-s',s,'shell','getprop',k])
                if prop('sys.boot_completed')=='1' and prop('ro.product.device')=='oriole' and \
                   prop('ro.boot.slot_suffix')=='_a' and prop('ro.build.id')==factory.BUILD.upper().removeprefix('ORIOLE-'):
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
    p.add_argument('--dry-run',action='store_true')
    p.add_argument('--archive',type=Path)
    a=p.parse_args()
    if a.mode=='factory-check':
        require(a.archive is not None,'Укажите --archive с исходным ZIP A2')
        return factory.check(a.archive)
    require(a.archive is None,'Архив только для factory-check')
    pins=check(ROOT)
    print('PASS · автономный комплект Rescue. Одна RAM-загрузка из штатного Fastboot, без UFS.')
    if a.mode=='check' or a.dry_run:
        print('Офлайн · без USB. При запуске будут проверены oriole A2, слот A, отсутствие snapshot и лимит.')
        return
    require(os.getuid()!=0 and sys.stdin.isatty() and sys.stdout.isatty(),'Только терминал владельца без root')
    print('Только для своего Pixel 6 oriole A2, один кабель, резервная копия проверена. '
          'OTA не идёт и не ожидает перезапуска, батарея ≥70%, аппарат холодный. '
          'Fastboot не подтверждает температуру и полный статус OTA. При сомнениях остановитесь. '
          'Риск зависания. Потребуется ручной перезапуск. Диагностика до 30 с, затем обычный restart.')
    require(input('Разрешить одну загрузку Rescue? Введите RESCUE  ')=='RESCUE','Отменено')
    result=dict(acm='NOT TESTED',android='INCOMPLETE',steps=[],samples=[],status='INCOMPLETE')
    dest=Path(tempfile.mkdtemp(prefix='nura-rescue-',dir=Path.home()))/'report.json'
    print('Отчёт',dest,flush=True)
    try:
        with (ROOT/'SHA256SUMS').open() as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            s=select()
            ports=[x for x in USB.iterdir() if attr(x/'idVendor')=='18d1' and
                   attr(x/'idProduct')=='4ee0' and attr(x/'serial')==s]
            require(len(ports)==1,'Неоднозначный порт')
            gate(s)
            send(ROOT,s,pins,result['steps'])
            observe(s,ports[0],result)
            require(result['android']=='PASS' and len(result['samples'])>=2,'Нет доказательства ACM или возврата')
            result['status']='PASS'
            print('PASS · ACM и возврат Android A2')
    finally:
        dest.write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':
    try:
        main()
    except ValueError as e:
        sys.exit('STOP · '+str(e)+' · не повторяйте загрузку автоматически')
    except (OSError,EOFError,KeyboardInterrupt,subprocess.SubprocessError):
        sys.exit('STOP · прервано или отказ транспорта. Не повторяйте загрузку автоматически.')
