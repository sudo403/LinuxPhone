"""A stand-alone, non-deployable QEMU kernel for the USB loopback test only."""
from pathlib import Path
import os, subprocess as sp, tempfile,shutil,hashlib
from safe.build_kernel import NDK,PKG,SOURCE
from safe.installer import require
w,x=[Path(os.environ[k]) for k in ('W','X')]
out=x/'dummy-vm-kernel'
require(out.parent.stat().st_mode&0o077==0,'private scratch')
out.mkdir(mode=0o700)
require(sp.check_output(['git','rev-parse','HEAD'],cwd=SOURCE).strip()==b'0c13bcfaec931291f93dabf37da330ce8deed539','kernel')
sp.run(['rsync','-a','--exclude=modules-root','--exclude=*.pem','--exclude=*.key',str(w/'kbuild')+'/',out],check=True)
cfg=(out/'.config').read_text()
require(hashlib.sha256(cfg.encode()).hexdigest()=='a1a6beac2eee979ba6ded6e3a63e2a70747ff45bfda1a57f738d5632788465f9','timer reference')
(out/'.config').write_text(cfg.replace('# CONFIG_USB_DUMMY_HCD is not set','CONFIG_USB_DUMMY_HCD=y').replace('CONFIG_USB_ACM=m','CONFIG_USB_ACM=y'))
args=['bwrap','--unshare-all','--new-session','--die-with-parent','--clearenv',
      '--ro-bind','/usr','/usr','--symlink','usr/bin','/bin','--symlink','usr/lib','/lib',
      '--symlink','usr/lib','/lib64','--dev','/dev','--proc','/proc','--tmpfs','/tmp',
      '--ro-bind',NDK,'/llvm','--ro-bind',SOURCE,'/linux','--tmpfs','/linux/.git',
      '--bind',out,'/out','--chdir','/linux','--setenv','PATH','/usr/bin:/llvm/bin:/tools',
      '--setenv','LC_ALL','C','--setenv','HOME','/tmp','--setenv','KBUILD_BUILD_TIMESTAMP','@0',
      '--ro-bind','/etc/ssl/openssl.cnf','/etc/ssl/openssl.cnf','--setenv','KBUILD_BUILD_VERSION','1']
bc=SOURCE.parent/'diagnostic-inputs/bc'
require(hashlib.sha256(bc.read_bytes()).hexdigest()=='47b8f03536b5da0f5d5bf15d572ada3842b0e217a82eeb4bb0315cf7aef57dd9','bc')
args+=['--ro-bind',bc,'/tools/bc']
with tempfile.TemporaryDirectory() as t:
    for patch in sorted(PKG.glob('*.patch')):
        for line in patch.read_text().splitlines():
            if line.startswith('--- a/'):
                p=Path(line[6:])
                require(not p.is_absolute() and '..' not in p.parts,'patch path')
                (Path(t)/p).parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(SOURCE/p,Path(t)/p)
                args+=['--ro-bind',Path(t)/p,Path('/linux')/p]
        sp.run(['git','apply','--whitespace=error',patch],cwd=t,check=True)
    args+=['make','-s','-j3','O=/out','ARCH=arm64','LLVM=1','LD=/llvm/bin/ld.lld','HOSTCC=gcc','HOSTCXX=g++','KBUILD_BUILD_VERSION=1','KBUILD_BUILD_USER=pmos','KBUILD_BUILD_HOST=oriole']
    sp.run(args+['olddefconfig'],check=True)
    resolved=(out/'.config').read_text()
    for opt in ('USB_DUMMY_HCD','USB_ACM','MODULE_SIG_FORCE','USB_CONFIGFS_ACM'):
        require(f'CONFIG_{opt}=y\n' in resolved,opt)
    sp.run(args+['Image'],check=True)
    shutil.copyfile(out/'arch/arm64/boot/Image',x/'vm/Image-dummy')
