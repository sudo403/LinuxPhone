"""QEMU-only negative fixture. Intentionally invalid magic must yield EINVAL."""
import gzip,os,re,subprocess as sp
from pathlib import Path
from safe.installer import require
from safe.lab_images import cpio
from safe.build_kernel import NDK
X,F,P=[Path(os.environ[k]) for k in ('X','F','P')]
src=(F/'lab/timer/init.c').read_text()
require(src.count('LINUX_REBOOT_MAGIC1')==1,'fixture substitution')
src=src.replace('LINUX_REBOOT_MAGIC1','0').replace('    SC(reboot,','    long err=SC(reboot,').replace('    stop("reboot-returned");','    if(err!=-EINVAL)stop("unexpected-return");\n    stop("reboot-returned");')
sec=7 if os.environ.get('ONLY_TIMER7')=='1' else 27
v=(X/f'unpack-{sec}s/vendor_boot/vendor_ramdisk00').read_bytes()
proof=sp.check_output(['cpio','--quiet','-i','--to-stdout','first.vendor'],input=sp.check_output(['lz4','-qdc'],input=v))
require(re.fullmatch(b'[0-9a-f]{64}\n',proof),'proof')
sp.run([NDK/'bin/aarch64-linux-android34-clang','-Oz','-static','-fno-pie','-nostdlib',
        '-ffreestanding','-fno-stack-protector','-fno-builtin','-Wl,--build-id=none','-Werror','-Wall',
        f'-DSECONDS={sec}','-DPROOF="'+proof.decode().strip()+'"','-x','c','-','-o',X/'negative-elf'],input=src.encode(),check=True)
raw=gzip.decompress(cpio({'init':(X/'negative-elf').read_bytes()}))
out=X/'vm/invalid'
out.write_bytes(v+bytes(12)+sp.check_output(['lz4','-q','-l','-9','-c'],input=raw))
sp.run([P/'work/build2/bootconfig','-a',X/f'unpack-{sec}s/vendor_boot/bootconfig',out],check=True)
