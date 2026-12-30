"""Fill private reference cache strictly from signed apk indices, never run package scripts."""
import base64
import concurrent.futures
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys

w = Path(__file__).resolve().parents[3]
p = w.parents[1]
b = w / 'ref-build'
o = p / 'outputs/oriole-interactive-06.0'
d = p / 'work/build2'
donor = p / 'work/dependencies/oriole-packages'
lock = os.open(p, os.O_RDONLY)
fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
os.umask(0o077)
os.chdir(b)
sys.path.insert(0, str(w/'src/oriole-safe-a2'))
from safe.ramdisk import member, split
urls = {k:'https://dl-cdn.alpinelinux.org/alpine/edge/'+k for k in ['main','community','testing']}
urls.update(fresh=urls['main'],nura='https://mirror.nura.eco/postmarketos/main',
            systemd='https://mirror.nura.eco/postmarketos/extra-repos/systemd/main',
            donor='https://raw.githubusercontent.com/Rocho-EL-Locho/oriole-packages/05a2de8f19cbdf4a5248060e27e6e8efe3a639c0')
def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()
def verify(f):
    sp.run([d/'host/apk','--keys-dir',b/'keys','verify',f],check=True,stdout=sp.DEVNULL)

if sha(Path('repo/donor/aarch64/APKINDEX.tar.gz')) != 'd4cd0300cc0fbf6dedbb93f6dcd16fe53be4bca8877f664462d4dee12e0c46fa':
    sys.exit('donor index mismatch')
if sha(Path('keys/oriole-packages-8055f15a.rsa.pub')) != '96f7427de11a42afb0178761b4493ca911e256f52464e5f1fb4611175d02dd50':
    sys.exit('donor key mismatch')
indices = {}
for r in ('donor','nura','systemd','main','community','testing','fresh'):
    index = Path('repo')/r/'aarch64/APKINDEX.tar.gz'
    verify(index)
    raw = sp.check_output(['tar','-Oxzf',index,'APKINDEX'],text=True)
    for record in raw.strip().split('\n\n'):
        m=dict(x.split(':',1) for x in record.splitlines() if ':' in x)
        indices.setdefault((m['P'],m['V']), (r,int(m['S']),m['C']))
def fetch(pair):
    name, version = pair
    filename = f'{name}-{version}.apk'
    if not re.fullmatch(r'[\w.+~-]+\.apk',filename):
        raise ValueError(filename)
    if name.startswith('firmware-google-oriole-') or name.endswith('-android') and name.startswith('oriole-'):
        dst = o / 'userspace/repo/aarch64' / filename
        origin = 'local-A2'
    else:
        origin,size,checksum = indices[pair]
        sub = Path('repo')/origin/'aarch64'/filename
        dst = b / sub
        if origin=='donor':
            cache = [donor/'aarch64'/filename,w/'user-build/forks'/filename]
        else:
            cache = [d/sub,w/'user-build'/sub,p/'work/ni052'/sub]
        for f in cache:
            if not dst.exists() and f.is_file() and f.stat().st_size == size:
                shutil.copyfile(f,dst)
        if not dst.exists():
            tmp = Path(str(dst)+'.part')
            print('get',origin,filename,flush=True)
            sp.run(['curl','-fsSL','--proto','=https','--max-time','100','--connect-timeout','10',
                    '--retry-all-errors','--retry','2',urls[origin]+'/aarch64/'+filename,'-o',tmp],check=True)
            tmp.replace(dst)
        if dst.stat().st_size != size:
            raise ValueError(filename)
        # apk v2 signs the repository index. pmOS packages have per-builder
        # keys. Check their indexed control section, then its SHA256 payload.
        _,rest = split(dst.read_bytes())
        ctrl,data = split(rest)
        q1 = 'Q1'+base64.b64encode(hashlib.sha1(rest[:-len(data)]).digest()).decode()
        expected = 'datahash = '+hashlib.sha256(data).hexdigest()
        if q1 != checksum or expected not in member(ctrl,'.PKGINFO').decode().splitlines():
            raise ValueError('index integrity: '+filename)
    if origin not in ('nura', 'systemd'):
        verify(dst)
    return filename, {'sha256':sha(dst),'source':origin}
pairs = re.findall(r'(?:Installing|Upgrading|Downgrading) (\S+) \((?:\S+ -> )?(\S+)\)',Path('solve.log').read_text().replace('@fresh','').replace('@private',''))
if not pairs or len(pairs)!=len(Path('solve.log').read_text().splitlines())-3 or set(re.findall(r'Purging (\S+)', Path('solve.log').read_text())) != {'power-profiles-daemon', 'power-profiles-daemon-systemd'}:
    sys.exit('unexpected apk solver output')
with concurrent.futures.ThreadPoolExecutor(4) as pool:
    results = dict(pool.map(fetch, pairs))
(o/'reference/transaction.json').write_text(json.dumps(results,sort_keys=True,indent=2)+'\n')
print('PASS',len(results),'packages')
