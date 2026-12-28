"""Private non-bootable initramfs fragments. No init, credentials or DT overrides."""
import hashlib
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
from profiles import build, check_hcd

def bundle(squash, dest):
    if dest.exists() or dest.is_symlink():
        raise ValueError('new private output required')
    os.umask(0o077)
    with tempfile.TemporaryDirectory(dir=dest.parent) as directory:
        tmp=Path(directory)
        build(squash,tmp/'profiles')
        output=tmp/'rd'
        output.mkdir()
        for kind in ('bt','wlan'):
            src=tmp/'profiles'/kind/'usr/lib/firmware'
            root=tmp/kind
            fw=root/'lib/firmware'
            fw.mkdir(parents=True)
            for f in src.rglob('*'):
                if not f.is_file():continue
                target=fw/f.relative_to(src)
                target.parent.mkdir(exist_ok=True)
                target.write_bytes(f.read_bytes())
            paths=sorted(str(p.relative_to(root)) for p in root.rglob('*'))
            buf=sp.check_output(['cpio','-o','--quiet','--reproducible','-H','newc'],cwd=root,
                                input=('\n'.join(paths)+'\n').encode())
            names=sp.check_output(['cpio','-it','--quiet'],input=buf).decode().splitlines()
            if names!=paths or len(list(fw.rglob('*.hcd')))!=(kind=='bt'):
                raise ValueError('initramfs content')
            for path in paths:
                if not (root/path).is_file():continue
                payload=sp.check_output(['cpio','--quiet','-i','--to-stdout',path],input=buf)
                if payload!=(root/path).read_bytes():raise ValueError('round trip')
                if kind=='bt':check_hcd(payload)
            (output/(kind+'.cpio')).write_bytes(buf)
            print(kind,'PASS',len(buf),hashlib.sha256(buf).hexdigest())
        output.rename(dest)

if __name__=='__main__':
    bundle(*map(Path,sys.argv[1:]))
