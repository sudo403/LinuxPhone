"""Generate separate v4 candidates and prove the signed boot round trip."""
from pathlib import Path
import os, fcntl, sys, hashlib, shutil, tempfile, json, struct
sys.path.insert(0,str(Path(__file__).resolve().parent))
from early import w,p,b,out,rel,sha,run,make
sys.path.insert(0,str(w/'src/ni050/rescue'))
from build import avb,require,align
base=p/'work/dependencies/rescue-base'

def pack(dest,mode,slot):
    dest.mkdir()
    image=out/'native/Image'
    dt=out/'native/gs101-oriole.dtb'
    key=avb/'private/ram-probe.pem'
    pub=base/'test-public.pem'
    require(not key.is_symlink() and not key.stat().st_mode&0o077 and
            run('openssl','pkey','-in',key,'-pubout')==pub.read_bytes(),'local test signing key')
    tool=[sys.executable,avb/'avb/avbtool.py']
    require(run('git','-C',avb/'avb','rev-parse','HEAD').strip()==b'0008bdd99e5fb385dfdc1d94c84e065eed271fc9','avbtool')
    run('git','-C',avb/'avb','diff','--quiet','HEAD','--','avbtool.py')
    init,ram=make(mode,slot)
    generic=dest/'generic.cpio.lz4'
    generic.write_bytes(ram)
    boot=dest/'boot.img'
    vendor=dest/'vendor_boot.img'
    bc=dest/'bootconfig'
    bc.write_text(f'oriole.mode = "{mode}"\noriole.release = "{rel}"\n')
    recipe=w/'donor/pmaports-oriole/device/device-google-oriole/kernel-cmdline.conf'
    cmd=['rdinit=/init','oops=panic','panic=5','module.sig_enforce=1','bootconfig','log_buf_len=4M']
    for line in recipe.read_text().splitlines():
        if line and not line.startswith(('#','max17042_battery.')):
            if mode!='installed' and line.startswith(('mem_sleep_default','exynos_pmu.','gs101_drm.hibernation')):
                continue
            cmd.append(line)
    cmd.append('max17042_battery.gs101_speichern=0')
    command=' '.join(cmd)
    kernel=run('lz4','-ql9c',image)
    with tempfile.TemporaryDirectory(dir=dest) as temp:
        t=Path(temp)
        (t/'kernel').write_bytes(kernel)
        run('mkbootimg','--header_version','4','--pagesize','2048','--base','0x10000000',
            '--kernel_offset','0x8000','--ramdisk_offset','0x1000000','--dtb_offset','0x1f00000',
            '--tags_offset','0x100','--kernel',t/'kernel','--dtb',dt,'--cmdline',command,
            '--ramdisk',generic,'--vendor_ramdisk',base/'vendor.cpio.lz4','--vendor_bootconfig',bc,
            '--output',boot,'--vendor_boot',vendor)
        raw=boot.read_bytes()
        require(raw[4096:]==align(kernel,4096)+align(ram,4096),'boot contents')
        run(*tool,'add_hash_footer','--image',boot,'--partition_size','67108864','--partition_name','boot',
            '--hash_algorithm','sha256','--algorithm','SHA256_RSA4096','--key',key,
            '--salt',hashlib.sha256(raw).hexdigest(),'--rollback_index','1791158400',
            '--rollback_index_location','0','--flags','0')
        run(*tool,'verify_image','--image',boot,'--key',pub)
        require(boot.stat().st_size==67108864 and vendor.stat().st_size<=67108864,'size')
        for f in (boot,vendor):
            require(struct.unpack_from('<I',f.read_bytes(),40 if f==boot else 8)==(4,), 'header')
            run('unpack_bootimg','--boot_img',f,'--out',t/f.stem)
        require(run('lz4','-qdc',t/'boot/kernel')==image.read_bytes(),'kernel')
        require(run('cpio','--quiet','-i','--to-stdout','init',data=run('lz4','-qdc',t/'boot/ramdisk'))==init,'init')
        for file,ref in [('boot/ramdisk',generic),('vendor_boot/dtb',dt),('vendor_boot/bootconfig',bc),
                         ('vendor_boot/vendor_ramdisk00',base/'vendor.cpio.lz4')]:
            require(sha(t/file)==sha(ref),file)
    if mode!='installed':
        shutil.copyfile(base/'ram-overlays.img',dest/'ram-overlays.img')
    pins={x.name:[sha(x),x.stat().st_size] for x in sorted(dest.glob('*.img'))}
    (dest/'images.json').write_text(json.dumps(pins,indent=2)+'\n')
    print('PASS',mode,slot,len(kernel),len(ram),sha(boot),flush=True)
    return pins

if __name__=='__main__':
    os.umask(0o077)
    lock=os.open(p,os.O_RDONLY)
    fcntl.flock(lock,fcntl.LOCK_SH|fcntl.LOCK_NB)
    run(p/'nura-clean','--check','--need-gib','2','--destination',out)
    for profile in sys.argv[1:]:
        dest=out/profile
        mode,_,slot=profile.partition('-')
        require(profile in ('installed-A','installed-B','live','ufs'),'profile')
        with tempfile.TemporaryDirectory(dir=w) as tmp:
            t=Path(tmp)
            first=pack(t/'first',mode,slot or 'A')
            require(pack(t/'second',mode,slot or 'A')==first,'repeat')
            dest.mkdir(exist_ok=True)
            for f in (t/'first').iterdir():
                os.replace(f,dest/f.name)
