"""Use signed, pinned donor components without adding a third-party update feed."""
from pathlib import Path
import concurrent.futures, fcntl, hashlib, json, os, re, subprocess as sp, shutil

w=Path(__file__).resolve().parents[3]
p=w.parents[1]
fd=os.open(p,os.O_RDONLY)
fcntl.flock(fd,fcntl.LOCK_SH|fcntl.LOCK_NB)
os.umask(0o077)
repo=p/'work/dependencies/oriole-packages'
dest=w/'user-build/forks'
dest.mkdir(exist_ok=True)
index=repo/'aarch64/APKINDEX.tar.gz'
key=repo/'keys/oriole-packages-8055f15a.rsa.pub'
sha=lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
if sha(index)!='d4cd0300cc0fbf6dedbb93f6dcd16fe53be4bca8877f664462d4dee12e0c46fa' or sha(key)!='96f7427de11a42afb0178761b4493ca911e256f52464e5f1fb4611175d02dd50':
    raise SystemExit('unexpected donor index/key')
commit='05a2de8f19cbdf4a5248060e27e6e8efe3a639c0'
base='https://raw.githubusercontent.com/Rocho-EL-Locho/oriole-packages/'+commit+'/aarch64/'
wanted=re.compile('^(libnm|networkmanager(-bluetooth|-cli|-systemd|-tui|-wifi|-wwan)?|ffmpeg(-lib[a-z]+)?|pipewire-spa-libcamera|libcamera(-ipa|-tools|-gstreamer|-v4l2)?)$')
records=[dict(line.split(':',1) for line in row.splitlines() if ':' in line) for row in sp.check_output(['tar','-Oxzf',index,'APKINDEX'],text=True).strip().split('\n\n')]
def fetch(r):
    name=r['P']+'-'+r['V']+'.apk'
    path=dest/name
    shared=index.parent/name
    if shared.exists():
        shutil.copyfile(shared,path)
    elif not path.exists():
        tmp=dest/(name+'.part')
        sp.run(['curl','-fsSL','--proto','=https','--retry-all-errors','--retry','3','--connect-timeout','10','--max-time','100',base+name,'-o',tmp],check=True)
        tmp.replace(path)
    if path.stat().st_size!=int(r['S']):
        raise ValueError(name)
    sp.run([p/'work/build2/host/apk','--keys-dir',key.parent,'verify',path],check=True)
    return name,sha(path)
with concurrent.futures.ThreadPoolExecutor(3) as pool:
    result=dict(pool.map(fetch,[r for r in records if wanted.fullmatch(r['P']) and r['P']!='ffmpeg-libs']))
(p/'outputs/oriole-interactive-06.0/userspace/FORKS.json').write_text(json.dumps({'commit':commit,'packages':result},indent=2)+'\n')
