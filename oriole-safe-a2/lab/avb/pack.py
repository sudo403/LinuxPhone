"""Single-variable RAM boot package. Never modify input images or export signing secrets."""
import hashlib,json,os,struct,subprocess as sp,sys,tempfile
from pathlib import Path
from safe.first_probe import files
from safe.installer import require, digest
P,B,T,OLD,S,F,K=[Path(os.environ[k]) for k in ('P','B','T','OLD','S','F','K')]
AVB='0008bdd99e5fb385dfdc1d94c84e065eed271fc9'
pins={
'boot':'09d6d93bf72c6a29137c4e082bbf106244943c9ba2e209e1f89d693eef9138e8',
'vendor_boot':'231ee5b70b711bc4a56df1820badb256785a68ea1b2557d7499ad414dae252c3',
'dtbo':'b4db0796bf326673bb6dda5a1316931b598ad39e22364be33bb3222dd29ac8c9',
'vbmeta':'c8608164c9ca353fba0cf730289f23b76a4d7076059983398480b639fcd0fe55',
'vbmeta_system':'269987d06ec68053c4e5768c8eaecec90b9d0b8771ef20ff9c06a4b527d5d576',
'vbmeta_vendor':'e9c97ff24157bab9028ed31fe42d2e5af3516dc43af28f6d234f248f5fe729f1'}
def tool(*args,cwd=None):
    return sp.check_output([sys.executable,B/'avb/avbtool.py',*args],cwd=cwd,text=True)
def entry(path):
    return [digest(path.read_bytes()),path.stat().st_size]
def pub(meta):
    auth,aux=struct.unpack_from('>QQ',meta,12)
    off,n=struct.unpack_from('>QQ',meta,64)
    require(meta[:4]==b'AVB0' and off+n<=aux and n==1032,'AVB key')
    return meta[256+auth+off:256+auth+off+n]
def fresh(file,data):
    with file.open('xb') as h:h.write(data)
def run():
    require(T.resolve()==P/'outputs/oriole-no-ufs-avb' and OLD.resolve()==P/'outputs/oriole-no-ufs','output')
    require(sp.check_output(['git','-C',B/'avb','rev-parse','HEAD'],text=True).strip()==AVB,'AOSP revision')
    require(tool('version').strip()=='avbtool 1.4.0','tool')
    require(files(OLD)==14839808,'first probe')
    for name,sha in pins.items():
        require(digest((S/(name+'.img')).read_bytes())==sha,'factory '+name)
    key=B/'private/ram-probe.pem'
    require(key.is_file() and not key.is_symlink() and key.stat().st_mode&0o077==0,'private key')
    boot=(S/'boot.img').read_bytes()
    root=(S/'vbmeta.img').read_bytes()
    require(len(boot)==67108864 and struct.unpack_from('>4sIIQQQ',boot,-64)==(b'AVBf',1,0,16658432,16658432,2368),'factory AVB')
    require(struct.unpack_from('<4I',boot,8)==(16637222,0,0,1584) and boot[1580:1584]==bytes(4),'factory header')
    chain=pub(boot[16658432:])
    require(chain==pub(root),'factory key mismatch')
    fresh(B/'a2-root.avbpubkey',pub(root))
    for name in ('vbmeta','boot','vendor_boot','dtbo'):
        report=tool('info_image','--image',S/(name+'.img'))
        fresh(T/'checks'/('factory-'+name+'.txt'),report.encode())
    with tempfile.TemporaryDirectory(dir=B) as tmp:
        tmp=Path(tmp)
        start=4096+((16637222+4095)//4096)*4096
        require(start==16642048,'start')
        fresh(tmp/'boot.img',boot[:start])
        fresh(tmp/'generic_kernel.img',boot[4096:4096+16637222])
        pos=start
        for target in ('boot','generic_kernel'):
            a,b=struct.unpack_from('>QQ',boot,pos+12)
            size=256+a+b
            require(size==2240 and boot[pos:pos+4]==b'AVB0','GKI certificate')
            cert=tmp/('cert-'+target+'.img')
            fresh(cert,boot[pos:pos+size])
            print('GKI',target,pos,size,digest(cert.read_bytes()))
            report=tool('info_image','--image',cert)
            require('Partition Name:        '+target+'\n' in report,'GKI target')
            report+=tool('verify_image','--image',cert,cwd=tmp)
            fresh(T/'checks'/('gki-'+target+'.txt'),report.encode())
            pos+=size
        require(boot[pos:16658432]==bytes(11904),'GKI padding')
        print('GKI zero fill',16658432-pos)
    # Only use the exact old payload. A new random salt is recorded in vbmeta.
    old=(OLD/'boot.img').read_bytes()
    dest=T/'boot.img'
    fresh(dest,old)
    pem=T/'test-public.pem'
    fresh(pem,sp.check_output(['openssl','pkey','-in',key,'-pubout']))
    tool('extract_public_key','--key',key,'--output',T/'test.avbpubkey')
    test=(T/'test.avbpubkey').read_bytes()
    require(len(test)==1032 and test!=chain,'independent development key')
    print('Test public key AVB blob SHA256',digest(test))
    tool('add_hash_footer','--image',dest,'--partition_size','67108864','--partition_name','boot',
         '--hash_algorithm','sha256','--algorithm','SHA256_RSA4096','--key',key,
         '--rollback_index','1791158400','--rollback_index_location','0','--flags','0')
    data=dest.read_bytes()
    require(data[:len(old)]==old and len(data)==67108864,'boot prefix')
    magic,major,minor,n,vb,vs=struct.unpack_from('>4sIIQQQ',data,-64)
    require((magic,major,minor,n,vb)==(b'AVBf',1,0,len(old),len(old)),'new footer')
    meta=data[vb:vb+vs]
    require(pub(meta)==test and struct.unpack_from('>QII',meta,112)==(1791158400,0,0),'metadata')
    require(not any(data[vb+vs:-64]),'padding')
    print('AVBf 1.0, payload',n,'metadata offset',vb,'metadata length',vs)
    fresh(T/'checks/info_image.txt',tool('info_image','--image',dest).encode())
    print(tool('verify_image','--image',dest,'--key',pem))
    for name in ('vendor_boot.img','ram-overlays.img','gs101-oriole.dtb','kernel.config','Image.lz4',
                 'generic.cpio.lz4','vendor.cpio.lz4','bootconfig'):
        src=OLD/name
        fresh(T/name,src.read_bytes())
        require(entry(src)==entry(T/name),name)
        print(name,*entry(T/name))
    for name,components in [('boot',{'kernel':'Image.lz4','ramdisk':'generic.cpio.lz4'}),
                 ('vendor_boot',{'vendor_ramdisk00':'vendor.cpio.lz4','dtb':'gs101-oriole.dtb','bootconfig':'bootconfig'})]:
        folder=B/('extracted-'+name)
        fresh(T/'checks'/('unpack-'+name+'.txt'),sp.check_output(['unpack_bootimg','--boot_img',T/(name+'.img'),'--out',folder]))
        for f,ref in components.items():
            require((folder/f).read_bytes()==(OLD/ref).read_bytes(),'unpacking '+ref)
    image=sp.check_output(['lz4','-dc',B/'extracted-boot/kernel'])
    require(image==(K/'arch/arm64/boot/Image').read_bytes() and digest(image)=='3b71e1932704c08da127db734eb8545db3318c7631e0bc9c56213b01facc0f66','Image')
    require((T/'kernel.config').read_bytes()==(K/'.config').read_bytes(),'kernel config')
    print('Image',digest(image),len(image))
    manifest={k:entry(T/k) for k in ('boot.img','ram-overlays.img','vendor_boot.img')}
    fresh(T/'images.json',(json.dumps(manifest,indent=2)+'\n').encode())
    print('Full first boot.img is a byte-identical prefix',digest(old),len(old))
if __name__=='__main__':run()
