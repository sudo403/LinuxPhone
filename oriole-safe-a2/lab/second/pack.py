"""An A2 v4 boot with a complete generic initramfs and staged vendor proof."""
import gzip, os, struct, subprocess as sp, shutil, re
from pathlib import Path
from safe.installer import require, digest
from safe.lab_dt import IDS
from safe.lab_images import cpio, check_vendor
from safe.ramdisk import verify
from safe.prepare import audit_config
import json

P,K,O,F,W=[Path(os.environ[s]) for s in ('P','K','O','F','W')]
cmd='rdinit=/init panic=0 module.sig_enforce=1 bootconfig log_buf_len=8M printk.time=1 initcall_debug console=tty0 loglevel=6'
vcmd='cma=128M pcie_aspm=off samsung_iommu.durchlass=0'
bc=b'oriole.mode = "diagnostic"\noriole.release = "7.3.10-gs101-a2-diagnostic"\n'

def legacy(data):
    packed=sp.check_output(['lz4','-l','-9','-c'],input=data)
    require(packed[:4]==bytes.fromhex('02214c18') and
            sp.check_output(['lz4','-dc'],input=packed)==data,'legacy lz4')
    return packed

def prepare():
    audit_config((K/'.config').read_text(),json.loads((F/'profiles/diagnostic.json').read_text())['config'])
    require((K/'include/config/kernel.release').read_text().strip()=='7.3.10-gs101-a2-diagnostic','release')
    dt=(O/'gs101-oriole.dtb').read_bytes()
    overlays=(O/'ram-overlays.img').read_bytes()
    require(digest(dt)=='52a668d33f932e8c9ae02984be4899b7b67246c7eea03ddae151b06ed8b19af8','DT')
    require(digest(overlays)=='e13eb549ecc7fabb45853dbcfeeeee121837cd1919a1cd06110032c031439c46','overlays')
    link=W/'link'
    clang='/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang'
    sp.run([clang,'-static','-Os','-s','-Werror','-Wall',F/'lab/live/link.c','-o',link],check=True)
    require(digest(link.read_bytes())=='bd871978061471b82f21b0615bec63b6183a5bb8bb862371ba18286b875c3a3d','link pin')
    markers='|'.join(f'oriole-{x:x}-{y:x}' for x,y,*_ in IDS[:6])
    init=(F/'lab/second/init').read_text().replace('@BOARD_LIST@',markers).encode()
    sp.run(['sh','-n'],input=init,check=True)
    proof=(digest(dt+overlays+init)+'\n').encode()
    # Keep all padding inside valid archives, never append junk to LZ4.
    def aligned(items, name):
        for n in range(256):
            raw=gzip.decompress(cpio(dict(items, **{name+'.pad':bytes(range(n))})))
            packed=legacy(raw)
            if len(packed)%16==0:
                print(name, 'in-archive bytes', n, 'packed',len(packed))
                return raw,packed
        raise ValueError('cannot align '+name)
    files={'bin/busybox':verify(P/'diagnostic-inputs'),'init':init,'first.expected':proof,
           'bin/oriole-link':link.read_bytes()}
    for name,items in [('generic',files),('vendor',{'first.vendor':proof})]:
        raw,packed=aligned(items,name)
        (O/(name+'.cpio.lz4')).write_bytes(packed)
        listing=sp.check_output(['cpio','-itv','--quiet'],input=raw)
        (O/'checks'/(name+'.log')).write_bytes(listing)
    (O/'bootconfig').write_bytes(bc)
    (W/'cmd').write_text(vcmd+' '+cmd)
    (W/'init.final').write_bytes(init)

def build():
    prepare()
    image=(K/'arch/arm64/boot/Image').read_bytes()
    require(image[56:60]==b'ARM\x64','arm64')
    require(digest(image)=='3b71e1932704c08da127db734eb8545db3318c7631e0bc9c56213b01facc0f66','no-UFS kernel pin')
    kernel=legacy(image)
    (O/'Image.lz4').write_bytes(kernel)
    shutil.copyfile(K/'.config', O/'kernel.config')
    shutil.copyfile(K/'certs/signing_key.x509',O/'modules.x509')
    args=['mkbootimg','--header_version','4','--pagesize','2048','--base','0x10000000',
          '--kernel_offset','0x8000','--ramdisk_offset','0x1000000','--dtb_offset','0x1f00000',
          '--tags_offset','0x100','--kernel',O/'Image.lz4','--dtb',O/'gs101-oriole.dtb',
          '--cmdline',cmd,'--ramdisk',O/'generic.cpio.lz4','--vendor_cmdline',vcmd,
          '--vendor_ramdisk',O/'vendor.cpio.lz4','--vendor_bootconfig',O/'bootconfig',
          '--output',O/'boot.img','--vendor_boot',O/'vendor_boot.img']
    sp.run(args,check=True)
    v=(O/'vendor_boot.img').read_bytes()
    b=(O/'boot.img').read_bytes()
    r=(O/'generic.cpio.lz4').read_bytes()
    check_vendor(v,(O/'vendor.cpio.lz4').read_bytes(),(O/'gs101-oriole.dtb').read_bytes(),bc,vcmd)
    require(b[:8]==b'ANDROID!' and struct.unpack_from('<9I',b,8)==(len(kernel),len(r),0,1584,0,0,0,0,4),'v4')
    require(b[44:4096].rstrip(b'\0')==cmd.encode() and 0<len(b)<64<<20,'cmdline/padding')
    require(b[4096:]==kernel+bytes(-len(kernel)%4096)+r+bytes(-len(r)%4096),'kernel and generic')
    for name,checks in [('boot',{'kernel':'Image.lz4','ramdisk':'generic.cpio.lz4'}),
                        ('vendor_boot',{'vendor_ramdisk00':'vendor.cpio.lz4','dtb':'gs101-oriole.dtb','bootconfig':'bootconfig'})]:
        dest=W/('extract-'+name)
        report=sp.check_output(['unpack_bootimg','--boot_img',O/(name+'.img'),'--out',dest])
        (O/'checks'/(name+'.log')).write_bytes(report)
        for f,original in checks.items():
            require((dest/f).read_bytes()==(O/original).read_bytes(),'roundtrip '+f)
    print('v4 boot with diagnostic generic ramdisk',len(b),digest(b))
    print('vendor_boot v4 with DTB and proof',len(v),digest(v))
    print('Image',len(image),digest(image))
if __name__=='__main__':
    build()
