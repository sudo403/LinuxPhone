"""Verify signed modules against the embedded certificate and compare the device tree."""
from pathlib import Path
import fcntl, hashlib, os, json, subprocess as sp, struct, tempfile
w=Path(__file__).resolve().parents[2]
p=w.parents[1]
lock=os.open(p,os.O_RDONLY)
fcntl.flock(lock,fcntl.LOCK_SH|fcntl.LOCK_NB)
os.umask(0o077)
b=Path((w/'native.path').read_text().strip())
k=b/'out'
rel=(k/'include/config/kernel.release').read_text().strip()
out=p/'outputs/oriole-interactive-06.0/native'
out.mkdir(exist_ok=True)
root=b/'stage/usr'
mods=root/'lib/modules'/rel
def check(cond, name):
    if not cond:
        raise ValueError(name)
def run(*args, data=None):
    return sp.check_output(args,input=data)
check(rel=='7.3.11-gs101-r339-ni060',rel)
dt=k/'arch/arm64/boot/dts/exynos/google/gs101-oriole.dtb'
apk=p/'work/dependencies/oriole-packages/aarch64/linux-postmarketos-gs101-7.3.11-r339.apk'
check(dt.read_bytes()==run('tar','--warning=no-unknown-keyword','-Oxzf',apk,'boot/dtbs/exynos/google/gs101-oriole.dtb'),'DTB')
cfg=(k/'.config').read_text().splitlines()
for item in 'DRM_PANFROST SCSI_UFS_EXYNOS PHY_SAMSUNG_UFS MODULE_SIG_FORCE SQUASHFS_ZSTD USB_CONFIGFS_NCM GS101_ACPM_TMU'.split():
    check(f'CONFIG_{item}=y' in cfg,item)
for f in ['build','source']:
    if (mods/f).is_symlink():
        (mods/f).unlink()
proc=sp.run(['depmod','-a','-e','-F',k/'System.map','-b',root,rel],capture_output=True,check=True)
check(not proc.stderr,proc.stderr[:1200])
table={}
with tempfile.TemporaryDirectory(dir=w) as tmp:
    tmp=Path(tmp)
    pem=tmp/'cert'
    pem.write_bytes(run('openssl','x509','-inform','DER','-in',k/'certs/signing_key.x509'))
    for f in sorted(mods.rglob('*.ko.zst')):
        s=run('zstd','-qdc',f)
        marker=b'~Module signature appended~\n'
        check(s.endswith(marker),f)
        end=len(s)-len(marker)-12
        size=struct.unpack('>I',s[end+8:end+12])[0]
        check(0<size<end and s[end+2]==2,f)
        (tmp/'content').write_bytes(s[:end-size])
        sp.run(['openssl','cms','-verify','-binary','-inform','DER','-nointern','-certfile',pem,
                '-noverify','-content',tmp/'content','-out','/dev/null'],input=s[end-size:end],
               check=True,capture_output=True)
        check(run('modinfo','-F','vermagic',f).decode().split()[0]==rel,f)
        table[str(f.relative_to(mods))]=hashlib.sha256(f.read_bytes()).hexdigest()
check(len(table)>300,'modules')
for name in 'gs101_drm exynos_mailbox gsa_aoc panel_samsung_s6e3fc3 bcmdhd4389 cpif s2mpg11_thermal pcie_gs101'.split():
    check(b'insmod' in run('modprobe','-C','/dev/null','-d',root,'-S',rel,'--show-depends',name),name)
(out/'modules.json').write_text(json.dumps(table,indent=2)+'\n')
(out/'kernel.config').write_bytes((k/'.config').read_bytes())
(out/dt.name).write_bytes(dt.read_bytes())
(out/'Image').write_bytes((k/'arch/arm64/boot/Image').read_bytes())
print('PASS',rel,len(table),'CMS signatures, vermagic, depmod, DTB')
