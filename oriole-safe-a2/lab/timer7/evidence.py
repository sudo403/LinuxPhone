"""Check the factory ABL dispatch targets and built-in/module boundary offline."""
import hashlib,os,re
from pathlib import Path
from subprocess import check_output
def path(k): return Path(os.environ[k])
def need(ok):
    if not ok: raise SystemExit('unexpected evidence')
w,k,v,h=map(path,('W','K','V','H'))
a=(w/'abl').read_bytes()
sha=hashlib.sha256(a).hexdigest()
need(sha=='119f76955aae765b6ac000d13502661397ed71ffa430d938b2c1481de136b4be')
print('A2 ABL',sha)
for table,base,target,string in [(0x10c66a,0x90d4,0x9254,0xfc4d0),(0x10c753,0xadfc,0xaf8c,0x1085a1)]:
    branch=base+4*a[table+0xcbea-0xcbca]
    need(branch==target)
    print('0xcbea',hex(branch),hex(string),a[string:string+64].split(b'\0')[0])
for f,g in [('before','now'),('android','after')]:
    need((h/(f+'.json')).read_bytes()==(h/(g+'.json')).read_bytes())
    print(f,'==',g)
cfg=(v/'kernel.config').read_text()
for name in ('EXYNOS_MBOX','EXYNOS_ACPM_PROTOCOL','MFD_SEC_ACPM','USB_DWC3_EXYNOS','USB_DWC3_GOOGLE','USB_DWC3_DUAL_ROLE','PHY_EXYNOS5_USBDRD','TYPEC_TCPCI_MAXIM','USB_ROLE_SWITCH','REGULATOR_MAX20339_OTG','USB_CONFIGFS_ACM','USB_F_ACM','USB_U_SERIAL','DRM_SIMPLEDRM','DRM_FBDEV_EMULATION','FRAMEBUFFER_CONSOLE','VT_CONSOLE','NULL_TTY','DRM_GS101','DRM_PANEL_SAMSUNG_S6E3FC3'):
    print(re.search(r'^CONFIG_'+name+'=[ym]$',cfg,re.M)[0])
aliases=next((k/'modules-root/lib/modules').glob('*/modules.alias')).read_text()
print(next(line for line in aliases.splitlines() if 'google,gs101-mbox ' in line))
dt=check_output([k/'scripts/dtc/dtc','-qqq','-I','dtb','-O','dts',v/'gs101-oriole.dtb'],text=True)
for line in dt.splitlines():
    if any(tok in line for tok in ('gs101-mbox','mboxes = <0x11>','phandle = <0x11>','gs101-acpm-ipc','simple-framebuffer','vci-supply','vddi-supply','gs101-dwusb3','gs101-usb31drd-phy','gs101-wdt','timeout-sec','gs101-reboot','arm,psci-1.0')):
        print(line.strip())
