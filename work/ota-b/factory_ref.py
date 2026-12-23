import sys,io,zipfile,hashlib,json,subprocess
from pathlib import Path
sys.path.insert(0,'../fork')
from safe.compare import Factory,PARTS
spec=json.loads((PARTS/'manifest/factory.json').read_text())
f=Factory(Path('/home/diezel/Projects/pixel6-linux/recovery')/spec['factory_zip']['name'],spec)
print('Factory + inner SHA256 verified')
fs=f.image('system.img')
def read(name):
 return fs.read(fs.lookup('/system/'+name))
for name in ('build.prop','etc/build.prop'):
 try:
  data=read(name).decode().splitlines()
 except FileNotFoundError:continue
 for row in data:
  if row.split('=')[0] in ('ro.build.fingerprint','ro.build.date.utc','ro.build.version.security_patch','ro.build.id','ro.build.version.incremental','ro.build.tags','ro.system.build.fingerprint','ro.system.build.date.utc'):print(row)
z=zipfile.ZipFile(io.BytesIO(read('etc/security/otacerts.zip')))
for i,n in enumerate(z.namelist()):
 b=z.read(n)
 Path('trusted'+str(i)+'.pem').write_bytes(b)
 print('A2 cert',i,n,subprocess.check_output(['openssl','x509','-noout','-fingerprint','-sha256'],input=b).decode().strip())
f.close()
