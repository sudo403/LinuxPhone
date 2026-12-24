"""Generate guard TU from the pinned, physically tested PID 1. No alternate guard mode."""
from pathlib import Path
import os, hashlib, re, subprocess as sp, sys
from safe.build_kernel import NDK
from safe.installer import require
from safe.lab_images import cpio
import gzip
src=Path(__file__).resolve().parent
CC=NDK/'bin/aarch64-linux-android34-clang'
def build(dest,vendor,workers):
    init=(src.parent/'timer/init.c').read_bytes()
    require(hashlib.sha256(init).hexdigest()=='ef361de06a9cec5be842a3c0ce949c5665838262e9d034d803feacfd11e4a5c5','guard source')
    proof=sp.check_output(['cpio','--quiet','-i','--to-stdout','first.vendor'],input=sp.check_output(['lz4','-qdc',vendor]))
    require(re.fullmatch(b'[0-9a-f]{64}\n',proof),'vendor proof')
    a=init.decode().split('    struct ts end=')[0]
    a=a[:a.index('#if SECONDS')]+a[a.index('#define DT'):]
    a=a.replace('static void note','void note').replace('static void stop','void stop')
    a=a.replace('__attribute__((noreturn)) void _start(void)','U verify_timer_guards(void)').replace('struct ts start,now;', 'struct ts start;')
    a+='''    return start.sec*1000000000UL+start.ns;
}
__attribute__((noreturn)) void finish_timer(U deadline) {
    struct ts end={deadline/1000000000UL, deadline%1000000000UL}, now;
'''+init.decode()[init.decode().rindex('    storage();'):]
    # Read-only diagnostic mounts without freezing the superblocks needed by systemd.
    a=a.replace('"sysfs",SAFE|MS_RDONLY,0)', '"sysfs",SAFE,0)||SC(mount,0,"/sys",0,SAFE|MS_REMOUNT|MS_BIND|MS_RDONLY,0)').replace('"/proc",0,SAFE|MS_REMOUNT|MS_RDONLY','"/proc",0,SAFE|MS_REMOUNT|MS_BIND|MS_RDONLY')
    (dest/'guards.c').write_text(a)
    from lab.interactive.prepare import prepare
    prepare(dest)
    args=[CC,'-std=gnu11','-static','-O2','-I',dest,'-fno-pie','-Wl,--build-id=none','-ffunction-sections','-fdata-sections','-Wl,--gc-sections','-Wall','-Wextra','-Werror','-I',src,'-DPROOF="'+proof.decode().strip()+'"']
    if any(w.name=='receive03.c' for w in workers):
        lib=Path(os.environ['B'])/'avb/libavb'
        size,sha=(src/'root03.digest').read_text().split()
        require(0<int(size)<2**31 and re.fullmatch('[a-f0-9]{64}',sha),'live pin')
        (dest/'root03.h').write_text(f'#define ROOT_SIZE {size}\n#define ROOT_HASH "{sha}"\n')
        args+=['-DAVB_COMPILATION','-I',lib,'-I',lib/'crypto',lib/'crypto/sha256_impl.c']
    sp.run([*args,dest/'guards.c',src/'supervisor.c',*workers,dest/'atlas.S','-o',dest/'init.elf'],check=True)
    sp.run([NDK/'bin/llvm-strip','-o',dest/'init',dest/'init.elf'],check=True)
    elf=sp.check_output([NDK/'bin/llvm-readelf','-hl',dest/'init'])
    require(b'AArch64' in elf and b'EXEC' in elf and b'INTERP' not in elf and b'DYNAMIC' not in elf,'static ELF')
    (dest/'elf.txt').write_bytes(elf)
    raw=gzip.decompress(cpio({'init':(dest/'init').read_bytes()}))
    if any(w.name=='usb.c' for w in workers) and any(w.name=='ui.c' for w in workers):
        from .runtime02 import archive,build_app
        raw=archive((dest/'init').read_bytes(),build_app(dest))
    ram=sp.check_output(['lz4','-q','-l','-9','-c'],input=raw)
    (dest/'generic.cpio.lz4').write_bytes(ram)
    print('init',len((dest/'init').read_bytes()),'ramdisk',len(ram))
