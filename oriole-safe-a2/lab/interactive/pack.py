"""Package exactly the linked no-UFS diagnostic kernel and the NI-03 workers."""
import json,os,re,shutil,struct,subprocess as sp,sys
from pathlib import Path
from safe.installer import require,digest
from safe.first_probe import files,NAMES,ABL_LIMIT
from safe.prepare import audit_config
from lab.interactive.userspace import build,src
F,B,K,T,X,V=[Path(os.environ[k]) for k in ('F','B','K','T','X','V')]
def run(*args,data=None):
    return sp.check_output(args,input=data)
def put(file,data):
    with file.open('xb') as h:h.write(data)
def item(file):return [digest(file.read_bytes()),file.stat().st_size]
def avb(*args):return run(sys.executable,B/'avb/avbtool.py',*args)
def main():
    radio=K.name=='wifi-probe'
    pinsdir=src/'connectivity' if radio else src
    require(V.name==('connectivity' if radio else 'oriole-interactive-05.2') and files(Path(os.environ['Z']),display_fix=True)==67108864,'output or kernel')
    require(files(T,timer=7)==67108864,'reference timer')
    require(run('git','-C',B/'avb','rev-parse','HEAD').strip()==b'0008bdd99e5fb385dfdc1d94c84e065eed271fc9','AVB rev')
    sp.run(['git','-C',B/'avb','diff','--quiet','HEAD','--','avbtool.py','libavb'],check=True)
    require(avb('version').strip()==b'avbtool 1.4.0','AOSP version')
    key=B/'private/ram-probe.pem'
    require(not key.is_symlink() and key.is_file() and not key.stat().st_mode&0o077,'key')
    require(item(T/'test.avbpubkey')[0]=='8f6b3babe486297b9892d55aea258542df8ebfcbd8c5e028c9c5c60026fb60f7','key pin')
    require(run('openssl','pkey','-in',key,'-pubout')==(T/'test-public.pem').read_bytes(),'same key')
    cfg=(K/'.config').read_text()
    audit_config(cfg,dict(json.loads((F/'profiles/ni02.json').read_text())['config'],PCIE_GS101='y' if radio else 'n'))
    require(not re.search(r'^CONFIG_(?:.*UFS.*|USB_DUMMY_HCD)=[my]$',cfg,re.M),'storage or virtual kernel')
    require((K/'include/config/kernel.release').read_text().strip()=='7.3.10-gs101-a2-diagnostic','release')
    dt=K/'arch/arm64/boot/dts/exynos/google/gs101-oriole.dtb'
    original=(T/'gs101-oriole.dtb').read_bytes()
    require(digest(original)=='52a668d33f932e8c9ae02984be4899b7b67246c7eea03ddae151b06ed8b19af8','reference DTB')
    if radio:
        require(item(dt)[0]==(pinsdir/'dtb.sha256').read_text().strip(),'connectivity DTB')
    else:
        require(len(original)==dt.stat().st_size and
                item(dt)[0]=='bfec7b057f94295352684d965e517fd5d99d2c7c9c241bd665f47672d5098955','thermal DTB')
    from .ni04.policy import validate_dt
    validate_dt(run(K/'scripts/dtc/dtc','-qq','-I','dtb','-O','dts',dt).decode())
    old=(T/'boot.img').read_bytes()
    require(struct.unpack_from('<4I',old,8)==(13861099,3561,0,1584) and old[1580:1584]==bytes(4),'header')
    temp=X/'package'
    temp.mkdir()
    build(temp,T/'vendor.cpio.lz4',[src/'ui.c',src/'input.c',src/'power.c',src/'usb.c',src/'receive03.c'])
    kernel=run('lz4','-q','-l','-9','-c',K/'arch/arm64/boot/Image')
    plain=run('lz4','-qdc',data=kernel)
    require(digest(plain)==(pinsdir/'kernel/image.sha256').read_text().strip(),'NI-03 kernel pin')
    require(all(t in plain for t in (b'NI03-FG observe',b'NI03-ILIM',b'nura_jobs',b'nura_aafv_mv')),'observer markers')
    ram=(temp/'generic.cpio.lz4').read_bytes()
    header=bytearray(old[:4096])
    struct.pack_into('<II',header,8,len(kernel),len(ram))
    cmd=old[44:1580].rstrip(b'\0')+b' gs101_drm.nur_60hz=1 gs101_drm.hibernation=0'
    # A dead deferred-probe worker can leave device_shutdown waiting forever.
    # A fatal Oops must use Linux emergency_restart outside orderly shutdown.
    require(cmd.split().count(b'panic=0')==1 and not any(
        arg.startswith((b'oops=',b'panic=')) and arg!=b'panic=0' for arg in cmd.split()),'panic policy')
    cmd=cmd.replace(b'panic=0',b'oops=panic panic=5')
    require(len(cmd)<1536,'command line')
    header[44:1580]=cmd.ljust(1536,b'\0')
    image=bytes(header)+kernel+bytes(-len(kernel)%4096)+ram+bytes(-len(ram)%4096)
    boot=temp/'boot.img'
    put(boot,image)
    avb('add_hash_footer','--image',boot,'--partition_size','67108864','--partition_name','boot',
        '--hash_algorithm','sha256','--algorithm','SHA256_RSA4096','--key',key,
        '--salt','f4b6d28e6271675d89301bcf5d914f1ec4be1ec459d81bee1255ff98ad88f95a',
        '--rollback_index','1791158400','--rollback_index_location','0','--flags','0')
    signed=boot.read_bytes()
    require(signed.startswith(image) and len(signed)==67108864,'size')
    require(struct.unpack_from('>4sIIQQQ',signed,-64)==(b'AVBf',1,0,len(image),len(image),2112),'AVBf')
    meta=signed[len(image):len(image)+2112]
    require(struct.unpack_from('>QII',meta,112)==(1791158400,0,0) and meta[:4]==b'AVB0' and
            (T/'test.avbpubkey').read_bytes() in meta,'metadata')
    report=avb('info_image','--image',boot)+avb('verify_image','--image',boot,'--key',T/'test-public.pem')
    checks=V/'checks'
    put(checks/'avb.txt',report)
    put(checks/'elf.txt',(temp/'elf.txt').read_bytes())
    put(temp/'Image.lz4',kernel)
    put(temp/'kernel.config',(K/'.config').read_bytes())
    put(temp/'initramfs',ram)
    vendor=(T/'vendor_boot.img').read_bytes()
    require(vendor.count(original)==1,'vendor DTB')
    def aligned(b): return b+bytes(-len(b)%2048)
    require(struct.unpack_from('<II',vendor,8)==(4,2048) and vendor[6144:].startswith(aligned(original)),'vendor layout')
    vendor=bytearray(vendor.replace(aligned(original),aligned(dt.read_bytes())))
    struct.pack_into('<I',vendor,2100,dt.stat().st_size)
    put(temp/'vendor_boot.img',vendor)
    if radio: shutil.copyfile(temp/'radio.json',checks/'radio.json')
    put(temp/'gs101-oriole.dtb',dt.read_bytes())
    for k in ('ram-overlays.img','vendor.cpio.lz4','bootconfig',
              'test-public.pem','test.avbpubkey','host-log.sh','monitor.py','timing.py'):
        put(temp/k,((src if k in ('host-log.sh','monitor.py') else T)/k).read_bytes())
    dest=X/'unpack'
    for n in ('boot','vendor_boot'):
        put(checks/(n+'.txt'),run('unpack_bootimg','--boot_img',temp/(n+'.img'),'--out',dest/n))
    for part,ref in (('boot/ramdisk','initramfs'),('boot/kernel','Image.lz4'),('vendor_boot/dtb','gs101-oriole.dtb'),
                     ('vendor_boot/vendor_ramdisk00','vendor.cpio.lz4'),('vendor_boot/bootconfig','bootconfig')):
        require((dest/part).read_bytes()==(temp/ref).read_bytes(),part)
    plain=run('lz4','-qdc',dest/'boot/kernel')
    require(plain==(K/'arch/arm64/boot/Image').read_bytes(),'Image')
    pins={k:item(temp/k) for k in sorted(NAMES)}
    require(all(n<=min(261095424,ABL_LIMIT) for _,n in pins.values()),'transfer')
    put(temp/'images.json',(json.dumps(pins,indent=2)+'\n').encode())
    for k in (*NAMES,'Image.lz4','kernel.config','initramfs','init','generic.cpio.lz4','gs101-oriole.dtb',
              'vendor.cpio.lz4','bootconfig','test-public.pem','test.avbpubkey','host-log.sh','monitor.py','timing.py','images.json'):
        put(V/k,(temp/k).read_bytes())
    from .runtime02 import runtime
    for name,data in runtime((temp/'nura-graphics').read_bytes()).items():
        target=V/'runtime'/name
        target.parent.mkdir(parents=True,exist_ok=True)
        put(target,data)
        if name.startswith('bin/') or name.startswith('lib/'):target.chmod(0o755)
    print('Image',len(plain),digest(plain),'packed',len(kernel),'cmdline',cmd.decode())
    print(pins)
if __name__=='__main__':main()
