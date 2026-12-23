"""Encrypted host-side capture. No restore command; no interactive terminal."""
import hashlib
import os
import re
import shutil
import stat
import subprocess
from pathlib import Path
from cryptography.fernet import Fernet
from .installer import require, encode, Stop
from .journal import sync_dir

NAMES=('efs','efs_backup','modem_userdata','persist','mfg_data')
CHUNK=1<<20

class SSHSource:
    """Explicitly enrolled lab host with pinned key and a read-only sudo policy."""
    def __init__(self,host,known_hosts):
        require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.-]{0,120}',host),'host')
        key=Path(known_hosts).resolve(strict=True)
        require(re.fullmatch(r'/[a-zA-Z0-9._/-]+',str(key)) and
                key.is_file() and not key.stat().st_mode&0o022,'unsafe host key file')
        self.args=['/usr/bin/ssh','-F','/dev/null','-T','-oBatchMode=yes','-oIdentitiesOnly=yes',
                   '-oClearAllForwardings=yes','-oStrictHostKeyChecking=yes','-oUpdateHostKeys=no',
                   '-oGlobalKnownHostsFile=/dev/null','-oUserKnownHostsFile='+str(key),
                   '-oConnectTimeout=5','-oServerAliveInterval=5','-oServerAliveCountMax=1',
                   'oriole-read@'+host]

    def _read(self,name,operation):
        require(name in NAMES,'partition not allowed')
        path='/dev/disk/by-partlabel/'+name
        cmd={'size':['blockdev','--getsize64',path],
             'checksum':['sha256sum',path]}
        args=cmd[operation] if operation in cmd else ['dd','if='+path,'bs=1048576',
            'skip='+str(operation),'count=1','iflag=fullblock','status=none']
        try:
            r=subprocess.run(self.args+['sudo','-n',*args],stdin=subprocess.DEVNULL,
                             capture_output=True,timeout=45,check=False)
        except (OSError,subprocess.TimeoutExpired):
            raise Stop('backup transport failed') from None
        require(not r.returncode and not r.stderr,'remote read failure')
        return r.stdout

    def size(self,name):
        b=self._read(name,'size')
        require(re.fullmatch(rb'[1-9][0-9]{0,11}\n',b),'unknown size')
        return int(b)

    def checksum(self,name):
        raw=self._read(name,'checksum')
        path=('/dev/disk/by-partlabel/'+name).encode()
        require(re.fullmatch(rb'[a-f0-9]{64}  '+re.escape(path)+rb'\n',raw),'unknown source digest')
        return raw[:64].decode()

    def read(self,name,index):
        require(type(index) is int and index>=0,'offset')
        return self._read(name,index)

def put(path,data):
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),'wb') as f:
        require(f.write(data)==len(data),'short local write')
        f.flush()
        os.fsync(f.fileno())

def verify(directory,key):
    import json
    vault=Fernet(key)
    manifest=json.loads(vault.decrypt((directory/'manifest.fernet').read_bytes()))
    require(set(manifest)==set(NAMES),'incomplete backup')
    for name,entry in manifest.items():
        h=hashlib.sha256()
        size=0
        for i in range((entry['size']+CHUNK-1)//CHUNK):
            b=vault.decrypt((directory/f'{name}.{i}').read_bytes())
            h.update(b)
            size+=len(b)
        require(size==entry['size'] and h.hexdigest()==entry['sha256'],'copy mismatch')
    return True

def capture(source,directory,key):
    """Destination must be new. Keep key off this disk. No plaintext temporary files."""
    vault=Fernet(key)
    target=Path(directory)
    sizes={p:source.size(p) for p in NAMES}
    require(all(type(n) is int and 0<n<=16<<30 for n in sizes.values()),'invalid partition size')
    require(shutil.disk_usage(target.parent).free>=sum(sizes.values())*2+(16<<20),'disk space')
    target.mkdir(mode=0o700)
    sync_dir(target.parent)
    manifest={}
    for name,n in sizes.items():
        source_hash=source.checksum(name)
        for attempt in range(2):
            require(source.size(name)==n,'source resized')
            h=hashlib.sha256()
            for i,offset in enumerate(range(0,n,CHUNK)):
                b=source.read(name,i)
                require(len(b)==min(n-offset,CHUNK),'short or overlong read')
                h.update(b)
                if attempt==0:
                    path=target/f'{name}.{i}'
                    put(path,vault.encrypt(b))
                    require(vault.decrypt(path.read_bytes())==b,'disk readback')
            require(source.size(name)==n,'source changed')
            require(h.hexdigest()==source_hash,'source digest mismatch')
            if not attempt:
                manifest[name]={'size':n,'sha256':h.hexdigest()}
            else:
                require(manifest[name]['sha256']==h.hexdigest(),'source changed')
    for name,n in sizes.items():
        require(source.size(name)==n and source.checksum(name)==manifest[name]['sha256'],'source drift')
    sync_dir(target)
    put(target/'manifest.fernet',vault.encrypt(encode(manifest)))
    sync_dir(target)
    return verify(target,key)
