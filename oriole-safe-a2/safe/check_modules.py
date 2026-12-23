"""Check module ABI, signatures, dependency symbols and the packaged file set."""
from pathlib import Path
import io,os,tempfile,subprocess,sys,struct,hashlib
from elftools.elf.elffile import ELFFile
from .installer import require
MAGIC=b'~Module signature appended~\n'
def split(data):
    require(data.endswith(MAGIC),'unsigned module')
    raw=data[:-len(MAGIC)]
    n=struct.unpack('>I',raw[-4:])[0]
    require(0<n<len(raw)-12 and raw[-10]==2,'invalid PKCS7 descriptor')
    return raw[:-12-n],raw[-12-n:-12]

def verify(k, *, diagnostic=False):
    release=(k/'include/config/kernel.release').read_text().strip()
    root=k/'modules-root'
    d=root/'lib/modules'/release
    blobs=sorted(d.rglob('*.ko.zst'))
    expected=len((k/'modules.order').read_text().splitlines())
    if diagnostic:
        require(release=='7.3.10-gs101-a2-diagnostic','not diagnostic')
        require(not (d/'updates').exists(),'external diagnostic modules')
        require(len(blobs)==expected and expected>0,'diagnostic module count')
    else:
        require(len(blobs)==1+expected,'module count')
        require((d/'updates/bcmdhd4389.ko.zst').exists(),'missing BCM4389')
    r=subprocess.run(['depmod','-n','-e','-F',k/'System.map','-b',root,release],
                     stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,check=True)
    require(not r.stderr,'depmod diagnostics')
    cert=k/'certs/signing_key.x509'
    require(cert.read_bytes() in (k/'vmlinux').read_bytes(),'certificate not linked')
    with tempfile.TemporaryDirectory() as t:
        pem=Path(t)/'key.crt'
        payload=Path(t)/'module'
        subprocess.run(['openssl','x509','-inform','DER','-in',cert,'-out',pem],check=True)
        for p in blobs:
            data=subprocess.check_output(['zstd','-qdc',p])
            raw,signature=split(data)
            elf=ELFFile(io.BytesIO(raw))
            require(elf['e_machine']=='EM_AARCH64','wrong architecture')
            tags=elf.get_section_by_name('.modinfo').data().split(b'\0')
            require(any(x.startswith(b'vermagic='+release.encode()+b' ') for x in tags),'vermagic')
            payload.write_bytes(raw)
            r=subprocess.run(['openssl','cms','-verify','-binary','-inform','DER',
                '-content',payload,'-nointern','-certfile',pem,'-CAfile',pem,'-purpose','any'],
                input=signature,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
            require(r.returncode==0,'bad signature '+p.name)
            print(hashlib.sha256(p.read_bytes()).hexdigest(),p.relative_to(d))
    print('verified',len(blobs),'modules for',release,file=sys.stderr)
if __name__=='__main__':
    verify(Path(sys.argv[1]))
