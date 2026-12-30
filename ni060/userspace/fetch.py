"""Resolve exact package files from the signed-index snapshot, then apk verifies before install."""
import concurrent.futures as pool, re, json, subprocess as sp, shutil, sys, fcntl, os
from pathlib import Path
w=Path(__file__).resolve().parents[3]/'user-build'
d=w.parents[2]/'work/build2'
fd=os.open(w.parents[2],os.O_RDONLY)
fcntl.flock(fd,fcntl.LOCK_SH|fcntl.LOCK_NB)
indexes=json.loads((d/'pkgs.json').read_text())
repos={k:'https://dl-cdn.alpinelinux.org/alpine/edge/'+k for k in ['main','community','testing']}
repos.update(nura='https://mirror.nura.eco/postmarketos/main',systemd='https://mirror.nura.eco/postmarketos/extra-repos/systemd/main')
def fetch(pair):
    name,version=pair
    if name.startswith(('oriole-','firmware-google-oriole-','libcamera')): return True
    f=f'{name}-{version}.apk'
    assert re.fullmatch(r'[\w.+~-]+\.apk',f)
    meta=next(m for m in indexes[name] if m['V']==version)
    r=meta['repo']
    sub=Path('repo')/r/'aarch64'/f
    dst=w/sub
    if not dst.exists():
        if (d/sub).is_file():
            shutil.copyfile(d/sub,dst)
        else:
            url=repos[r]+'/aarch64/'+f
            if sp.run(['curl','-fSsL','--proto','=https','--max-time','60','--retry-all-errors','--retry','3',url,'-o',str(dst)+'.part']).returncode:
                print('FAIL',f,flush=True)
                return False
            Path(str(dst)+'.part').replace(dst)
    assert dst.stat().st_size==int(meta['S']), f
    print('ok',f,flush=True)
    return True
items=re.findall(r'Installing (\S+) \((\S+)\)',(w/sys.argv[1]).read_text())
with pool.ThreadPoolExecutor(2) as group:
    assert items and all(list(group.map(fetch,items)))
