from pathlib import Path
import sys,os,gzip,hashlib,subprocess
sys.path.insert(0,'../fork')
from safe.ramdisk import split,member,verify
from base64 import b64encode
P=Path(os.environ['P'])
verify(P/'diagnostic-inputs')
name='alpine-devel@lists.alpinelinux.org-616ae350.rsa.pub'
sig,rest=split(Path('dm.apk').read_bytes())
ctrl,data=split(rest)
signed=rest[:-len(data)]
Path('dm.sig').write_bytes(member(sig,'.SIGN.RSA.'+name))
subprocess.run(['openssl','dgst','-sha1','-verify',P/'diagnostic-inputs'/name,'-signature','dm.sig'],input=signed,check=True)
s=member(gzip.decompress(split(P.joinpath("diagnostic-inputs/alpine-index.tar.gz").read_bytes())[1]),'APKINDEX')
assert b'C:Q1'+b64encode(hashlib.sha1(signed).digest())+b'\nP:device-mapper-static\nV:2.03.35-r3\n' in s
assert b'datahash = '+hashlib.sha256(data).hexdigest().encode() in member(ctrl,'.PKGINFO')
Path('dmsetup.static').write_bytes(member(gzip.decompress(data),'usr/sbin/dmsetup.static'))
print(hashlib.sha256(Path('dmsetup.static').read_bytes()).hexdigest())
