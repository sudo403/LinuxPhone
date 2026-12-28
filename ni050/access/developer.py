"""Local controls for the future installed system. Never enable from the host."""
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import time

STORE = Path('/var/lib/nura/developer')
RUNTIME = Path('/run/nura-developer')
CONSENT = Path('/run/nura-consent/session')
UNIT = 'nura-developer.service'
CONFIG = '/etc/nura-sftp.conf'


def output(*argv, data=None):
    return sp.check_output(argv, input=data, text=True, timeout=4).strip()


def key_info(text):
    parts = text.strip().split(maxsplit=2)
    if len(parts) < 2 or parts[0] != 'ssh-ed25519' or not re.fullmatch(
            r'AAAAC3NzaC1lZDI1NTE5AAAAI[A-Za-z0-9+/]{43}',parts[1]):
        raise ValueError('expected one plain Ed25519 public key')
    key = ' '.join(parts[:2])+'\n'
    fingerprint = output('/usr/bin/ssh-keygen','-lf','-',data=key).split()[1]
    return key, fingerprint


def permitted(sid, idx):
    if not re.fullmatch(r'[0-9]{1,12}', sid):
        return False
    text = output('/usr/bin/loginctl','show-session',sid,'-p','Name','-p','Active',
                  '-p','LockedHint','-p','Remote','-p','Seat')
    attrs = dict(line.split('=',1) for line in text.splitlines())
    if attrs != dict(Name='nura',Active='yes',LockedHint='no',Remote='no',Seat='seat0'):
        return False
    dev, = json.loads(output('/usr/bin/ip','-j','addr','show','dev','usb0'))
    return (dev['ifindex'] == idx and dev.get('address') == '02:77:03:00:00:02'
            and 'LOWER_UP' in dev['flags']
            and [(a['local'],a['prefixlen']) for a in dev['addr_info'] if a['family']=='inet'] == [('10.77.0.2', 29)])


def write(path, value, mode):
    temporary = path.with_suffix('.new')
    with temporary.open('x') as fp:
        fp.write(value)
        fp.flush()
        os.fchmod(fp.fileno(), mode)
        os.fsync(fp.fileno())
    os.replace(temporary, path)
    fd = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def interface_index():
    return int(Path('/sys/class/net/usb0/ifindex').read_text())


def authorize(sid, tty, reader):
    idx = interface_index()
    if not permitted(sid,idx):
        raise PermissionError('local unlocked session and USB NCM required')
    trust = STORE/'trusted'
    known = trust.exists()
    if known:
        key, fp = key_info(trust.read_text())
    else:
        print('Введите публичный ключ ноутбука Ed25519:',file=tty,flush=True)
        key, fp = key_info(reader.readline(1024))
    server = key_info((STORE/'server.pub').read_text())[1]
    print('Ноутбук',fp,'\nТелефон',server,file=tty)
    print('Сверьте оба отпечатка. Для SFTP до блокировки, не более часа, введите USB.',file=tty,flush=True)
    if reader.readline().strip() != 'USB' or not permitted(sid,idx):
        raise PermissionError('approval required')
    if not known:
        write(trust,key,0o600)
    CONSENT.parent.mkdir(mode=0o700,exist_ok=True)
    write(CONSENT,f'{sid} {idx}\n',0o600)
    try:
        sp.run(['/usr/bin/systemctl','start',UNIT],check=True,timeout=20)
    except BaseException:
        CONSENT.unlink(missing_ok=True)
        raise


def serve():
    sid, raw = CONSENT.read_text().split()
    idx = int(raw)
    if not permitted(sid,idx):
        raise PermissionError('approval expired')
    key = key_info((STORE/'trusted').read_text())[0]
    write(RUNTIME/'client.pub','restrict '+key,0o644)
    # Only health data. No journal messages or filenames from the owner's home.
    info = dict(kernel=os.uname().release, uptime_s=int(time.monotonic()),
                failed_units=len(output('/usr/bin/systemctl','list-units','--failed','--plain',
                                        '--no-legend','--no-pager').splitlines()))
    write(STORE/'drop/export/status.json', json.dumps(info)+'\n',0o644)
    sp.run(['/usr/bin/sshd','-t','-f',CONFIG],check=True,timeout=5)
    with sp.Popen(['/usr/bin/sshd','-D','-e','-f',CONFIG]) as proc:
        try:
            while proc.poll() is None and CONSENT.is_file() and permitted(sid,idx):
                time.sleep(1)
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=2)


if __name__ == '__main__':
    if os.geteuid() != 0 or not (STORE/'drop/incoming').is_dir():
        raise SystemExit('installed service only')
    os.umask(0o077)
    if sys.argv[1:] == ['serve']:
        serve()
    elif len(sys.argv) == 3 and sys.argv[1] == 'enable':
        with open('/dev/tty','w') as terminal, open('/dev/tty','r') as reader:
            authorize(sys.argv[2],terminal,reader)
    elif sys.argv[1:] in (['disable'],['revoke']):
        CONSENT.unlink(missing_ok=True)
        if sys.argv[1] == 'revoke':
            (STORE/'trusted').unlink(missing_ok=True)
        sp.run(['/usr/bin/systemctl','stop',UNIT],check=True,timeout=15)
    else:
        raise SystemExit('enable SESSION | disable | revoke')
