"""ARM64 QEMU only. All secrets are generated and discarded inside the guest."""
from pathlib import Path
import os
import secrets
import subprocess as sp
import sys
import importlib.util
for name in ('screen52','setup52'):
    spec=importlib.util.spec_from_file_location(name,'/usr/lib/nura/'+name+'.py')
    sys.modules[name]=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sys.modules[name])
from screen52 import BASE, LOCK, require, set_lock
from setup52 import enroll

require(os.geteuid()==0 and 'nura_access52' in Path('/proc/cmdline').read_text().split())
require(Path('/sys/block/vdb/serial').read_text().strip()=='acc52scratch')


def check(role, service, secret, valid=True):
    code=sp.run(['/usr/lib/nura/pam-check', role, 'nura-'+service], input=secret+b'\n',
                stdout=sp.DEVNULL,stderr=sp.DEVNULL,timeout=45).returncode
    if code != (0 if valid else 1):
        raise RuntimeError((role,service,valid,code))


user, admin, password = [secrets.token_urlsafe(24).encode() for _ in range(3)]
pin1, pin2 = [str(secrets.randbelow(9*10**9)+10**9).encode() for _ in range(2)]
enroll(user,admin,pin1,'pin')
check('nura','login',user)
check('nura-admin','admin',admin)
direct=sp.run(['/usr/bin/python3','-IB','/usr/lib/nura/screen52.py','verify'],
              env=dict(PAM_SERVICE='nura-lock',PAM_USER='nura',PAM_TYPE='auth'),input=pin1,
              check=True)
check('nura','lock',pin1)
check('nura','login',pin1,False)
check('nura-admin','admin',user,False)
check('nura-admin','admin',pin1,False)
check('root','admin',admin,False)
check('nura-dev','login',user,False)
print('ACC52 user administrator and lock separate',flush=True)
set_lock(user,pin2,'pin')
check('nura','lock',pin1,False)
check('nura','lock',pin2)
set_lock(user,password,'password')
check('nura','lock',pin2,False)
check('nura','lock',password)
check('nura','login',user)
check('nura-admin','admin',admin)
require(Path('/etc/shadow').stat().st_mode & 0o077 == 0)
require(LOCK.stat().st_mode & 0o077 == 0)
print('ACC52 independent PIN change and password mode',flush=True)
for _ in range(3):
    check('nura','lock',pin1,False)
check('nura','lock',password,False)
for path in ('/etc','/var/lib/nura','/state'):
    sp.run(['umount',path],check=True)
sp.run(['cryptsetup','close','nura-data'],check=True)
sp.run(['cryptsetup','open','--type','luks2','--key-file','/run/testkey','/dev/vdb','nura-data'],check=True)
Path('/run/testkey').unlink()
sp.run(['mount','-t','ext4','-o','nosuid,nodev,noexec','/dev/mapper/nura-data','/state'],check=True)
for src,dst in [('identity','/etc'),('records','/var/lib/nura')]:
    sp.run(['mount','--bind','/state/'+src,dst],check=True)
check('nura','lock',password,False)
require((BASE/'screen-failures/nura').stat().st_size>0)
require(LOCK.stat().st_mode & 0o077 == 0 and b'"password"' in LOCK.read_bytes())
check('nura-admin','admin',admin)
check('nura','login',user)
print('ACC52 LUKS2 reopen persistent settings and lockout',flush=True)
