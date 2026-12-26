"""Attended sequence. Only the existing launchers can access boot transports."""
import argparse
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess as sp
import sys
import time
from . import evidence as ev
from .live import Live
from .summary import Journal
from safe.installer import require, Stop

ORDER=tuple(ev.PLAN)
FIRST=('Копия и возврат проверены, Pixel холодный, один кабель, нет других клиентов и OTA? '
       'Включите видео. Разрешаете автоматический переход в Fastboot через ADB?')
DESKTOP=('Проверяйте только пальцем после READY. Прокрутите меню, откройте Настройки '
         'и Системный монитор. Проверьте тач, поиск и экранную клавиатуру. '
         'При сбое нажмите Ctrl+C. Для окончания выберите «Возврат в Android».')
HINTS={'goff':DESKTOP,'gpu':DESKTOP+' После HTTPS откройте браузер и проверьте интернет.',
       'netprobe':'Не отключайте USB. Дождитесь двух HTTPS и автовозврата. Рабочий стол не трогайте.'}


def program(app):
    kits={}
    for release,root in [('NI-03.6.1',app.V.with_name('oriole-interactive-03.6.1')),('NI-03.9.1',app.V)]:
        rev=(root/'REVISION').read_text().strip()
        require(re.fullmatch('[a-f0-9]{40}',rev) and (release!='NI-03.6.1' or rev==ev.PREV),'revision')
        names=('images.json','root03.digest','SHA256SUMS','nura-run')
        digests={k:ev.sha(root/k) for k in names}
        files=ev.load(root/'images.json')
        require(set(files)=={'ram-overlays.img','vendor_boot.img','boot.img'},'набор образов')
        size,sha=(root/'root03.digest').read_text().split()
        files['nura.sqfs']=[sha,int(size)]
        for name,(sha,size) in files.items():
            require(re.fullmatch('[a-f0-9]{64}',sha) and (root/name).stat().st_size==size,'образ '+name)
            digests[name]=sha
        kits[release]=dict(revision=rev,sha256=digests)
    return dict(kits=kits,host_revision=app.host_revision(),baseline=ev.sha(app.BASE/'baseline.json'),stock=ev.sha(app.BASE/'stock.json'),
                steps=[[k,*ev.PLAN[k],HINTS.get(k,'')] for k in ORDER])


def key(plan):
    return hashlib.sha256(json.dumps(plan,sort_keys=True).encode()).hexdigest()


def scope(plan,start,only_devfreq):
    if only_devfreq:
        require(start==ORDER.index('devfreq'),'ожидался этап Devfreq')
        return start+1,key(dict(plan,authorized_steps=['devfreq']))
    return len(ORDER),key(plan)


def overview(plan,start,only_devfreq=False):
    end,digest=scope(plan,start,only_devfreq)
    print('ПРОГРАММА',digest)
    if only_devfreq:
        print('Только GPU Devfreq Probe. После проверки возврата Android программа остановится.')
    print('Анализатор ноутбука',plan['host_revision'])
    print('До согласия проверьте в Android, что OTA не загружается, не ставится и не ожидает '
          'перезагрузки. Без такой проверки при недоступном UpdateEngine начинать нельзя. '
          'Подтверждение RAM включает эту проверку. При смене статуса отмените продолжение.')
    for name,kit in plan['kits'].items():
        print(name,kit['revision'])
        for f,h in kit['sha256'].items():
            print('  SHA256',h,f)
    for i,(stage,mode,name,_) in enumerate(plan['steps'][:end]):
        print(i+1,'проверено ранее' if i<start else 'WAITING',stage,name,HINTS.get(stage,''))
    n=end-start
    print(f'{n} временных загрузок, {2*n} перезагрузок (Android → загрузчик и Linux → Android), '
          f'{n} переходов boot в RAM. Ориентир {3*n}–{7*n} минут плюс охлаждение и работа владельца.')
    print('Только stage/boot в RAM. Нет записи образов в разделы, UFS и PHY выключены. '
          'Не меняем AVB, слоты, загрузчик, OPP, зарядку. Обычная Android работает самостоятельно.\n'
          'Safety Supervisor, schedutil, NORMAL 1803/1999/1745 МГц и более строгие ограничения сохранены. '
          'Аварийный запрос при 70 °C SoC в графических и probe-режимах, контроль батареи и свежести. '
          'STOP при перегреве, потере измерений, ошибке GPU/CPUFreq, USB или возврата. Без повторов.\n'
          + ('Без раздачи сети и рабочего стола. ' if only_devfreq else
             'Последние два этапа используют временный общий интернет NetworkManager и SSH по USB. ')+
          'Нужны питание ноутбука, резервная копия, проверенный возврат, холодный Pixel, один кабель, '
          'без OTA и других клиентов. Включите видео телефона. Не снимайте PIN на ноутбуке.\n'
          'Ctrl+C отменяет продолжение. Не вынимайте кабель. Дождитесь возврата либо завершите рабочий стол '
          'через «Возврат в Android». Системные запросы Android и sudo остаются отдельными.',flush=True)


def offline(app):
    require(shutil.disk_usage(app.P).free>2*1024**3,'нужно более 2 ГиБ под журналы')
    for cmd in 'adb fastboot avbtool sha256sum git bwrap sudo udevadm loginctl ip ssh ssh-keygen journalctl nmcli dnsmasq'.split():
        require(shutil.which(cmd,path='/usr/bin'), 'не найден '+cmd)
    require(importlib.util.find_spec('dbus'),'python-dbus')
    for root in (app.V.with_name('oriole-interactive-03.6.1'),app.V):
        sp.run([root/'nura-run','check'],cwd=root,check=True)
    app.check_host()
    sp.run([ev.TOOLS/'observe'],stdin=sp.DEVNULL,check=True,timeout=10)


def laptop():
    supplies=Path('/sys/class/power_supply')
    require(any((d/'online').is_file() and (d/'online').read_text().strip()=='1' and
                (d/'type').read_text().strip() in ('Mains','USB_PD','USB_C')
                for d in supplies.glob('*')),'нужно подтверждённое внешнее питание ноутбука')
    for p in Path('/proc').glob('[0-9]*/comm'):
        try:
            name=p.read_text().strip()
            if name in ('adb','fastboot','scrcpy'):
                args=(p.parent/'cmdline').read_bytes().split(b'\0')
                require(name=='adb' and b'fork-server' in args and b'server' in args,
                        'закройте конкурирующий клиент '+name)
        except (FileNotFoundError,ProcessLookupError):
            pass


def adb(app,*args):
    r=sp.run([app.ADB,*args],capture_output=True,text=True,env=app.CLIENT_ENV,
             stdin=sp.DEVNULL,timeout=10)
    require(not r.returncode,'ошибка Android')
    return r.stdout


def wait_auth(app,serial,stop):
    deadline=time.monotonic()+120
    while True:
        require(not stop(),'отмена')
        rows=[x.split() for x in adb(app,'devices').splitlines()[1:] if x.strip()]
        require(len(rows)==1 and rows[0][0]==serial and len(rows[0])==2,'USB/ADB неоднозначен или потерян')
        state=rows[0][1]
        if state=='device':
            app.authorized(serial)
            return
        require(state in ('offline','unauthorized') and time.monotonic()<deadline,'нет авторизации Android')
        print('WAITING · разблокируйте Android и разрешите USB-отладку на телефоне',flush=True)
        time.sleep(2)


def cool(app,identity,stop,journal):
    laptop()
    s,port=app.detect('adb',identity)
    wait_auth(app,s,stop)
    row=app.capture('adb',s,sp.run)
    ev.require_android(row,identity)
    require(70<=row['battery']<=100,'заряд Pixel ниже 70%')
    start=time.monotonic()
    count=0
    while True:
        require(not stop() and time.monotonic()-start<600,'остановка или нет охлаждения за 10 мин')
        require(app.detect('adb',identity)==(s,port),'смена USB')
        extra=app.android_extra(s,sp.run)
        require(extra.get('battery.health')=='2' and extra.get('battery.scale')=='100'
                and 70<=int(extra['battery.level'])<=100 and
                extra['update_engine'] in (None,'UPDATE_STATUS_IDLE'),'батарея или OTA')
        dc=int(extra['battery.temperature'])
        text=adb(app,'-s',s,'shell','dumpsys','thermalservice')
        status=re.findall(r'(?im)^\s*Thermal Status:\s*([0-9]+)\s*$',text)
        require(len(status)==1 and int(status[0])<=1 and 100<=dc<420 and
                not re.search(r'(?i)override\s*[:=]\s*true',text),'тепловое состояние Android неизвестно или опасно')
        count=count+1 if dc<=350 and status==['0'] else 0
        journal.event('WAITING',f'Android Thermal {status[0]} · батарея {dc/10:g} °C · охлаждение {count}/2')
        if count>=2:
            return s,port
        time.sleep(15)


class Permit:
    """Ephemeral, ordered, single-use. No persisted or CLI authorization."""
    def __init__(self,plan,start,ask,only_devfreq=False):
        self.end,self.digest=scope(plan,start,only_devfreq)
        self.fingerprint=key(plan)
        self.index=start
        self.stopped=False
        self.active=False
        phrase='RAM '+self.digest[:12]
        require(ask('Подтверждаю условия и разрешаю всю указанную программу один раз ['+phrase+'] ')==phrase,
                'отказ владельца')

    def issue(self,plan,stage):
        require(not self.active and not self.stopped and key(plan)==self.fingerprint and
                self.index<self.end and ORDER[self.index]==stage,'согласие недействительно')
        self.active=True

    def advance(self):
        require(self.active and not self.stopped,'остановлено владельцем')
        self.active=False
        self.index+=1


def legacy(app):
    # Child-only module namespace. Do not mix either release's safe/ or lab/.
    src=app.P/'work/ni0361/src/oriole-safe-a2/lab/interactive/launcher.py'
    for name in list(sys.modules):
        if name.split('.')[0] in ('lab','safe'):
            del sys.modules[name]
    spec=importlib.util.spec_from_file_location('ni0361_launcher',src)
    old=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(old)
    require(old.F==src.parents[2] and old.V==app.V.with_name('oriole-interactive-03.6.1'),'NI0361')
    return old


def prompts(stage):
    release='NI-03.6.1' if stage=='power361' else 'NI-03.9.1'
    mode=ev.PLAN[stage][0]
    timing='Автовозврат через 180 с после READY.' if stage=='netprobe' else 'Автовозврат после пробы, возможен отказ.' if mode in ('power','probe','display') else 'Нет таймера возврата.'
    return [(FIRST,'ДА'),(f'{release} · {mode}, одна временная загрузка. {timing} Разрешаете?','RAM '+release)]


def child(app,stage,plan,permit,stopfile,device):
    require(permit.active and ORDER[permit.index]==stage and not permit.stopped,'порядок')
    api=legacy(app) if stage=='power361' else app
    expected=prompts(stage)
    def check():
        require(not stopfile.exists() and key(program(app))==permit.fingerprint,'отмена или смена комплекта')
    def authorize(question,token):
        check()
        require(expected and expected.pop(0)==(question,token),'изменился запрос программы')
        if token=='ДА':
            require(api.detect('adb',api.read(api.BASE/'baseline.json')['id'])==device,'смена порта')
        print('Согласовано ·',stage,'·',('переход в загрузчик' if token=='ДА' else 'одна RAM-загрузка'),flush=True)
    # The original checks, OS prompts, locks, monitor and return path remain in effect.
    api.yes=authorize
    original=api.transmit
    def transmit(*args):
        check()
        require(not expected,'не завершены проверки допуска')
        # Also catch same-size substitution since the offline check.
        pins=plan['kits']['NI-03.6.1' if stage=='power361' else 'NI-03.9.1']['sha256']
        for name,sha in pins.items():
            require(ev.sha(api.V/name)==sha,'изменён '+name)
        check()
        return original(*args)
    api.transmit=transmit
    wait=api.wait_bootloader
    def guarded_wait(*args):
        check()
        return wait(*args)
    api.wait_bootloader=guarded_wait
    check()
    api.trial(api.Attempt(),False,'power' if stage=='power361' else stage)
    require(not expected,'неполный запуск')


def launch(app,stage,plan,permit,journal,device):
    folder=journal.folder
    cancel=folder/'cancel'
    logs=app.P/'logs'
    before=set(logs.glob('ni.*'))
    start=time.monotonic()
    sys.stdout.flush()
    pid=os.fork()
    if pid==0:
        signal.pthread_sigmask(signal.SIG_BLOCK,{signal.SIGINT,signal.SIGHUP})
        def stop_child(*_):
            cancel.touch(exist_ok=True)
        signal.signal(signal.SIGTERM,stop_child)
        try:
            child(app,stage,plan,permit,cancel,device)
        except BaseException as exc:
            print('STOP ·',str(exc) if isinstance(exc,Stop) else type(exc).__name__,
                  '· не повторяйте загрузку. См. RECOVERY.md',flush=True)
            os._exit(1)
        os._exit(0)
    observer=None
    run=None
    last=-10
    fault=None
    while True:
        done,code=os.waitpid(pid,os.WNOHANG)
        try:
            if permit.stopped and not cancel.exists():
                cancel.touch(exist_ok=False)
            new=set(logs.glob('ni.*'))-before
            require(len(new)<=1,'конфликт сеансов')
            if new and not run:
                run=new.pop()
                require(not run.is_symlink(),'недопустимый журнал')
                journal.attach(stage,run)
            if run and not observer and list(run.glob('*/events.jsonl')):
                observer=Live(ev.stream(run),folder/(stage+'.shadow.jsonl'),stage)
            elapsed=time.monotonic()-start
            if observer and elapsed-last>=2:
                last=elapsed
                observer.show(elapsed)
        except Exception as exc:
            if not fault:
                fault=exc
                print('STOP ·',exc,'· завершите рабочий стол, дождитесь возврата Android',flush=True)
            permit.stopped=True
        if done:
            break
        time.sleep(.25)
    if observer:
        observer.close()
    if run and (run/'session-status.json').is_file():
        status=ev.load(run/'session-status.json')
        if status.get('power_status')==77:
            raise Stop('Отказ допуска Power/Thermal (77). См. G391 и последние метки в отчёте.')
    if fault:
        raise fault
    require(not cancel.exists(),'отмена текущего запуска')
    if code and run and (run/'stop.txt').is_file():
        raise Stop('проверка launcher остановлена · '+run.name+'/stop.txt')
    require(code==0 and run and observer,'неполный запуск или STOP · проверьте исходный журнал и возврат Android')
    return run


def sources(run):
    names=['baseline.json','stock.json','ni03.json','android.json','android-details.json',
           'before.json','now.json','after.json','after-details.json','attempt','result.txt','fb.raw']
    if os.path.lexists(run/'ota-source.txt'):
        names.append('ota-source.txt')
    return {name:ev.sha(run/name) for name in names}


def history(logs):
    return [d for d in ev.history(logs) if (d/'attempt').read_text().strip() in ('NI-03.6.1','NI-03.9.1')]


def restore(logs,prior,plan,identity,revision):
    saved=ev.load(prior/'suite.json')
    require(saved['program']==plan and saved['source']=='physical-program','смена программы, baseline или сборки')
    attempts=history(logs)
    prefix=[]
    for stage in ORDER:
        r=saved['steps'][stage]
        if r['status']!='PASS':
            break
        run=logs/r['run']
        require(run.parent==logs and run in attempts and run.samefile(prior/stage),'замена журнала')
        proof=ev.verify(run,stage,identity,revision)
        shadow=prior/(stage+'.shadow.jsonl')
        require(r['stream_sha256']==proof['stream_sha256'] and r['shadow_sha256']==ev.sha(shadow)
                and r['sources']==sources(run),'свидетельство изменилось')
        prefix.append((stage,run,proof,shadow))
    require(all(r['status']!='PASS' for s,r in saved['steps'].items() if s not in ORDER[:len(prefix)]),
            'непоследовательный PASS')
    chain=ev.chain(logs,identity,revision,ORDER[len(prefix)] if len(prefix)<len(ORDER) else None)
    require([(s,d) for s,d,*_ in prefix]==chain[:len(prefix)],'устаревший PASS')
    last=prefix[-1][1] if prefix else None
    if attempts and attempts[-1]!=last:
        failed=attempts[-1]
        require(len(prefix)<len(ORDER) and saved['steps'][ORDER[len(prefix)]].get('run')==failed.name,
                'есть чужой или незавершённый сеанс')
        ev.require_android(ev.load(failed/'after.json'),identity)
        require((failed/'result.txt').is_file() and not (failed/'stop.txt').exists(),
                'не подтверждён возврат Android, нужен отдельный разбор')
    return prefix


def run_steps(app,plan,permit,journal,identity,revision):
    logs=app.P/'logs'
    previous=None
    for i in range(permit.index,permit.end):
        stage=ORDER[i]
        row=journal.rows[stage]
        row['status']='WAITING'
        journal.event('WAITING',f'{i+1}/{len(ORDER)} · '+ev.PLAN[stage][1]+' · допуск')
        require(key(program(app))==permit.fingerprint and not permit.stopped,'смена программы или отмена')
        chain=ev.chain(logs,identity,revision,stage)
        require([(s,p.name) for s,p in chain[:i]]==[(s,journal.rows[s]['run']) for s in ORDER[:i]],
                'смена цепочки свидетельств')
        require(len(chain)<=i+1,'внешнее испытание')
        for prior,d in chain[:i]:
            r=journal.rows[prior]
            require(sources(d)==r['sources'] and ev.sha(ev.stream(d))==r['stream_sha256'],
                    'изменение исходного свидетельства '+prior)
        device=cool(app,identity,lambda:permit.stopped,journal)
        require(not previous or previous==device,'другой USB порт')
        previous=device
        permit.issue(program(app),stage)
        row['status']='RUNNING'
        journal.event('RUNNING',stage+' · '+HINTS.get(stage,'Не трогайте телефон до возврата Android.'))
        journal.render()
        run=launch(app,stage,plan,permit,journal,device)
        require(not permit.stopped,'отмена владельцем')
        journal.event('WAITING','H · сверка Android, телеметрии и допуска')
        proof=ev.verify(run,stage,identity,revision)
        if stage!='power361':
            require(proof.get('acm'),'не подтверждён новый приёмник ACM')
        row['sources']=sources(run)
        if stage in ('gpu','goff'):
            journal.event('RUNNING','Получены события касания и отметка ручного возврата · '+stage)
        journal.result(stage,proof,journal.folder/(stage+'.shadow.jsonl'))
        permit.advance()
    if permit.end==len(ORDER):
        journal.data['status']='PASS'
    else:
        journal.data.update(status='PAUSED',reason='Devfreq проверен. Следующие этапы не согласованы.')
        for stage in ORDER[permit.end:]:
            journal.rows[stage]['status']='SKIPPED'
    journal.render()


def recent(logs,physical=True):
    return max((d for d in logs.glob('hardware-suite-????????-??????') if not d.is_symlink()
                and (not physical or not (d/'offline').exists())),default=None)


def show(folder):
    d=ev.load(folder/'suite.json')
    print(d['source'],d['status'],d.get('reason',''))
    for k,r in d['steps'].items():
        print(k,r['status'],{a:r[a] for a in ('android','peaks_mC','cpu_peak_MHz','gpu_peak_MHz',
                'cooling','manual','unverified','unverified_partial','network','gpu','reason') if a in r})
    print('Смена физической политики не допущена.',folder/'REPORT.html')


def main(app,args):
    parser=argparse.ArgumentParser(prog='nura-run test-all',allow_abbrev=False)
    group=parser.add_mutually_exclusive_group()
    for arg in ('status','report','resume','dry-run'):
        group.add_argument('--'+arg,action='store_true')
    recovery=parser.add_mutually_exclusive_group()
    recovery.add_argument('--review-acm',action='store_true',
                          help='только офлайн-проверка исходного STOP Devfreq')
    recovery.add_argument('--resume-display',action='store_true',
                          help='повторно проверить Display из исходного STOP и продолжить с Devfreq')
    recovery.add_argument('--recover-thermb',action='store_true',
                        help='новая квалификация Supervisor после проверенного STOP 77 NI-03.9')
    parser.add_argument('--only-devfreq',action='store_true',help='с --resume провести только Devfreq')
    a=parser.parse_args(args)
    require(not a.only_devfreq or a.resume,'одна проба требует --resume')
    require(not (a.recover_thermb or a.resume_display or a.review_acm) or not (a.resume or a.report or a.status),'несовместимые параметры')
    logs=app.P/'logs'
    prior=recent(logs)
    if a.status or a.report:
        target=prior or recent(logs,False)
        require(target,'ещё нет программы')
        if a.report:
            guard=(logs/'.suite39.lock').open('a')
            fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
            j=Journal.__new__(Journal)
            j.folder=target
            j.data=ev.load(target/'suite.json')
            j.rows=j.data['steps']
            if prior:
                plan=program(app)
                try:
                    restore(logs,prior,plan,ev.load(app.BASE/'baseline.json')['id'],plan['kits']['NI-03.9.1']['revision'])
                except Exception as exc:
                    print('INCOMPLETE · исходные данные не перепроверены ·',exc)
                    print(target/'REPORT.html')
                    raise
            j.render()
        if a.status:
            print('Снимок статуса. Для проверки источников используйте --report.')
        show(target)
        return
    with (logs/'.suite39.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        prior=recent(logs)
        plan=program(app)
        identity=ev.load(app.BASE/'baseline.json')['id']
        rev=plan['kits']['NI-03.9.1']['revision']
        offline(app)
        require(plan==program(app),'программа изменена во время проверки')
        prefix=[]
        repair=None
        acm_reviewed=False
        if a.review_acm or (a.resume and prior and ev.load(prior/'suite.json')['program']!=plan):
            from . import acm_review
            require(prior,'нет программы для проверки')
            prefix=acm_review.review(prior,plan,identity)
            if a.review_acm:
                return
            acm_reviewed=True
        if a.resume_display:
            from .display_replay import replay
            require(prior,'нет исходной программы')
            prefix,repair=replay(app,prior,plan,identity)
            print('STOP сохранён. Новое согласие только на Devfreq → Offline → G → USB Network → Online.')
            if a.dry_run:
                overview(plan,len(prefix))
                return
        if a.recover_thermb:
            from .recovery391 import requalify
            require(prior,'нет предшествующей программы')
            prefix,repair=requalify(app,prior,plan,identity,rev)
            print('Проверена исходная остановка thermB · 77. Исправлен порядок чтения времени. '
                  'Точная причина старого отказа не записана. Новый boot.img требует повторной '
                  'проверки Power и A перед B. Будут сохранены все старые результаты. '
                  'Согласие охватывает повтор thermB только на исправленном комплекте.')
        if a.dry_run:
            overview(plan,len(prefix))
            j=Journal(logs,plan,True)
            j.data.update(status='SKIPPED',repair=repair,reason='Только офлайн-проверка комплектов. Телефон и питание не проверялись.')
            j.render()
            show(j.folder)
            return
        require(sys.stdin.isatty() and sys.stdout.isatty(),'только локальный интерактивный терминал')
        review=False
        if a.resume:
            require(prior,'нет физической программы')
            if not acm_reviewed:
                prefix=restore(logs,prior,plan,identity,rev)
            require(len(prefix)<len(ORDER),'программа завершена')
            review=True
        elif not repair:
            require(not history(logs) and not prior,'предыдущая программа или попытка · проверьте --status и --resume')
        laptop()
        with (logs/'.ni-lock').open('a') as guard:
            fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
        overview(plan,len(prefix),a.only_devfreq)
        if review:
            show(prior)
            resolution=input('Разберите причину остановки. Только после устранения введите «УСТРАНЕНО » и описание без личных данных. ')
            require(resolution.startswith('УСТРАНЕНО ') and len(resolution.strip())>20,'не подтверждён разбор')
        try:
            permit=Permit(plan,len(prefix),input,a.only_devfreq)
        except (Stop,EOFError,KeyboardInterrupt):
            refused=Journal(logs,plan,True)
            refused.stop(None,'Программа не согласована. Физических действий не было.')
            raise
        # This preflight only verifies the local udev rule and logind session.
        # Authentication failure before a boot must not consume a physical slot.
        try:
            app.prepare_usb()
        except (Exception,KeyboardInterrupt):
            failed=Journal(logs,plan,True)
            failed.stop(None,'Нет допуска ноутбука (sudo, udev или logind). Телефон не использован.')
            raise
        require(not permit.stopped and plan==program(app) and prior==recent(logs),
                'отмена или изменение программы во время подготовки ноутбука')
        if a.resume_display:
            from .display_replay import inventory
            require(inventory(prior)==repair['inputs_sha256'],'изменение исходных материалов')
        if acm_reviewed:
            require(acm_review.inventory(prior)==acm_review.INPUTS,'изменение исходных материалов ACM')
        j=Journal(logs,plan)
        def halt(*_):
            permit.stopped=True
            os.write(2,'\nSTOP · дальнейшие этапы отменены. Дождитесь возврата. На рабочем столе выберите возврат в Android.\n'.encode())
        for sig in (signal.SIGINT,signal.SIGHUP,signal.SIGTERM):
            signal.signal(sig,halt)
        try:
            if repair:
                j.data['repair']=repair
                j.event('WAITING','Новая квалификация после STOP · '+repair['previous_review'])
            j.data['status']='RUNNING'
            j.data['authorized_steps']=list(ORDER[permit.index:permit.end])
            j.event('RUNNING','согласовано '+permit.digest+' · '+', '.join(j.data['authorized_steps']))
            if acm_reviewed:
                j.data['acm_review']=dict(previous=prior.name,previous_status='STOP',
                        inputs_sha256=acm_review.INPUTS,previous_host=acm_review.OLD_HOST)
            if review:
                j.event('WAITING','разбор '+prior.name+' '+resolution[:500])
            for stage,run,proof,shadow in prefix:
                j.attach(stage,run)
                dest=j.folder/shadow.name
                if a.resume_display or acm_reviewed:
                    check=ev.load(shadow.parent/'suite.json')['steps'][stage]
                    require(ev.sha(shadow)==check['shadow_sha256'] and sources(run)==check['sources']
                            and ev.sha(ev.stream(run))==proof['stream_sha256'],'изменение после проверки')
                shutil.copyfile(shadow,dest)
                j.rows[stage]['sources']=sources(run)
                j.result(stage,proof,dest)
            require(not permit.stopped,'отмена')
            run_steps(app,plan,permit,j,identity,rev)
        except BaseException as exc:
            reason=str(exc) if isinstance(exc,(Stop,RuntimeError)) else type(exc).__name__
            j.stop(ORDER[permit.index] if permit.index<len(ORDER) else None,reason)
            raise
        finally:
            show(j.folder)
