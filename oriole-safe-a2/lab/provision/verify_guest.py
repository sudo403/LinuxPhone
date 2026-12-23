from pathlib import Path
import hashlib,os,subprocess,json,gzip,io,tarfile,zlib,base64,sys
sys.path.insert(0,'../fork')
from safe.ramdisk import split,member,verify
P=Path(os.environ['P'])
key='alpine-devel@lists.alpinelinux.org-616ae350.rsa.pub'
d=json.load(open('pkgs.json'))
for k in ['linux-virt','apk-tools-static']:
 m=d[k][0]
 p=Path(k+'-'+m['V']+'.apk')
 data=p.read_bytes()
 assert len(data)==int(m['S'])
 sig,body=split(data)
 ctrl,raw=split(body)
 signed=body[:-len(raw)]
 assert m['C']=='Q1'+base64.b64encode(hashlib.sha1(signed).digest()).decode()
 Path('guest.sig').write_bytes(member(sig,'.SIGN.RSA.'+key))
 subprocess.run(['openssl','dgst','-sha1','-verify',P/'pmbootstrap/pmb/data/keys'/key,'-signature','guest.sig'],input=signed,check=True)
 assert b'datahash = '+hashlib.sha256(raw).hexdigest().encode() in member(ctrl,'.PKGINFO')
 tar=gzip.decompress(raw)
 if k=='linux-virt':
    img=member(tar,'boot/vmlinuz-virt')
    print(img[:8],len(img))
    Path('guest/Image').write_bytes(gzip.decompress(img) if img.startswith(b'\x1f\x8b') else img)
    pref='lib/modules/7.3.10-0-virt/'
    dep=dict(l.split(':',1) for l in member(tar,pref+'modules.dep').decode().splitlines())
    installed=[]
    def load(x):
        if x in installed:return
        for a in dep[x].split(): load(a)
        out='guest/initrd/'+Path(x).stem
        Path(out).write_bytes(gzip.decompress(member(tar,pref+x)))
        installed.append(x)
    for m in ['virtio_blk','ext4']:
        load(next(x for x in dep if x.endswith('/'+m+'.ko.gz')))
    print(installed)
    Path('guest/initrd/modules').write_text('\n'.join(Path(x).stem for x in installed)+'\n')
 else:
    Path('guest/initrd/bin/apk').write_bytes(member(tar,'sbin/apk.static'))
Path('guest/initrd/bin/busybox').write_bytes(verify(P/'diagnostic-inputs'))
import struct
z=Path('guest/Image').read_bytes()
assert z[4:8]==b'zimg' and z[24:28]==b'gzip'
offset,n=struct.unpack_from('<II',z,8)
vm=zlib.decompress(z[offset:offset+n],31)
assert vm[56:60]==b'ARM\x64'
Path('guest/vm-kernel').write_bytes(vm)
