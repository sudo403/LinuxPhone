import json,hashlib,re,subprocess,sys,concurrent.futures,os
from pathlib import Path
def fetch(m):
 dest=Path(m['path'])
 assert re.fullmatch('repo/(main|systemd|testing|nura|community)/aarch64/[A-Za-z0-9._+~-]+.apk',str(dest))
 assert m['url'].startswith(('https://dl-cdn.alpinelinux.org/alpine/edge/','https://mirror.nura.eco/postmarketos/'))
 tmp=dest.with_suffix('.download')
 if dest.is_file() and dest.stat().st_size==m['size']:return True
 p=subprocess.run(['curl','-fsSL','--proto','=https','--max-time','180','--retry','2','--retry-delay','1','--connect-timeout','15','-o',tmp,m['url']],stderr=subprocess.PIPE,text=True)
 if p.returncode or tmp.stat().st_size!=m['size']:
    print('FAILED',dest,p.stderr[-125:],flush=True)
    return False
 os.replace(tmp,dest)
 return True
data=json.load(open("../fork/lab/provision/rootfs.lock"))
with concurrent.futures.ThreadPoolExecutor(max_workers=7) as pool:
 results=list(pool.map(fetch,data))
print('received',sum(results),'of',len(data))
sys.exit(not all(results))
