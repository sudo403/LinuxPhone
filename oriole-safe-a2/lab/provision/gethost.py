import tarfile,json,subprocess,concurrent.futures,hashlib,os
from pathlib import Path
def fetch(pair):
 n,v=pair
 if not n or not v:raise ValueError()
 for repo in ['main','community']:
    if (n,v) in sources[repo]:
        fn=n+'-'+v+'.apk'
        assert '/' not in fn
        path=Path('hostrepo')/repo/'x86_64'/fn
        if not path.exists():
            subprocess.run(['curl','-fsSL','--max-time','120','--retry','2','--proto','=https','https://dl-cdn.alpinelinux.org/alpine/v3.24/'+repo+'/x86_64/'+fn,'-o',path],check=True)
        return
 raise ValueError(pair)
sources={}
for repo in ['main','community']:
 s=subprocess.check_output(['bsdtar','-xOf',f'hostrepo/{repo}/x86_64/APKINDEX.tar.gz','APKINDEX']).decode()
 entries=[dict(line.split(':',1) for line in entry.splitlines() if ':' in line) for entry in s.strip().split('\n\n')]
 sources[repo]={(e['P'],e['V']):e for e in entries}
import re
ls=re.findall(r'Installing (\S+) \((\S+)\)',open('hostsolve.log').read())
print('host packages',len(ls))
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
 list(pool.map(fetch,ls))
