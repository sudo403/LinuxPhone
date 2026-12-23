"""Make scratch candidates from the pinned AVB RAM probe. No device interface."""
import gzip,json,os,re,struct,subprocess as sp,sys
from pathlib import Path
from safe.installer import require,digest
from safe.first_probe import files,NAMES
from safe.lab_images import cpio
from safe.build_kernel import NDK
F,B,K,T,X=[Path(os.environ[k]) for k in ('F','B','K','T','X')]
def run(*args,data=None):
    return sp.check_output(args,input=data)
def put(file,data):
    with file.open('xb') as h:h.write(data)
def item(file):return [digest(file.read_bytes()),file.stat().st_size]
def extract(data,name):
    return run('cpio','--quiet','-i','--to-stdout',name,data=data)
def lz(data):return run('lz4','-qdc',data=data)
def avb(*args):return run(sys.executable,B/'avb/avbtool.py',*args)
require(files(T,avb_probe=True)==67108864,'source probe')
require(run('git','-C',B/'avb','rev-parse','HEAD').strip()==b'0008bdd99e5fb385dfdc1d94c84e065eed271fc9','AOSP rev')
require(avb('version').strip()==b'avbtool 1.4.0','AOSP version')
key=B/'private/ram-probe.pem'
require(not key.is_symlink() and key.is_file() and not key.stat().st_mode&0o077,'key')
require(item(T/'test.avbpubkey')[0]=='8f6b3babe486297b9892d55aea258542df8ebfcbd8c5e028c9c5c60026fb60f7','key pin')
require(run('openssl','pkey','-in',key,'-pubout')==(T/'test-public.pem').read_bytes(),'same key')
src=(T/'boot.img').read_bytes()
require(struct.unpack_from('<4I',src,8)==(13861099,969706,0,1584) and src[1580:1584]==bytes(4),'boot')
pos=13869056
require(src[pos:pos+969706]==(T/'generic.cpio.lz4').read_bytes(),'old generic')
vendor=(T/'vendor.cpio.lz4').read_bytes()
require((T/'vendor_boot.img').read_bytes()[4096:4096+len(vendor)]==vendor and len(vendor)==292,'vendor')
proof=extract(lz(vendor),'first.vendor')
require(proof==extract(lz(src[pos:pos+969706]),'first.expected') and re.fullmatch(b'[0-9a-f]{64}\n',proof),'vendor pairing')
root=X/'candidate'
root.mkdir()
checks=root/'checks'
checks.mkdir()
for k in ('kernel.config','gs101-oriole.dtb','Image.lz4','vendor.cpio.lz4','bootconfig','test-public.pem','test.avbpubkey'):
    put(root/k,(T/k).read_bytes())
require((K/'.config').read_bytes()==(root/'kernel.config').read_bytes(),'kernel config')
require(digest((root/'gs101-oriole.dtb').read_bytes())=='52a668d33f932e8c9ae02984be4899b7b67246c7eea03ddae151b06ed8b19af8','DT')
require(sys.argv[1:] in ([], ['--only-7']), 'usage: pack.py [--only-7]')
for sec in ((7,) if sys.argv[1:] else (27,43)):
    label=f'{sec}s'
    out=root/label
    out.mkdir()
    name=out/'init'
    run(NDK/'bin/aarch64-linux-android34-clang','-Oz','-static','-fno-pie','-nostdlib',
        '-ffreestanding','-fno-stack-protector','-fno-builtin','-Wl,--build-id=none','-Werror','-Wall',
        f'-DSECONDS={sec}','-DPROOF="'+proof.decode().strip()+'"',F/'lab/timer/init.c','-o',name)
    elf=run(NDK/'bin/llvm-readelf','-hl',name)
    require(b'AArch64' in elf and b'EXEC' in elf and b'INTERP' not in elf and b'DYNAMIC' not in elf and
            not run(NDK/'bin/llvm-nm','-u',name),'static')
    put(checks/(label+'-elf.txt'),elf)
    put(checks/(label+'-asm.txt'),run(NDK/'bin/llvm-objdump','-d',name))
    raw=gzip.decompress(cpio({'init':name.read_bytes()}))
    ram=run('lz4','-q','-l','-9','-c',data=raw)
    require(lz(ram)==raw and extract(raw,'init')==name.read_bytes(),'cpio')
    put(checks/(label+'-cpio.txt'),run('cpio','-itv','--quiet',data=raw))
    put(out/'generic.cpio.lz4',ram)
    # Preserve the complete old header and kernel other than ramdisk_size.
    image=src[:12]+struct.pack('<I',len(ram))+src[16:pos]+ram+bytes(-len(ram)%4096)
    boot=out/'boot.img'
    put(boot,image)
    avb('add_hash_footer','--image',boot,'--partition_size','67108864','--partition_name','boot',
        '--hash_algorithm','sha256','--algorithm','SHA256_RSA4096','--key',key,
        '--rollback_index','1791158400','--rollback_index_location','0','--flags','0')
    signed=boot.read_bytes()
    require(signed.startswith(image) and len(signed)==67108864,'size')
    hdr=struct.unpack_from('>4sIIQQQ',signed,-64)
    require(hdr==(b'AVBf',1,0,len(image),len(image),2112),'AVBf')
    meta=signed[len(image):len(image)+2112]
    require(struct.unpack_from('>QII',meta,112)==(1791158400,0,0) and meta[:4]==b'AVB0' and
            (T/'test.avbpubkey').read_bytes() in meta,'metadata')
    report=avb('info_image','--image',boot)+avb('verify_image','--image',boot,'--key',T/'test-public.pem')
    put(checks/(label+'-avb.txt'),report)
    for k in ('vendor_boot.img','ram-overlays.img'):put(out/k,(T/k).read_bytes())
    dest=X/('unpack-'+label)
    for n in ('boot','vendor_boot'):
        put(checks/(label+'-'+n+'.txt'),run('unpack_bootimg','--boot_img',out/(n+'.img'),'--out',dest/n))
    require((dest/'boot/ramdisk').read_bytes()==ram,'initrd')
    for part,ref in (('boot/kernel','Image.lz4'),('vendor_boot/dtb','gs101-oriole.dtb'),
                    ('vendor_boot/vendor_ramdisk00','vendor.cpio.lz4'),('vendor_boot/bootconfig','bootconfig')):
        require((dest/part).read_bytes()==(T/ref).read_bytes(),part)
    kernel=lz((dest/'boot/kernel').read_bytes())
    require(kernel==(K/'arch/arm64/boot/Image').read_bytes() and digest(kernel)=='3b71e1932704c08da127db734eb8545db3318c7631e0bc9c56213b01facc0f66','Image')
    put(out/'images.json',(json.dumps({k:item(out/k) for k in sorted(NAMES)},indent=2)+'\n').encode())
    print(label,'Image',digest(kernel),'init',*item(name),'generic',len(ram),'boot',*item(boot))
