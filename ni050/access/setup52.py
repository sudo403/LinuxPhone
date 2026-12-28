"""Local setup broker API. Run only in an unpublished, encrypted installation."""
import os
from pathlib import Path
import subprocess as sp
from screen52 import guard, require, set_lock


def enroll(user, admin, screen, mode):
    guard()
    # The installer stages pre-created, locked accounts before enabling seats.
    shadow = Path('/etc/shadow')
    require(shadow.stat().st_dev == Path('/var/lib/nura').stat().st_dev)
    records = dict(line.split(':', 2)[:2] for line in shadow.read_text().splitlines())
    require(all(records[acct].startswith(('!','*')) for acct in ('root','nura','nura-admin','nura-dev')))
    require(len({user,admin,screen}) == 3)
    for secret in (user,admin):
        require(14<=len(secret)<=120 and secret.decode().isprintable() and b':' not in secret)
    data = b'nura:'+user+b'\nnura-admin:'+admin+b'\n'
    try:
        sp.run(['/usr/bin/chpasswd','-c','SHA512','-s','100000'], input=data,check=True,
               timeout=90, stdout=sp.DEVNULL,stderr=sp.DEVNULL)
        set_lock(user,screen,mode)
    except Exception:
        for name in ('nura','nura-admin'):
            sp.run(['/usr/bin/passwd','-l',name],check=True,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
        raise
