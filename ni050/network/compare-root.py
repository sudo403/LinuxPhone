"""Read-only NI-05 SquashFS comparison. Stream contents without extracting a tree."""
import hashlib
from pathlib import Path
import subprocess as sp
import sys

EXPECTED={'initial.sqfs':'8a5ac40221639e8ce9efe02337ed512eb010b0f71fadf6f8a9244beedd7ed32a',
          'nura.sqfs':'b104c37c63e6198a6488bb1b1ed914ee06bde40a992d0c8d0121a0518cd832a2'}
SCRIPT='usr/local/sbin/nura-usb'


def sha(path):
    if not path.is_file() or path.is_symlink():raise ValueError('expected regular file')
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def compare(p):
    work=p/'work/ni050'
    host=p/'work/live/hostdb'
    cmd=[host/'lib/ld-musl-x86_64.so.1','--library-path',f'{host}/lib:{host}/usr/lib',
         host/'usr/bin/unsquashfs','-p','2']
    versions=[]
    for image,expected in EXPECTED.items():
        sqfs=work/image
        if sha(sqfs)!=expected:raise ValueError('unrecognized root')
        metadata=sp.check_output([*cmd,'-lln',sqfs]).decode().splitlines()
        entries=[]
        for row in metadata:
            if not row.startswith('-'):continue
            _,_,size,_,_,path=row.split(None,5)
            if not path.startswith('squashfs-root/'):raise ValueError('listing syntax')
            entries.append((path.removeprefix('squashfs-root/'),int(size)))
        files={}
        for start in range(0,len(entries),512):
            batch=entries[start:start+512]
            # -cat emits regular files in argument order. Verify byte counts
            # and the embedded script against its independent source hash.
            with sp.Popen([*cmd,'-cat','-no-wildcards',sqfs,*[name for name,_ in batch]],stdout=sp.PIPE) as proc:
                for name,size in batch:
                    if name in files:raise ValueError('duplicate path')
                    digest=hashlib.sha256()
                    while size:
                        chunk=proc.stdout.read(min(size,1048576))
                        if not chunk:raise ValueError('short data at '+name)
                        digest.update(chunk)
                        size-=len(chunk)
                    files[name]=digest.hexdigest()
                if proc.stdout.read(1) or proc.wait():raise ValueError('invalid data length or extraction failure')
        versions.append((metadata,files))
    (ma,a),(mb,b)=versions
    def expected(name):
        return name in (SCRIPT,'opt/ni05-mesa') or name.startswith('opt/ni05-mesa/')

    def retained(lines):
        return [line for line in lines if not expected(
            line.partition(' squashfs-root/')[2].split(' -> ',1)[0])]

    changed=sorted(name for name in a.keys()|b.keys() if a.get(name)!=b.get(name))
    unexpected=[name for name in changed if not expected(name)]
    if unexpected or SCRIPT not in changed:raise ValueError(('unexpected changes',unexpected[:10]))
    if retained(ma)!=retained(mb):
        raise ValueError(('metadata outside scope',sorted(set(retained(ma))^set(retained(mb)))[:8]))
    source=Path(__file__).resolve().parents[2]/'oriole-safe-a2/lab/interactive/host03/overlay'/SCRIPT
    if b[SCRIPT]!=sha(source):raise ValueError('embedded Nura script differs')
    print('PASS compared',len(a),len(b),'regular files and',len(ma),len(mb),'listing lines')
    for name in changed:print(name,a.get(name,'absent'),b.get(name,'absent'))


if __name__=='__main__':compare(Path(sys.argv[1]).resolve())
