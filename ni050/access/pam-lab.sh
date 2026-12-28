#!/bin/bash
# Entire account database lives in a fresh tmpfs with no host home, bus or devices.
set -euo pipefail
src=$(dirname "$(realpath "$0")")
d=$(mktemp -d)
trap 'unlink "$d/app" && rmdir "$d"' EXIT
gcc -O2 -Wall -Werror "$src/pam-test.c" -lpam -o "$d/app"
bwrap --unshare-all --new-session --die-with-parent --clearenv --uid 0 --gid 0 \
    --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib /lib64 --symlink usr/bin /bin \
    --proc /proc --dev /dev --tmpfs /var --tmpfs /etc --tmpfs /run --tmpfs /tmp \
    --ro-bind "$d/app" /app --ro-bind "$src/nura-screen" /etc/pam.d/nura-screen \
    --setenv PATH /usr/bin python3 -IB - <<'PY'
from pathlib import Path
import os
import secrets
import subprocess as sp
os.umask(0o077)
assert os.getuid() == 0 and not Path('/etc/passwd').exists()
Path('/var/lib/nura/faillock').mkdir(parents=True)
entries={'root':0, 'nura':1000, 'nura-admin':1001, 'nura-dev':1002}
Path('/etc/passwd').write_text(''.join(f'{n}:x:{i}:{i}::/:/bin/sh\n' for n,i in entries.items()))
Path('/etc/shadow').write_text(''.join(f'{n}:!:20000:0:99999:7:::\n' for n in entries))
Path('/etc/group').write_text(''.join(f'{n}:x:{i}:\n' for n,i in entries.items()))
Path('/etc/login.defs').touch()
Path('/etc/nsswitch.conf').write_text('passwd: files\ngroup: files\nshadow: files\n')
def enroll(name,secret):
    sp.run(['chpasswd','-c','YESCRYPT'],input=f'{name}:{secret}\n'.encode(),check=True)
def auth(name,secret,expected):
    result=sp.run(['/app',name],input=(secret+'\n').encode(),timeout=15)
    if result.returncode!=expected: raise RuntimeError((name,result.returncode,expected))

pin=''.join(str(secrets.randbelow(10)) for _ in range(8))
admin=secrets.token_urlsafe(32)
password=secrets.token_urlsafe(24)
enroll('nura',pin)
enroll('nura-admin',admin)
auth('nura',pin,0)
auth('nura-admin',admin,1)
auth('root',admin,1)
assert Path('/etc/shadow').read_text().startswith('root:!:')
enroll('nura',password)
auth('nura',pin,1)
auth('nura',password,0)
print('PASS PAM user PIN changed to password, separate administrator, locked root')
for _ in range(3):auth('nura',pin,1)
auth('nura',password,1)
assert Path('/var/lib/nura/faillock/nura').stat().st_size
print('PASS PAM lockout after three failures across separate processes')
PY
