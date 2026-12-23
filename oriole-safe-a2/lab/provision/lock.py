import hashlib,base64,os,re,subprocess,json,zlib,concurrent.futures
from pathlib import Path
def hashfile(path):
 with open(path,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def lock(m):
 p=Path(m['path'])
 assert p.stat().st_size==m['size']
 dec=zlib.decompressobj(31)
 with p.open('rb') as f:
    data=f.read(262144)
 dec.decompress(data)
 assert dec.eof
 ctrl=dec.unused_data
 dec=zlib.decompressobj(31);dec.decompress(ctrl)
 assert dec.eof
 assert 'Q1'+base64.b64encode(hashlib.sha1(ctrl[:len(ctrl)-len(dec.unused_data)]).digest()).decode()==m['checksum'],p
 return {**m,'sha256':hashfile(p)}
with concurrent.futures.ThreadPoolExecutor(4) as pool:locked=list(pool.map(lock,json.load(open('plan.json'))))
Path('rootfs.lock').write_text(json.dumps(locked,sort_keys=True,indent=1)+'\n')
print(len(locked),sum(e['size'] for e in locked))
