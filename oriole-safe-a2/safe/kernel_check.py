"""Compile changed arm64 translation units in a networkless sandbox, never install."""
import hashlib, os, shutil, subprocess, sys, tempfile
from pathlib import Path
from .installer import require
ROOT=Path(__file__).resolve().parents[1]
PKG=ROOT/'components/pmaports-oriole/device/linux-postmarketos-gs101'
SOURCE=Path(os.environ.get('ORIOLE_INPUTS',Path.home()/'Apps/LinuxPhone'))/'linux-gs101'
NDK=Path('/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64')
def check(config,objects):
    pin='1916756d14ca0433edbd45919662d26247eba5d9'
    diff=subprocess.check_output(['git','diff','--name-only',pin,'HEAD'],cwd=SOURCE,text=True)
    require(diff in ('','CHANGELOG.md\n'),'kernel revision')
    require(not subprocess.check_output(['git','status','--porcelain','--ignored'],cwd=SOURCE),'dirty kernel')
    with tempfile.TemporaryDirectory() as t:
        tmp=Path(t)
        out=tmp/'out'
        out.mkdir()
        shutil.copyfile(config,out/'.config')
        args=['bwrap','--unshare-all','--new-session','--die-with-parent','--clearenv',
              '--ro-bind','/usr','/usr','--symlink','usr/bin','/bin','--symlink','usr/lib','/lib',
              '--symlink','usr/lib','/lib64','--dev','/dev','--proc','/proc','--tmpfs','/tmp',
              '--ro-bind',NDK,'/llvm','--ro-bind',SOURCE,'/linux','--tmpfs','/linux/.git',
              '--bind',out,'/out','--chdir','/linux','--setenv','PATH','/usr/bin:/llvm/bin:/tools',
              '--setenv','LC_ALL','C','--setenv','HOME','/tmp','--setenv','KBUILD_BUILD_TIMESTAMP','@0']
        if objects and not Path('/usr/bin/bc').exists():
            bc=Path(os.environ.get('ORIOLE_BC',SOURCE.parent/'diagnostic-inputs/bc'))
            require(hashlib.sha256(bc.read_bytes()).hexdigest()=='47b8f03536b5da0f5d5bf15d572ada3842b0e217a82eeb4bb0315cf7aef57dd9','bc pin')
            args+=['--ro-bind',bc,'/tools/bc']
        if diff:
            (tmp/'CHANGELOG.md').write_bytes(subprocess.check_output(['git','show',pin+':CHANGELOG.md'],cwd=SOURCE))
            args+=['--ro-bind',tmp/'CHANGELOG.md','/linux/CHANGELOG.md']
        targets=[]
        for patch in sorted(PKG.glob('*.patch')):
            for line in patch.read_text().splitlines():
                if not line.startswith('--- a/'):
                    continue
                p=Path(line[6:])
                require(not p.is_absolute() and '..' not in p.parts,'patch path')
                (tmp/p).parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(SOURCE/p,tmp/p)
                args+=['--ro-bind',tmp/p,Path('/linux')/p]
                if p.suffix=='.c':
                    targets.append(str(p.with_suffix('.o')))
            subprocess.run(['git','apply','--whitespace=error',patch],cwd=t,check=True)
        args+=['make','-s','-j2','O=/out','ARCH=arm64','LLVM=1','LD=/llvm/bin/ld.lld','HOSTCC=gcc','HOSTCXX=g++','KBUILD_BUILD_USER=pmos','KBUILD_BUILD_HOST=oriole']
        subprocess.run(args+['olddefconfig'],check=True)
        if config.parent.name=='linux-postmarketos-gs101' and (config.parent.parent/'profile.json').exists():
            from .prepare import audit_config
            import json
            audit_config((out/'.config').read_text(),json.loads((config.parent.parent/'profile.json').read_text())['config'])
        print('olddefconfig',hashlib.sha256((out/'.config').read_bytes()).hexdigest(),flush=True)
        if objects:
            require(shutil.disk_usage(tmp).free>512<<20,'insufficient space for object tests')
            targets.append('exynos/google/gs101-oriole.dtb')
            subprocess.run(args+targets,check=True)
            for p in targets:
                f=out/p if p.endswith('.o') else out/'arch/arm64/boot/dts'/p
                print(p,f.stat().st_size)
if __name__=='__main__':
    check(Path(sys.argv[1]),'--objects' in sys.argv)
