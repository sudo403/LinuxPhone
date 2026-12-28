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
    k=Path(os.environ.get('K',''))
    radio=k.name=='wifi-probe'
    pins=src/'connectivity' if radio else src
    if radio:
        first=a.index('    long fd=SC(openat,AT_FDCWD,"/proc/sys/kernel/modules_disabled"')
        last=a.index('    if(!text_is("/first.vendor"',first)
        lock=a[first:last].replace('readfile("/proc/modules")!=0','!modules52()')
        a=a[:first]+a[last:]
        a=a.replace('    note("TIMER guards OK', '    extern void radio52(void); radio52();\n'+lock+'    note("TIMER guards OK')
        a=a.replace('U verify_timer_guards(void)', '''
static int modules52(void) {
    long n=readfile("/proc/modules");
    if(!n)return 1;
    if(n<12||!prefix(buf,"bcmdhd4389 ")||buf[n-1]!='\\n')return 0;
    int live=0;
    for(long i=0;i<n-1;i++){
        if(buf[i]=='\\n')return 0;
        if(i+6<=n&&prefix(buf+i," Live "))live=1;
    }
    return live;
}
U verify_timer_guards(void)''')
        require(a.count('radio52();')==1 and 'modules52()' in a,'radio guards')
    (dest/'guards.c').write_text(a)
    from lab.interactive.prepare import prepare
    prepare(dest)
    args=[CC,'-std=gnu11','-static','-O2','-I',dest,'-fno-pie','-Wl,--build-id=none','-ffunction-sections','-fdata-sections','-Wl,--gc-sections','-Wall','-Wextra','-Werror','-I',src,'-DPROOF="'+proof.decode().strip()+'"']
    if any(w.name=='receive03.c' for w in workers):
        lib=Path(os.environ['B'])/'avb/libavb'
        size,sha=(pins/'root03.digest').read_text().split()
        require(0<int(size)<2**31 and re.fullmatch('[a-f0-9]{64}',sha),'live pin')
        (dest/'root03.h').write_text(f'#define ROOT_SIZE {size}\n#define ROOT_HASH "{sha}"\n')
        args+=['-DAVB_COMPILATION','-I',lib,'-I',lib/'crypto',lib/'crypto/sha256_impl.c']
    extra={}
    if radio:
        n=src.parents[2]/'ni050'
        args+=['-DNI052_RADIO=1','-I',n/'wifi',src/'radio52.c']
        root=dest/'radioram'
        root.mkdir()
        sp.run([sys.executable,'-IB',n/'wifi/ram52.py',k,root],check=True)
        sp.run([sys.executable,'-IB',n/'bluetooth/firmware.py',Path(os.environ['P'])/'outputs/oriole-interactive-05.1/desktop/nura.sqfs',root],check=True)
        extra={f.relative_to(root).as_posix():f.read_bytes() for f in sorted(root.rglob('*')) if f.is_file()}
        import json
        manifest={name:hashlib.sha256(data).hexdigest() for name,data in extra.items()}
        require(len(extra)==9 and 'lib/modules/bcmdhd4389.ko' in extra, 'radio contents')
        (dest/'radio.json').write_text(json.dumps(manifest,indent=2)+'\n')
    sp.run([*args,dest/'guards.c',src/'supervisor.c',*workers,dest/'atlas.S','-o',dest/'init.elf'],check=True)
    sp.run([NDK/'bin/llvm-strip','-o',dest/'init',dest/'init.elf'],check=True)
    elf=sp.check_output([NDK/'bin/llvm-readelf','-hl',dest/'init'])
    require(b'AArch64' in elf and b'EXEC' in elf and b'INTERP' not in elf and b'DYNAMIC' not in elf,'static ELF')
    (dest/'elf.txt').write_bytes(elf)
    raw=gzip.decompress(cpio({'init':(dest/'init').read_bytes()}))
    if any(w.name=='usb.c' for w in workers) and any(w.name=='ui.c' for w in workers):
        from .runtime02 import archive,build_app
        raw=archive((dest/'init').read_bytes(),build_app(dest),extra)
    ram=sp.check_output(['lz4','-q','-l','-9','-c'],input=raw)
    (dest/'generic.cpio.lz4').write_bytes(ram)
    print('init',len((dest/'init').read_bytes()),'ramdisk',len(ram))
