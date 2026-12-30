"""Fetch signed release artifacts. Neither execute package scripts nor use system apk keys."""
from pathlib import Path
import json, hashlib, subprocess as sp, concurrent.futures, re, os, fcntl
w=Path(__file__).resolve().parents[2]
p=w.parents[1]
lock=os.open(p,os.O_RDONLY)
fcntl.flock(lock,fcntl.LOCK_SH|fcntl.LOCK_NB)
os.umask(0o077)
repo=p/'work/dependencies/oriole-packages'
sha='05a2de8f19cbdf4a5248060e27e6e8efe3a639c0'
base='https://raw.githubusercontent.com/Rocho-EL-Locho/oriole-packages/'+sha+'/'
apk=p/'work/build2/host/apk'
out=p/'outputs/oriole-interactive-06.0/reference'
out.mkdir(exist_ok=True)
def fetch(name,path,expected=None):
    path.parent.mkdir(exist_ok=True,parents=True)
    if not path.exists():
        tmp=path.with_suffix(path.suffix+'.tmp'+str(os.getpid()))
        sp.run(['curl','--fail','--silent','--show-error','--retry-all-errors','--retry','3','--connect-timeout','12','--max-time','180',base+name,'-o',tmp],check=True)
        tmp.replace(path)
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    if expected and expected!=digest:
        raise ValueError(name)
    if path.parent.name=='aarch64':
        sp.run([apk,'--keys-dir',repo/'keys','verify',path],check=True)
    return digest
key='oriole-packages-8055f15a.rsa.pub'
fetch(key,repo/'keys'/key,'96f7427de11a42afb0178761b4493ca911e256f52464e5f1fb4611175d02dd50')
index=repo/'aarch64/APKINDEX.tar.gz'
fetch('aarch64/'+index.name,index,'d4cd0300cc0fbf6dedbb93f6dcd16fe53be4bca8877f664462d4dee12e0c46fa')
data=sp.check_output(['tar','-Oxzf',index,'APKINDEX'],text=True)
def pkg(record):
    d=dict(line.split(':',1) for line in record.splitlines() if ':' in line)
    name=d['P']+'-'+d['V']+'.apk'
    if not re.fullmatch('[a-zA-Z0-9_.+-]+',name):
        raise ValueError(name)
    f=index.parent/name
    digest=fetch('aarch64/'+name,f)
    if f.stat().st_size!=int(d['S']):
        raise ValueError(name)
    return name,dict(sha256=digest,license=d.get('L'),depends=d.get('D','').split(),size=f.stat().st_size)
with concurrent.futures.ThreadPoolExecutor(4) as pool:
    packages=dict(pool.map(pkg,[x for x in data.strip().split('\n\n') if re.search(r'^P:(oriole-|device-google-oriole|linux-postmarketos-gs101|plasma-mobile-back-gesture|libcamera|pipewire-spa-libcamera|networkmanager$|mesa$|ffmpeg$|gst-plugins-base$)',x,re.M)]))
(out/'packages.json').write_text(json.dumps(dict(commit=sha,packages=packages),sort_keys=True,indent=2)+'\n')
print(len(packages),'verified packages')
