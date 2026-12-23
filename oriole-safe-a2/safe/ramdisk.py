"""Offline APK v2 verification and deterministic newc output. No target execution."""
import gzip, hashlib, io, os, subprocess, sys, tarfile, tempfile, zlib
from pathlib import Path
from elftools.elf.elffile import ELFFile
from .installer import require, digest

KEY="alpine-devel@lists.alpinelinux.org-616ae350.rsa.pub"
APK="busybox-static-1.37.0-r35.apk"
INDEX="alpine-index.tar.gz"
PINS={KEY:"d11f6b21c61b4274e182eb888883a8ba8acdbf820dcc7a6d82a7d9fc2fd2836d",
      APK:"dccb891593802ade9f50584c5f88f1e7f3899e34bb13b4c5d9c56ee37441b0f8",
      INDEX:"a5de4195ea5fb467a3a5cc2b2756b7367c59698ac59f7eeba0f7d943c5498e9c"}
INIT=Path(__file__).resolve().parents[1]/'profiles/init'

def member(data,name):
    with tarfile.open(fileobj=io.BytesIO(data),mode='r:') as archive:
        obj=archive.getmember(name)
        require(obj.isfile(),'unexpected type')
        return archive.extractfile(obj).read()

def split(raw):
    dec=zlib.decompressobj(31)
    data=dec.decompress(raw)
    require(dec.eof,'broken gzip')
    return data,dec.unused_data

def verify(directory):
    files={}
    for name,pin in PINS.items():
        files[name]=(directory/name).read_bytes()
        require(digest(files[name])==pin,'pin mismatch '+name)
    with tempfile.TemporaryDirectory() as tmp:
        key=Path(tmp)/'key'
        sig=Path(tmp)/'signature'
        key.write_bytes(files[KEY])
        for name in (INDEX,APK):
            first,signed=split(files[name])
            sig.write_bytes(member(first,'.SIGN.RSA.'+KEY))
            body,rest=split(signed)
            subprocess.run(['/usr/bin/openssl','dgst','-sha1','-verify',key,'-signature',sig],
                           input=signed[:len(signed)-len(rest)],check=True,stdout=subprocess.PIPE)
            if name==INDEX:
                require(not rest and b'\nP:busybox-static\nV:1.37.0-r35\nA:aarch64\n' in
                        member(body,'APKINDEX'),'package absent')
            else:
                info=member(body,'.PKGINFO').decode().splitlines()
                require('datahash = '+digest(rest) in info,'payload')
                binary=member(gzip.decompress(rest),'bin/busybox.static')
                elf=ELFFile(io.BytesIO(binary))
                require(elf['e_machine']=='EM_AARCH64' and elf.elfclass==64 and
                        all(p['p_type']!='PT_INTERP' for p in elf.iter_segments()),'ELF')
                return binary

def ramdisk(binary):
    buf=bytearray()
    def pad(n):
        buf.extend(bytes(-len(buf)%n))
    entries=[(s,0o40755,b'',0,0) for s in ('dev','bin','sys','proc')]
    entries.extend([('dev/console',0o20600,b'',5,1),('bin/busybox',0o100755,binary,0,0),
                    ('init',0o100755,INIT.read_bytes(),0,0),('TRAILER!!!',0,b'',0,0)])
    for i,(name,mode,data,major,minor) in enumerate(entries,1):
        attrs=(i,mode,0,0,1,0,len(data),0,0,major,minor,len(name)+1,0)
        buf.extend(('070701'+''.join(f'{v:08x}' for v in attrs)+name+'\0').encode())
        pad(4)
        buf.extend(data)
        pad(4)
    pad(512)
    return gzip.compress(bytes(buf),compresslevel=9,mtime=0)

if __name__=='__main__':
    out=ramdisk(verify(Path(sys.argv[1])))
    with open(sys.argv[2],'xb') as stream:
        stream.write(out)
        stream.flush()
        os.fsync(stream.fileno())
    print(digest(out))
