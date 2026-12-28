"""Single low-level test tone on a user-selected external sink over NCM."""
import os
import subprocess as sp
import sys

# Fixed stdin program. No sink or device name is interpolated into the shell.
WORKER = r'''
import json, math, os, struct, subprocess as sp, sys

def play(choice):
    runtime='/run/user/'+str(os.getuid())
    os.environ.update(XDG_RUNTIME_DIR=runtime, PULSE_SERVER='unix:'+runtime+'/pulse/native',LC_ALL='C')
    def read(*args):
        return sp.check_output(args,text=True,timeout=5,stderr=sp.DEVNULL).strip()
    def default():
        return read('pactl','get-default-sink')
    name=default()
    if not ((choice=='USB' and name=='nura_usb') or
            (choice=='BT' and name.startswith('bluez_output.'))):
        return 3
    if read('pactl','get-sink-mute',name)!='Mute: no':
        return 4
    nodes=(node.get('info',{}).get('props',{}) for node in json.loads(read('pw-dump'))
           if node.get('type')=='PipeWire:Interface:Node')
    props,=[p for p in nodes if p.get('node.name')==name and p.get('media.class')=='Audio/Sink']
    serial=int(props['object.serial'])
    if serial<=0 or default()!=name:
        return 5
    pcm=bytearray()
    for i in range(12000):
        ramp=min(1,i/480,(11999-i)/480)
        sample=round(160*ramp*math.sin(2*math.pi*440*i/48000))
        pcm.extend(struct.pack('<hh',sample,sample))
    # Explicit serial prevents selecting a replacement device by name.
    safeguards='{"node.dont-reconnect":true,"node.dont-move":true,"node.dont-fallback":true}'
    sp.run(['pw-cat','--playback','--raw','--format','s16','--rate','48000','--channels','2',
            '--target',str(serial),'--properties',safeguards,'-'],input=pcm,timeout=4,check=True,
            stdout=sp.DEVNULL,stderr=sp.DEVNULL)
    return 0

try:
    sys.exit(play(sys.argv[1]))
except (KeyError,TypeError,ValueError,OSError,sp.SubprocessError):
    sys.exit(6)
'''


def main():
    from lab.interactive.host03 import session
    if os.getuid()==0 or not sys.stdin.isatty():
        raise SystemExit('Нужен терминал обычного пользователя ноутбука.')
    session.target()
    print('Тест 440 Гц, 250 мс, пик −46 дБFS. Уменьшите громкость, снимите наушники. '
          'В настройках телефона выберите выход. Ctrl+C отменяет запуск.')
    mode=input('Введите USB для Nura_USB или BT для уже подключённых наушников > ')
    if mode not in ('USB','BT'):
        return 1
    ssh=['/usr/bin/ssh',*session.options(),'-T',session.target(),'/usr/bin/python3','-IB','-',mode]
    try:
        proc=sp.run(ssh,input=WORKER.encode(),timeout=23)
    except (KeyboardInterrupt,sp.TimeoutExpired):
        return 1
    if proc.returncode:
        print('Тест не завершён. Проверьте сеанс, выбор выхода и отключение звука.')
        return 1
    print('PipeWire завершил отправку. Слышимость проверяет владелец.')
    return 0


if __name__=='__main__':
    sys.exit(main())
