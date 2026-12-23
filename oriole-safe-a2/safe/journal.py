"""Single-use journal. Never replay an intent, even after a clean interruption."""
import json, os, shutil, stat
from pathlib import Path
from .installer import require, Stop, digest, encode

def sync_dir(path):
    fd=os.open(path,os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)

class Journal:
    def __init__(self,path):
        self.path=Path(path)
        require(shutil.disk_usage(self.path.parent).free>=1<<20,'insufficient journal space')
        try:
            self.path.mkdir(mode=0o700)
        except FileExistsError:
            raise Stop('existing session: independent inspection required') from None
        sync_dir(self.path.parent)
        self.previous='0'*64
        self.seq=0

    def append(self,event,step):
        entry=[self.seq,self.previous,event,step]
        checksum=digest(encode(entry))
        data=encode(entry+[checksum])+b'\n'
        target=self.path/f'{self.seq:06}.json'
        fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'wb') as stream:
            require(stream.write(data)==len(data),'short journal write')
            stream.flush()
            os.fsync(fd)
        sync_dir(self.path)
        self.previous=checksum
        self.seq+=1

    @staticmethod
    def audit(path):
        prev='0'*64
        events=[]
        for i,p in enumerate(sorted(Path(path).iterdir())):
            require(p.name==f'{i:06}.json' and stat.S_ISREG(p.lstat().st_mode),'journal layout')
            raw=p.read_bytes()
            try:
                num,parent,event,step,checksum=json.loads(raw)
            except (ValueError,TypeError):
                raise Stop('corrupt journal') from None
            expected=[i,prev,event,step]
            require(checksum==digest(encode(expected)) and raw==encode(expected+[checksum])+b'\n',
                    'journal integrity')
            prev=checksum
            events.append((event,step))
        require(events and events[0][0]=='begin' and events[-1][0] in ('inhibited','staged'),
                'incomplete session: inspect before any further action')
        return events
