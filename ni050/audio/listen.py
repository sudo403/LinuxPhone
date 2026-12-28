"""Explicit, transient playback of the Nura output over authenticated USB NCM."""
import os
import shutil
import subprocess as sp
import sys


def stop(proc):
    if proc.stdin:
        proc.stdin.close()
    try:
        proc.wait(timeout=3)
    except sp.TimeoutExpired:
        proc.terminate()
        try:
            proc.wait(timeout=2)
        except sp.TimeoutExpired:
            proc.kill()
            proc.wait()


def connect(ssh, player):
    # Keep stdin open for the remote FIFO worker. EOF unloads the temporary sink.
    source = sp.Popen(ssh, stdin=sp.PIPE, stdout=sp.PIPE, start_new_session=True)
    output = None
    try:
        output = sp.Popen(player, stdin=source.stdout, start_new_session=True)
        source.stdout.close()
        while True:
            try:
                rc = output.wait(timeout=.25)
                break
            except sp.TimeoutExpired:
                pass
        return rc or source.wait(timeout=5)
    except KeyboardInterrupt:
        return 0
    finally:
        if output and output.poll() is None:
            output.terminate()
            stop(output)
        stop(source)


def main():
    from lab.interactive.host03 import session
    if os.getuid()==0 or not sys.stdin.isatty():
        raise SystemExit('Нужен интерактивный терминал пользователя ноутбука.')
    if not shutil.which('pacat',path='/usr/bin'):
        raise SystemExit('Для воспроизведения нужен /usr/bin/pacat на ноутбуке.')
    session.target()
    print('На ноутбук через USB пойдёт весь звук, направленный на Nura_USB. '
          'Сохранения и микрофона нет. Уменьшите громкость на ноутбуке. Ctrl+C для остановки.')
    if input('Для приёма звука введите LISTEN > ') != 'LISTEN':
        return 1
    ssh = ['/usr/bin/ssh',*session.options(),'-T',session.target(),'/usr/local/bin/nura-audio-send']
    player = ['/usr/bin/pacat','--playback','--raw','--rate=48000','--format=s16le',
              '--channels=2','--volume=8192','--latency-msec=120','--client-name=Nura USB']
    return connect(ssh, player)


if __name__=='__main__':
    sys.exit(main())
