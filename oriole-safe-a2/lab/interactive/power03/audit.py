"""Read-only offline checks against the unpacked ARM64 rootfs and build tree."""
from pathlib import Path
import hashlib
import json
import re
import subprocess
import sys

k,root,index=map(Path,sys.argv[1:])
cfg=(k/'.config').read_text()
for sym in ('CONFIG_MODULE_SIG_FORCE=y','CONFIG_DEBUG_FS_ALLOW_NONE=y','CONFIG_BATTERY_MAX77759_FG_MODEL=y'):
    assert sym in cfg.splitlines(),sym
assert not re.search(r'^CONFIG_(PCIE_GS101|NVMEM_SYSFS|I2C_CHARDEV|DEVMEM|.*UFS.*)=[ym]$',cfg,re.M)
dtb=k/'arch/arm64/boot/dts/exynos/google/gs101-oriole.dtb'
dts=subprocess.check_output([k/'scripts/dtc/dtc','-qqq','-I','dtb','-O','dts',dtb],text=True)
for term in ('shunt-resistor-micro-ohms = <0x1388>', 'brcm,bcm4389-bt','android,bcmdhd_wlan','pcie@14520000'):
    assert term in dts,term
modules=root/'usr/lib/modules'
assert not any(re.match(r'(hci_uart|btbcm|bcmdhd.*|ufs.*)\.ko',m.name) for m in modules.rglob('*.ko*'))
for mask in ('fwupd.service','power-profiles-daemon.service','bluetooth.service','systemd-rfkill.service',
             'wpa_supplicant.service','suspend.target','hibernate.target'):
    assert (root/'etc/systemd/system'/mask).readlink()==Path('/dev/null'),mask
assert (root/'etc/udev/rules.d/60-autosuspend.rules').readlink()==Path('/dev/null')
assert 'ProtectKernelTunables=yes' in (root/'etc/systemd/system/upower.service.d/80-nura.conf').read_text()
print('NI-03 kernel, shunt, DT and offline service checks passed')
files=json.loads(index.read_text())['items']
for name in ('bcmdhd.cal','bcmdhd.cal_ROW','bcmdhd_clm.blob','bcmdhd_clm.blob_ROW',
             'fw_bcmdhd.bin','brcm/BCM.hcd'):
    expected=files['vendor:/firmware/'+name][0]
    path=root/'usr/lib/firmware'/name.replace('BCM.hcd','BCM4389C1.google,gs101-oriole.hcd')
    assert hashlib.sha256(path.read_bytes()).hexdigest()==expected,name
    print(name,expected)
fw=root/'usr/lib/firmware'
assert b'4389c1-roml/config_pcie_release2 Version=20.101.91' in (fw/'fw_bcmdhd.bin').read_bytes()
blob=(fw/'brcm/BCM4389C1.google,gs101-oriole.hcd').read_bytes()
at=0
ops=[]
while at<len(blob):
    assert at+3<=len(blob)
    ops.append(int.from_bytes(blob[at:at+2],'little'))
    at+=3+blob[at+2]
assert at==len(blob) and ops==[0xfc4c]*3038+[0xfc4e]
print('WLAN firmware C1 20.101.91, HCD command framing and opcode set OK')
