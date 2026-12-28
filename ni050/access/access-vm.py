"""Temporary ARM64 VM with a dedicated synthetic LUKS2 volume. No NIC or USB."""
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'generations'))
from run import KERNEL, require, sha, cpio
base=here.parents[4]


def lab(scratch,image):
    kernel=base/'work/ni03/virtual/arch/arm64/boot/Image'
    require(sha(kernel)==KERNEL, 'guest kernel')
    host=base/'work/live/hostdb'
    root=scratch/'root'
    sp.run([host/'lib/ld-musl-x86_64.so.1','--library-path',f'{host}/lib:{host}/usr/lib',
            host/'usr/bin/unsquashfs','-p','1','-no-progress','-d',root,image,
            'usr/bin/busybox','usr/lib/ld-musl-aarch64.so.1','usr/lib/libpam.so*'],check=True,stdout=sp.DEVNULL)
    sysroot=base/'work/ni02/mesa/sysroot'
    linker='/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/ld.lld'
    sp.run(['clang','--target=aarch64-alpine-linux-musl',f'--sysroot={sysroot}',
            f'--gcc-install-dir={sysroot}/usr/lib/gcc/aarch64-alpine-linux-musl/15.2.0',
            '--ld-path='+linker,'-idirafter','/usr/include','-O2','-fPIE','-pie',
            '-Wall','-Werror',here/'pam-test.c',root/'usr/lib/libpam.so.0','-o',scratch/'app'],check=True)
    bb=(root/'usr/bin/busybox').read_bytes()
    files={'init':(here/'access-init').read_bytes(),'bin/sh':bb,'bin/busybox':bb,
           'lib/ld-musl-aarch64.so.1':(root/'usr/lib/ld-musl-aarch64.so.1').read_bytes(),
           'bin/pam-check':(scratch/'app').read_bytes()}
    for name in ('nura-screen','nura-lock','nura-admin','00-nura-admin.rules',
                 'org.nura.developer.policy','access-guest','lab52.py','setup52.py','screen52.py'):
        files[name]=(here/name).read_bytes()
    (scratch/'initrd').write_bytes(cpio(files,graphics=True))
    with (scratch/'disk').open('xb') as fd:
        fd.truncate(96*1024**2)
    cmd=['bwrap','--unshare-all','--new-session','--die-with-parent','--clearenv',
          '--ro-bind',base/'work/build2/hostdb','/','--ro-bind',base/'work/ni03/qmods/usr/lib/qemu','/usr/lib/qemu',
          '--dev','/dev','--proc','/proc','--tmpfs','/tmp','--ro-bind',kernel,'/tmp/Image',
          '--ro-bind',scratch/'initrd','/tmp/initrd','--bind',scratch/'disk','/tmp/disk',
          '--ro-bind',image,'/tmp/root.sqfs','--setenv','PATH','/usr/bin:/bin',
          '/usr/bin/qemu-system-aarch64','-M','virt,gic-version=3','-cpu','max','-accel','tcg',
          '-smp','2','-m','768','-nodefaults','-display','none','-nic','none','-serial','stdio',
          '-drive','if=none,id=os,file=/tmp/root.sqfs,format=raw,readonly=on',
          '-device','virtio-blk-pci,drive=os,serial=acc52root',
          '-drive','if=none,id=data,file=/tmp/disk,format=raw',
          '-device','virtio-blk-pci,drive=data,serial=acc52scratch',
          '-device','virtio-rng-device','-kernel','/tmp/Image','-initrd','/tmp/initrd',
          '-no-reboot','-append','console=ttyAMA0 rdinit=/init panic=-1 loglevel=4 nura_access52']
    output=scratch.parent/'guest.private'
    with output.open('wb') as out:
        sp.run(cmd, stdout=out, stderr=sp.STDOUT, timeout=480, check=True)
    markers=[s[6:] for s in output.read_text(errors='replace').splitlines() if s.startswith('ACC52 ')]
    require(markers==['user administrator and lock separate','independent PIN change and password mode',
        'LUKS2 reopen persistent settings and lockout','Polkit action and nonlocal denials','PASS'],'incomplete checkpoints')
    return dict(kernel=KERNEL,initrd=sha(scratch/'initrd'),sqfs=sha(image),checks=markers,physical='NOT TESTED')


if __name__=='__main__':
    os.umask(0o077)
    out=Path(sys.argv[1]).resolve()
    out.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(dir=out) as d:
        result=lab(Path(d),Path(sys.argv[2]).resolve())
    (out/'access.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result['checks'])
