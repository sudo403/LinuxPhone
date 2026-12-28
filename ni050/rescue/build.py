"""Rebuild, unpack and verify an independent diagnostics image. Never invokes USB."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess as sp
import sys
import tempfile

here = Path(__file__).resolve().parent
project = here.parents[4]
base = project / "outputs/oriole-interactive-04.4.1"
avb = project / "work/no-ufs-avb"
sys.path.insert(0, str(here.parents[1] / "oriole-safe-a2"))
from safe.lab_images import cpio
from lab.interactive.userspace import src, CC, NDK
from safe.installer import require


def run(*args, data=None):
    return sp.check_output(args, input=data)


def guards(out, storage):
    # Retain vendor fragment, overlay, restart, board and module-lock guards.
    source = (src.parent / "timer/init.c").read_bytes()
    require(hashlib.sha256(source).hexdigest() ==
            'ef361de06a9cec5be842a3c0ce949c5665838262e9d034d803feacfd11e4a5c5', 'guard source')
    s = source.decode().split('    struct ts end=')[0]
    s = s.replace('static void note', 'void note').replace('start,now;', 'start;')
    s = s.replace('__attribute__((noreturn)) void _start(void)', 'U verify_timer_guards(void)')
    if storage:
        # This variant is built only with controller admission denied in-kernel.
        require(s.count('"disabled"') == 3, 'DT guards')
        s = s.replace('"disabled"', '"okay"', 2)
        s = s[:s.index('    long n=readfile("/proc/swaps")')] + s[s.index('}\nU verify_timer_guards'):]
    s += '    return start.sec*1000000000UL+start.ns;\n}\n'
    (out/'guard.c').write_text(s)
    vendor = run('lz4','-qdc',base/'vendor.cpio.lz4')
    proof = run('cpio','--quiet','-i','--to-stdout','first.vendor',data=vendor).decode().strip()
    require(len(bytes.fromhex(proof)) == 32, 'proof')
    run(CC,'-static','-fno-pie','-std=gnu11','-Wall','-Wextra','-Werror','-O2',
        '-ffunction-sections','-fdata-sections','-Wl,--gc-sections,--build-id=none',
        * (['-DSTORAGE_ONLY'] if storage else ['-DLOCAL_MENU']), '-DSECONDS=7','-DPROOF="'+proof+'"','-I',src/'ni04',
        out/'guard.c',here/'init.c','-o',out/'init.elf')
    run(NDK/'bin/llvm-strip','-o',out/'init',out/'init.elf')
    elf = run(NDK/'bin/llvm-readelf','-hl',out/'init')
    require(b'AArch64' in elf and b'EXEC' in elf and b'INTERP' not in elf and b'DYNAMIC' not in elf,'ELF')
    (out/'checks/elf.txt').write_bytes(elf)
    raw = gzip.decompress(cpio({'init':(out/'init').read_bytes()}))
    (out/'checks/cpio.txt').write_bytes(run('cpio','-it','--quiet',data=raw))
    (out/'generic.cpio.lz4').write_bytes(run('lz4','-ql9c',data=raw))


def align(b, n):
    return b+bytes(-len(b)%n)


def build(k,out,storage):
    os.umask(0o077)
    out.mkdir()
    (out/'checks').mkdir()
    require((base/'REVISION').read_text().strip()=='af1ed51391e4c4b1ef55266c768347eadab48190','base')
    for line in (base/'SHA256SUMS').read_text().splitlines():
        sha,name=line.split(maxsplit=1)
        if Path(name).name in {'boot.img','gs101-oriole.dtb','vendor_boot.img','vendor.cpio.lz4',
                              'bootconfig','ram-overlays.img','test-public.pem','test.avbpubkey'}:
            require(hashlib.sha256((base/name).read_bytes()).hexdigest()==sha,name)
    guards(out,storage)
    for name in ['vendor.cpio.lz4','bootconfig','ram-overlays.img','test-public.pem','test.avbpubkey']:
        shutil.copyfile(base/name,out/name)
    shutil.copyfile(k/'.config',out/'kernel.config')
    cfg=(k/'.config').read_text().splitlines()
    require(('CONFIG_SCSI_UFS_EXYNOS=y' in cfg)==storage, 'profile')
    if not storage:
        require(not any(x.startswith(('CONFIG_DRM_PANFROST=', 'CONFIG_PCIE_GS101=', 'CONFIG_SCSI_UFS')) for x in cfg),'rescue')
    image=k/'arch/arm64/boot/Image'
    shutil.copyfile(image,out/'Image')
    dt=(image.parent/'dts/exynos/google/gs101-oriole.dtb').read_bytes()
    olddt=(base/'gs101-oriole.dtb').read_bytes()
    require(storage or dt==olddt,'unchanged DT')
    vendor=bytearray((base/'vendor_boot.img').read_bytes())
    require(struct.unpack_from('<II',vendor,8)==(4,2048) and vendor.count(olddt)==1,'v4 vendor')
    require(vendor[6144:].startswith(align(olddt,2048)),'DT offset')
    struct.pack_into('<I',vendor,2100,len(dt))
    (out/'vendor_boot.img').write_bytes(vendor.replace(align(olddt,2048),align(dt,2048)))
    (out/'gs101-oriole.dtb').write_bytes(dt)
    kernel=run('lz4','-ql9c',image)
    ram=(out/'generic.cpio.lz4').read_bytes()
    header=bytearray((base/'boot.img').read_bytes()[:4096])
    require(header.startswith(b'ANDROID!') and struct.unpack_from('<I',header,40)==(4,),'v4')
    display=b'' if storage else b' gs101_drm.nur_60hz=1 gs101_drm.hibernation=0'
    header[44:1580]=(b'rdinit=/init oops=panic panic=5 module.sig_enforce=1 bootconfig log_buf_len=4M'+display).ljust(1536,b'\0')
    struct.pack_into('<II',header,8,len(kernel),len(ram))
    boot=out/'boot.img'
    raw=header+align(kernel,4096)+align(ram,4096)
    boot.write_bytes(raw)
    key=avb/'private/ram-probe.pem'
    require(key.is_file() and not key.is_symlink() and not key.stat().st_mode&0o077 and
            run('openssl','pkey','-in',key,'-pubout')==(out/'test-public.pem').read_bytes(),'RAM key')
    tool=[sys.executable,avb/'avb/avbtool.py']
    require(run('git','-C',avb/'avb','rev-parse','HEAD').strip()==b'0008bdd99e5fb385dfdc1d94c84e065eed271fc9','AVB')
    run('git','-C',avb/'avb','diff','--quiet','HEAD','--','avbtool.py')
    run(*tool,'add_hash_footer','--image',boot,'--partition_size','67108864','--partition_name','boot',
        '--hash_algorithm','sha256','--algorithm','SHA256_RSA4096','--key',key,
        '--salt',hashlib.sha256(raw).hexdigest(),'--rollback_index','1791158400',
        '--rollback_index_location','0','--flags','0')
    require(boot.stat().st_size==67108864 and boot.read_bytes().startswith(raw),'AVB size')
    (out/'checks/avb.txt').write_bytes(run(*tool,'verify_image','--image',boot,'--key',out/'test-public.pem').replace(os.fsencode(out),b'.'))
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        u=Path(tmp)
        for name in ['boot','vendor_boot']:
            (out/'checks'/(name+'.txt')).write_bytes(run('unpack_bootimg','--boot_img',out/(name+'.img'),'--out',u/name))
        require(run('lz4','-qdc',u/'boot/kernel')==image.read_bytes(),'kernel')
        require(run('cpio','--quiet','-i','--to-stdout','init',data=run('lz4','-qdc',u/'boot/ramdisk'))==
                (out/'init').read_bytes(),'PID 1')
        for part,ref in [('boot/ramdisk','generic.cpio.lz4'),('vendor_boot/dtb','gs101-oriole.dtb'),
                         ('vendor_boot/vendor_ramdisk00','vendor.cpio.lz4'),('vendor_boot/bootconfig','bootconfig')]:
            require((u/part).read_bytes()==(out/ref).read_bytes(),part)
    names=['ram-overlays.img','vendor_boot.img','boot.img']
    pins={n:[hashlib.sha256((out/n).read_bytes()).hexdigest(),(out/n).stat().st_size] for n in names}
    (out/'images.json').write_text(json.dumps(pins,indent=2)+'\n')
    print('PASS AVB, v4 round trip, DTB, init, vendor, bootconfig',out.name,len(ram))


if __name__=='__main__':
    k,out=map(Path,sys.argv[1:])
    build(k,out,k.name=='storage-probe')
