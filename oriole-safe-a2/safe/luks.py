"""New regular files only. No mapper, mounts, phone paths or in-place key changes."""
import os
import subprocess
import stat
import json
import shutil
from pathlib import Path
from .installer import Stop,require
from .journal import sync_dir

def create(directory,size,primary,recovery):
    require(type(size) is int and size>=32<<20 and size%4096==0,'invalid volume size')
    require(all(isinstance(k,bytes) and 20<=len(k)<=512 for k in (primary,recovery))
            and primary!=recovery,'two independent credentials required')
    directory=Path(directory)
    require(shutil.disk_usage(directory.parent).free>=size+(64<<20),'space')
    directory.mkdir(mode=0o700)
    sync_dir(directory.parent)
    pending=directory/'volume.incomplete'
    dest=directory/'volume.luks2'
    with os.fdopen(os.open(pending,os.O_RDWR|os.O_EXCL|os.O_CREAT|os.O_NOFOLLOW,0o600),'r+b') as f:
        fd=f.fileno()
        require(stat.S_ISREG(os.fstat(fd).st_mode),'regular file required')
        os.posix_fallocate(fd,0,size)
        name=f'/proc/self/fd/{fd}'
        def run(*args,secret=b'',fds=()):
            r=subprocess.run(['/usr/bin/cryptsetup',*args],input=secret,capture_output=True,
                pass_fds=(fd,*fds),timeout=90,env={'PATH':'/usr/bin','LC_ALL':'C'})
            require(r.returncode==0,'cryptsetup failed, incomplete volume')
            return r.stdout
        kdf=['--pbkdf','argon2id','--pbkdf-memory','131072','--iter-time','2000']
        run('luksFormat','--type','luks2','--batch-mode',*kdf,'--key-file','-',name,secret=primary)
        r,w=os.pipe()
        try:
            os.write(w,recovery)
        finally:
            os.close(w)
        try:
            run('luksAddKey',*kdf,'--key-file','-','--new-keyfile',f'/proc/self/fd/{r}',name,
                secret=primary,fds=(r,))
        finally:
            os.close(r)
        meta=json.loads(run('luksDump','--dump-json-metadata',name))
        slots=meta['keyslots']
        require(set(slots)=={'0','1'} and all(s['kdf']['type']=='argon2id' for s in slots.values()),
                'keyslot verification')
        for slot,key in enumerate((primary,recovery)):
            run('open','--test-passphrase','--key-slot',str(slot),'--key-file','-',name,secret=key)
        os.fsync(fd)
        require(os.path.samestat(os.fstat(fd),pending.lstat()),'file replaced')
        os.link(pending,dest,follow_symlinks=False)
        sync_dir(directory)
        pending.unlink()
        sync_dir(directory)
    return dest
