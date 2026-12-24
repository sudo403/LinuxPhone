"""Post-link checks for the first boot. No target access."""
import re, os, json, subprocess as sp
from pathlib import Path
from safe.installer import require, digest
from safe.prepare import audit_config
from safe.check_modules import verify
P,F,K,O=[Path(os.environ[s]) for s in ('P','F','K','O')]
REL='7.3.10-gs101-a2-diagnostic'

def audit():
    cfg=(K/'.config').read_text()
    require((K/'include/config/kernel.release').read_text().strip()==REL,'release')
    audit_config(cfg,json.loads((F/('profiles/ni02.json' if os.environ.get('NI02')=='1' else 'profiles/diagnostic.json')).read_text())['config'])
    require(not re.search(r'^CONFIG_\w*UFS\w*=[my]$',cfg,re.M),'UFS option')
    for opt in ('USB_DWC3_EXYNOS','PHY_EXYNOS5_USBDRD','USB_DWC3_DUAL_ROLE',
                'USB_ROLE_SWITCH','USB_CONFIGFS','USB_F_ACM','USB_U_SERIAL',
                'TYPEC_TCPM','TYPEC_TCPCI','TYPEC_TCPCI_MAXIM','USB_XHCI_HCD',
                'USB_XHCI_PLATFORM','USB_XHCI_PCI','HID_GENERIC','USB_HID','INPUT_EVDEV'):
        require(f'CONFIG_{opt}=y\n' in cfg, opt)
    print('diagnostic Kconfig and built-in USB dependencies OK')
    print('UFS settings', [s for s in cfg.splitlines() if 'UFS' in s])
    # UFS clock gates and power-domain names in shared SoC tables are not drivers.
    for root in ('drivers/ufs','drivers/phy/samsung'):
        for f in (K/root).rglob('*.o'):
            require(root!='drivers/ufs' and 'ufs' not in f.name.lower(),str(f))
    names=re.compile(r'(?i)(?:drivers/ufs/|ufs[-_](?:exynos|samsung)|(?:exynos|gs101|samsung)[-_]ufs|ufshcd|ufsbsg|ufshci|ufs[-_]phy|ufs[-_]core|google,gs101-ufs|jedec,ufs)')
    for name in ['modules.builtin','modules.order','modules.builtin.modinfo','Module.symvers','System.map']:
        content=(K/name).read_bytes().decode('latin1')
        found=names.search(content)
        require(not found, name+' '+str(found))
    for file in ['vmlinux','arch/arm64/boot/Image']:
        contents=(K/file).read_bytes()
        for sym in (b'google,gs101-ufs', b'ufshcd_probe_hba', b'ufshcd_init', b'ufs_exynos_probe',
                    b'samsung_ufs_phy_probe', b'jedec,ufs-2.0'):
            require(sym not in contents,file+' '+str(sym))
        for sym in (b'google,gs101-dwusb3',b'google,gs101-usb31drd-phy'):
            require(sym in contents,file+' missing '+str(sym))
        print(file,len(contents),digest(contents))
    mods=K/'modules-root/lib/modules'/REL
    for name in ('modules.alias','modules.dep','modules.builtin','modules.builtin.modinfo'):
        require(not names.search((mods/name).read_bytes().decode('latin1')),name)
    blobs=sorted(mods.rglob('*.ko*'))
    require(all(p.name.endswith('.ko.zst') and not names.search(str(p)) for p in blobs),'module file')
    require(not list((K/'drivers/ufs').rglob('*.ko')),'UFS module')
    print('UFS controller and PHY absent from linked objects, module manifests, aliases, symbols and runtime image')
    print('Installed modules',len(blobs))
    verify(K, diagnostic=True)
if __name__=='__main__':
    audit()
