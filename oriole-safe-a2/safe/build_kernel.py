"""Build GS101 arm64 offline, install modules only into the private build directory."""
import hashlib, os, shutil, subprocess, sys, tempfile
from pathlib import Path
from .installer import require
ROOT=Path(__file__).resolve().parents[1]
PKG=ROOT/'components/pmaports-oriole/device/linux-postmarketos-gs101'
SOURCE=Path(os.environ.get('ORIOLE_INPUTS',Path.home()/'Apps/LinuxPhone'))/'linux-gs101'
NDK=Path('/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64')
def patches(nd45):
    series=sorted(PKG.glob('*.patch'))
    if nd45:
        series.append(ROOT/'lab/display/0008-nd45-handoff.patch')
    return series

def check(config,objects,out,*,nd45=False,ni02=False,reference_cert=False):
    pin='1916756d14ca0433edbd45919662d26247eba5d9'
    diff=subprocess.check_output(['git','diff','--name-only',pin,'HEAD'],cwd=SOURCE,text=True)
    require(diff in ('','CHANGELOG.md\n'),'kernel revision')
    require(not subprocess.check_output(['git','status','--porcelain','--ignored'],cwd=SOURCE),'dirty kernel')
    with tempfile.TemporaryDirectory() as t:
        tmp=Path(t)
        from .prepare import audit_config
        import json,re
        manifest=json.loads((config.parent.parent/'profile.json').read_text())
        profile=manifest['name']
        require((profile in ('development','diagnostic') if not ni02 else profile=='ni02' and nd45),'not a lab profile')
        require(manifest==json.loads((ROOT/'profiles'/(profile+'.json')).read_text()),'policy drift')
        require(out.is_absolute() and not out.is_symlink() and out.parent.stat().st_mode&0o077==0,'private build directory required')
        out.mkdir(mode=0o700,exist_ok=True)
        if reference_cert:
            require(ni02 and not any(out.iterdir()),'reference signing requires a fresh NI-02 output directory')
        cfg=config.read_text()
        from .prepare import configure
        require(cfg==configure(manifest['config']),'input config')
        cfg=re.sub('^(?:# )?CONFIG_DEBUG_INFO.*$', '',cfg,flags=re.M)
        cfg=cfg.replace('CONFIG_LOCALVERSION="-gs101"','CONFIG_LOCALVERSION="-gs101-a2-'+('diagnostic' if ni02 else profile)+'"')
        cfg+='\nCONFIG_DEBUG_INFO_NONE=y\n'
        stamp=hashlib.sha256(cfg.encode()).hexdigest()
        if (out/'profile-pin').exists():
            require((out/'profile-pin').read_text()==stamp,'new directory required')
        else:
            require(not any(out.iterdir()) and shutil.disk_usage(out).free>3<<30,'empty 3GiB+ staging area required')
            (out/'profile-pin').write_text(stamp)
        (out/'.config').write_text(cfg)
        args=['bwrap','--unshare-all','--new-session','--die-with-parent','--clearenv',
              '--ro-bind','/usr','/usr','--symlink','usr/bin','/bin','--symlink','usr/lib','/lib',
              '--symlink','usr/lib','/lib64','--dev','/dev','--proc','/proc','--tmpfs','/tmp',
              '--ro-bind',NDK,'/llvm','--ro-bind',SOURCE,'/linux','--tmpfs','/linux/.git',
              '--bind',out,'/out','--chdir','/linux','--setenv','PATH','/usr/bin:/llvm/bin:/tools',
              '--setenv','LC_ALL','C','--setenv','HOME','/tmp','--setenv','KBUILD_BUILD_TIMESTAMP','@0']
        if reference_cert:
            # Rebuild in an empty tree with the original module signing identity.
            # Only the kernel sandbox can see the original key at this path.
            reference=ROOT.parents[1]/'kbuild-reference'
            require(ni02 and out.resolve()!=reference.resolve() and
                    out.resolve().is_relative_to(reference.parent.resolve()),'NI-02 rebuild directory')
            require((reference/'profile-pin').read_text()==stamp,'different module profile')
            key=reference/'certs/signing_key.pem'
            require(key.is_file() and not key.is_symlink() and not key.stat().st_mode&0o077,'module signing input')
            for name in ('x509.genkey','.signing_key.pem.cmd','signing_key.pem'):
                source=reference/'certs'/name
                require(source.is_file() and not source.is_symlink(),'module signing metadata')
                args+=['--ro-bind',source,'/out/certs/'+name]
        if objects and not Path('/usr/bin/bc').exists():
            bc=Path(os.environ.get('ORIOLE_BC',SOURCE.parent/'diagnostic-inputs/bc'))
            require(hashlib.sha256(bc.read_bytes()).hexdigest()=='47b8f03536b5da0f5d5bf15d572ada3842b0e217a82eeb4bb0315cf7aef57dd9','bc pin')
            args+=['--ro-bind',bc,'/tools/bc']
        if diff:
            (tmp/'CHANGELOG.md').write_bytes(subprocess.check_output(['git','show',pin+':CHANGELOG.md'],cwd=SOURCE))
            args+=['--ro-bind',tmp/'CHANGELOG.md','/linux/CHANGELOG.md']
        args+=['--ro-bind','/etc/ssl/openssl.cnf','/etc/ssl/openssl.cnf','--setenv','KBUILD_BUILD_VERSION','1']
        targets=[]
        require(not nd45 or profile=='diagnostic' or ni02,'ND45 requires diagnostic profile')
        series=patches(nd45)
        if ni02:
            series += [ROOT/'lab/interactive/kernel'/('ni02-'+tag+'.patch') for tag in ('gpu','power')]
        for patch in series:
            for line in patch.read_text().splitlines():
                if not line.startswith('--- a/'):
                    continue
                p=Path(line[6:])
                require(not p.is_absolute() and '..' not in p.parts,'patch path')
                (tmp/p).parent.mkdir(parents=True,exist_ok=True)
                if (tmp/p).exists():
                    continue
                shutil.copyfile(SOURCE/p,tmp/p)
                args+=['--ro-bind',tmp/p,Path('/linux')/p]
                if p.suffix=='.c':
                    targets.append(str(p.with_suffix('.o')))
            subprocess.run(['git','apply','--whitespace=error',patch],cwd=t,check=True)
        args+=['make','-k','-s','-j9' if reference_cert else '-j6' if ni02 else '-j10','O=/out','ARCH=arm64','LLVM=1','LD=/llvm/bin/ld.lld','HOSTCC=gcc','HOSTCXX=g++','KBUILD_BUILD_VERSION=1','KBUILD_BUILD_USER=pmos','KBUILD_BUILD_HOST=oriole']
        subprocess.run(args+['olddefconfig'],check=True)
        if config.parent.name=='linux-postmarketos-gs101' and (config.parent.parent/'profile.json').exists():
            from .prepare import audit_config
            import json
            audit_config((out/'.config').read_text(),json.loads((config.parent.parent/'profile.json').read_text())['config'])
        audit_config((out/'.config').read_text(),manifest['config'])
        require('CONFIG_DEBUG_INFO_NONE=y' in (out/'.config').read_text(),'compact build')
        print('olddefconfig',hashlib.sha256((out/'.config').read_bytes()).hexdigest(),flush=True)
        if ni02:
            subprocess.run(args+['drivers/power/supply/max77759_fg_model.i'],check=True)
        for group in [['Image','exynos/google/gs101-oriole.dtb','modules']]:
            subprocess.run(args+group,check=True)
        print('kernel, oriole dtb and modules built',flush=True)
        if profile=='development':
            wlan=SOURCE.parent/'bcmdhd-gs101'
            require(subprocess.check_output(['git','rev-parse','HEAD'],cwd=wlan,text=True).strip()=='fecace473f446620fde4786d2c2341e4d42e68f0','bcmdhd pin')
            require(not subprocess.check_output(['git','status','--porcelain','--ignored'],cwd=wlan),'dirty bcmdhd')
            w=out/'wifi-src'
            if not w.exists():
                shutil.copytree(wlan,w,ignore=shutil.ignore_patterns('.git'))
            opts=['M=/out/wifi-src','BCMDHD_ROOT=/out/wifi-src']
            subprocess.run(args+opts+['modules'],check=True)
        ins=['INSTALL_MOD_PATH=/out/modules-root','INSTALL_MOD_STRIP=1','modules_install']
        subprocess.run(args+ins,check=True)
        if profile=='development':
            subprocess.run(args+opts+ins,check=True)
if __name__=='__main__':
    require(sys.argv[3:] in ([],['--nd45-a2']), 'unknown kernel option')
    check(Path(sys.argv[1]),True,Path(sys.argv[2]),nd45=bool(sys.argv[3:]))
