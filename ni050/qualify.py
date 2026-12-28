"""Inspect effective trees and objects from a fresh O=, keep symbols out of kits."""
from pathlib import Path
import hashlib
import json
import re
import shutil
import subprocess as sp
import sys

n=Path(__file__).resolve().parent
w=n.parents[1]
p=w.parents[1]
o=p/'outputs/oriole-interactive-05.2'
src=n.parent/'oriole-safe-a2/lab/interactive'


def require(cond,msg):
    if not cond:
        raise ValueError(msg)


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def inspect(k):
    profile=k.name
    desktop=profile=='physical'
    wifi=profile=='wifi-probe'
    storage=profile=='storage-probe'
    require(profile in ('physical','rescue','storage-probe','wifi-probe','media'),'profile')
    pins=k.parent/('inputs.sha256' if desktop else profile+'.inputs')
    require(pins.read_bytes()==(src/'ni04/kernel.inputs').read_bytes(),'input mismatch')
    manifest=['.config','include/generated/autoconf.h','vmlinux','arch/arm64/boot/Image',
              'arch/arm64/boot/dts/exynos/google/gs101-oriole.dtb','System.map','modules.builtin']
    cfg=(k/'.config').read_text()
    auto=(k/'include/generated/autoconf.h').read_text().splitlines()
    builtin=(k/'modules.builtin').read_text()
    members=set(sp.check_output(['/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-ar','t','vmlinux.a'],cwd=k,text=True).splitlines())
    dt=sp.check_output([k/'scripts/dtc/dtc','-qq','-I','dtb','-O','dts',k/manifest[4]],text=True)
    for name in ['ufs@14700000','phy@14704000','regulator-1']:
        block=re.findall(r'\s'+name+r' \{([^{}]*)\};',dt)
        require(len(block)==1 and ('status = "'+('okay' if storage and name!='regulator-1' else 'disabled')+'";') in block[0],name)
    flags=dict(USB_CONFIGFS_ACM=True,MODULE_SIG_FORCE=True,GS101_ACPM_TMU=True,
               BATTERY_MAX77759_FG_MODEL=True,CHARGER_MAX77759=True,DEVFREQ_THERMAL=True,
               CPU_FREQ_DEFAULT_GOV_SCHEDUTIL=True,DRM_PANFROST=desktop or wifi or profile=='media',
               PCIE_GS101=wifi,SCSI_UFS_EXYNOS=storage,PHY_SAMSUNG_UFS=storage)
    if profile=='rescue':
        flags.update(DRM_GS101=True, DRM_PANEL_SAMSUNG_S6E3FC3=True, DRM_FBDEV_EMULATION=True,
                     KEYBOARD_GPIO=True, INPUT_EVDEV=True, BLK_DEV_SD=False)
    for key,enabled in flags.items():
        key='CONFIG_'+key
        require((key+'=y' in cfg.splitlines())==enabled and
                ('#define '+key+' 1' in auto)==enabled and key+'=m' not in cfg.splitlines(),key)
    if not storage:
        require(not re.search('^CONFIG_.*UFS.*=[ym]$',cfg,re.M),'UFS')
        require('ufs-exynos' not in builtin,'UFS builtin')
    else:
        require('nura,storage-qualification-complete' not in dt,'storage permission property')
        require(b'nura,storage-qualification-complete' in (k/manifest[3]).read_bytes(),'storage gate')
        fragment=(n/'storage/probe.fragment').read_text().splitlines()
        for f in fragment:
            if f.startswith('#'):
                require(not re.search('^'+f.split()[1]+'=[ym]$',cfg,re.M),f)
            else:
                require(f in cfg.splitlines(),f)
    counts={}
    for group,required in [('drivers/gpu/drm/panfrost/',desktop or wifi or profile=='media'),
                           ('drivers/pci/controller/dwc/pcie-gs101-',wifi),
                           ('drivers/ufs/',storage),('drivers/phy/samsung/phy-gs101-ufs',storage)]:
        objects=[x for x in members if x.startswith(group)]
        counts[group]=len(objects)
        require(bool(objects)==required,group)
        for name in sorted(objects):
            obj=k/name
            require(obj.stat().st_mtime_ns>=(k/manifest[1]).stat().st_mtime_ns,name)
            manifest.append(name)
    require('Kernel panic' in sp.check_output(['strings',k/manifest[3]],text=True,errors='replace'),'Image')
    base=w/'symbols'/profile
    base.mkdir(parents=True,exist_ok=True)
    for name in ('System.map','vmlinux','.config'):
        shutil.copyfile(k/name,base/name)
    compilers=[sp.check_output([tool,'--version'],text=True).splitlines()[0] for tool in
               ('clang','gcc','/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/ld.lld')]
    result=dict(profile=profile,toolchain=compilers,hashes={x:digest(k/x) for x in manifest},
                config=flags,objects=counts,source=pins.read_text().splitlines(),tests='PASS')
    (o/'checks'/(profile+'.json')).write_text(json.dumps(result,indent=2)+'\n')
    print(profile,'PASS',counts)


if __name__=='__main__':
    inspect(Path(sys.argv[1]))
