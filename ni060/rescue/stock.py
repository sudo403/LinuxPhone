"""A2 preflight and attended checklist. The only transports are read-only."""
from pathlib import Path
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import owner
from owner import factory, require

STEPS = (
    ('loader', 'Заводской загрузчик, затем возврат в загрузчик'),
    ('radio', 'Заводской модем, затем возврат в загрузчик'),
    ('update', 'Заводской пакет A2 с очисткой userdata и metadata, разметка super, перезапуск'),
)


def probe():
    port, serial = owner.connected_pixel()
    owner.same_port(port, serial, True)
    require(owner.select() == serial, 'Несколько устройств или другой USB')
    want = {k:v for k,v in owner.EXPECTED.items()
            if k not in ('current-slot','slot-successful:a','slot-unbootable:a')}
    for k,v in want.items():
        require(owner.getvar(serial,k)==v, 'Несовпадение Fastboot · '+k)
    slot = owner.getvar(serial,'current-slot')
    require(slot in ('a','b'), 'Неизвестный слот')
    flags = {'current':slot}
    for side in ('a','b'):
        for kind in ('slot-successful','slot-unbootable'):
            key = kind + ':' + side
            value = owner.getvar(serial,key)
            require(value in ('yes','no'), 'Нет ответа · '+key)
            flags[key] = value
        require(not (flags['slot-unbootable:'+side]=='yes' and
                     flags['slot-successful:'+side]=='yes'), 'Состояния слота противоречат друг другу')
    require(owner.getvar(serial,'battery-soc-ok')=='yes', 'Питание не подтверждено загрузчиком')
    owner.same_port(port, serial, True)
    require(owner.select()==serial, 'Смена USB')
    return serial,flags


def verify(serial=None):
    port, current = owner.connected_pixel()
    require(serial is None or serial==current, 'Смена устройства')
    owner.same_port(port,current,False)
    owner.authorized(port,current)
    def prop(name):
        return owner.client([owner.ADB,'-s',current,'shell','getprop',name])
    for key in ('ro.product.device','sys.boot_completed','ro.build.id','ro.bootloader','ro.boot.vbmeta.digest'):
        require(prop(key)==owner.ANDROID[key], 'Сборка Android A2 не подтверждена · '+key)
    require(set(prop('gsm.version.baseband').split(','))=={factory.RADIO},'Неверная версия модема')
    slot=prop('ro.boot.slot_suffix')
    require(slot in ('_a','_b'),'Нет действующего слота')
    owner.same_port(port,current,False)
    print('Загрузка Android oriole A2 подтверждена через ADB. Слот',slot[-1])
    return slot[-1]


def checklist(serial, flags):
    # Keep the audit trail outside the checked kit. No device ID or raw replies.
    path = Path(tempfile.mkdtemp(prefix='nura-stock-',dir=Path.home()))/'events.jsonl'
    print('Журнал',path,flush=True)
    with path.open('x',encoding='utf-8') as f:
        def log(stage, **values):
            f.write(json.dumps(dict(time=int(time.time()),stage=stage,**values))+'\n')
            f.flush()
            os.fsync(f.fileno())
        log('preflight',sha256=factory.SHA,slots=flags)
        print('Проверьте историю обновлений и ограничения anti-rollback для ОБОИХ слотов. '
              'Заряд не менее 70%, устройство холодное, питание и кабель надёжны. '
              'Нужны проверенные резервные копии. Будут потеряны Linux и данные Android.')
        if input('Если всё проверено и вы согласны, введите RESTORE ORIOLE A2 ERASE > ')!='RESTORE ORIOLE A2 ERASE':
            log('cancelled')
            raise ValueError('Отменено')
        log('owner-confirmed')
        print('Это журнал действий владельца. Программа НЕ выполняет прошивку. '
              'Сверьте каждый этап с заводским flash-all.sh в отдельно проверенной распаковке.')
        for step,desc in STEPS:
            same,after=probe()
            require(same==serial and after['current']==flags['current'], 'Смена устройства или слота')
            print(desc)
            log(step+'-awaiting-owner')
            require(input('Только после успешного ручного этапа введите OK > ')=='OK','Этап не подтверждён')
            log(step+'-owner-reported')
        print('Завершите первый запуск Android. Для автоматической сверки нужен уже авторизованный ADB.')
        if input('После авторизации нажмите Enter, для отложенной проверки введите STOP > '):
            log('verification-pending')
            raise ValueError('Проверка отложена')
        log('android-verified',slot=verify(serial))


def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(allow_abbrev=False)
    p.add_argument('mode',choices=('stock-plan','stock-verify'))
    p.add_argument('--archive',type=Path)
    g=p.add_mutually_exclusive_group()
    g.add_argument('--probe',action='store_true')
    g.add_argument('--checklist',action='store_true')
    args=p.parse_args()
    owner.check(owner.ROOT)
    if args.mode=='stock-verify':
        require(not (args.archive or args.probe or args.checklist),'stock-verify не принимает флагов')
        return verify()
    require(args.archive,'Нужен --archive с заводским ZIP A2')
    factory.check(args.archive)
    for i,(_,desc) in enumerate(STEPS,1):
        print(i,desc)
    print('План без записи. Успешный preflight не доказывает допустимость отката. '
          'Неизвестная история обновлений или более новая прошивка исключают A2.')
    if args.probe or args.checklist:
        require(os.getuid()!=0, 'Запустите без root')
        if args.checklist:
            require(sys.stdin.isatty() and sys.stdout.isatty(),'Только терминал владельца')
        serial,flags=probe()
        print('Fastboot проверен',flags)
        if args.checklist:
            checklist(serial,flags)


if __name__=='__main__':
    try:
        main()
    except (OSError,EOFError,KeyboardInterrupt,subprocess.SubprocessError,ValueError) as error:
        reason=str(error) if isinstance(error,ValueError) else 'Прервано или нет транспорта'
        sys.exit('STOP · '+reason+' · не повторяйте автоматически')
