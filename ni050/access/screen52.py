"""Separate local lock credential. No network, output, or administrator authentication."""
import ctypes
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import resource
import secrets
import stat
import subprocess as sp
import sys
import tempfile

BASE = Path('/var/lib/nura')
LOCK = BASE / 'screen.json'


def require(test):
    if not test:
        raise PermissionError('local lock unavailable')


def guard():
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    require(os.geteuid() == 0 and ctypes.CDLL(None).prctl(4,0,0,0,0) == 0)
    device = BASE.stat().st_dev
    dm = Path('/sys/dev/block') / f'{os.major(device)}:{os.minor(device)}' / 'dm'
    require((dm/'uuid').read_text().startswith('CRYPT-LUKS2-'))
    require((dm/'name').read_text().strip() == 'nura-data')
    require(BASE.resolve(strict=True)==BASE and BASE.stat().st_uid == 0 and
            BASE.stat().st_mode & 0o077 == 0)


def encode(value, salt):
    return hashlib.scrypt(value, salt=salt, n=32768, r=8, p=1, dklen=32, maxmem=64*1024**2)


def persist(code, mode):
    require(mode in ('pin','password') and code.decode().isprintable())
    require(re.fullmatch(rb'[0-9]{8,12}',code) if mode=='pin' else 14 <= len(code) <= 120)
    salt = secrets.token_bytes(16)
    record = dict(mode=mode,salt=salt.hex(),value=encode(code,salt).hex())
    with tempfile.NamedTemporaryFile(mode='w',dir=BASE,delete=False) as tmp:
        json.dump(record,tmp)
        tmp.flush()
        os.fsync(tmp)
    os.replace(tmp.name, LOCK)
    fd=os.open(BASE,os.O_RDONLY|os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def set_lock(login, code, mode):
    guard()
    require(login != code and b'\n' not in login and b'\0' not in login)
    require(sp.run(['/usr/lib/nura/pam-check','nura','nura-login'],input=login+b'\n',
                   stdout=sp.DEVNULL, stderr=sp.DEVNULL,timeout=20).returncode==0)
    persist(code,mode)


def verify(code):
    guard()
    s=LOCK.lstat()
    require(stat.S_ISREG(s.st_mode) and s.st_uid==0 and
            stat.S_IMODE(s.st_mode)==0o600 and s.st_size<512)
    rec=json.loads(LOCK.read_bytes())
    require(rec['mode'] in ('pin','password') and 1<=len(code)<=120)
    require(hmac.compare_digest(encode(code,bytes.fromhex(rec['salt'])), bytes.fromhex(rec['value'])))


if __name__=='__main__':
    try:
        require(sys.argv[1:]==['verify'] and os.environ.get('PAM_TYPE')=='auth'
                and os.environ.get('PAM_SERVICE')=='nura-lock' and os.environ.get('PAM_USER')=='nura')
        verify(sys.stdin.buffer.read(256).removesuffix(b'\0'))
    except Exception:
        sys.exit(1)
