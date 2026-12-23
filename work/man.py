import json
from pathlib import Path
base={k:'y' for k in 'IPV6 NETFILTER_NETLINK MULTIPLEXER MAILBOX HARDENED_USERCOPY HARDENED_USERCOPY_DEFAULT_ON SECURITY_LANDLOCK SECCOMP SECCOMP_FILTER NAMESPACES SECURITY_YAMA MODULE_SIG MODULE_SIG_ALL DEBUG_FS_ALLOW_NONE THERMAL GS101_ACPM_TMU BLK_DEV_INITRD RD_GZIP USB_DWC3 USB_DWC3_GOOGLE FRAMEBUFFER_CONSOLE DRM_SIMPLEDRM TOUCHSCREEN_ST_FTS_V521_SPI'.split()}
base.update({k:'n' for k in 'TH​ERMAL_EMULATION DEVMEM DEBUG_FS_ALLOW_ALL SPI_SPIDEV I2C_CHARDEV CHR_DEV_SG SCSI_UFS_BSG INPUT_GOODIX_FP HAPTICS_CS40L2X TRUSTY TRUSTY_VIRTIO_IPC RPMB RTC_SYSTOHC SUSPEND'.replace('\u200b','').split()})
base.update(PANIC_TIMEOUT='0',SND_SOC_CS35L41_SPI='m')
for i,name in enumerate(['diagnostic','development','hardened']):
 cfg=base.copy()
 packages=['linux-postmarketos-gs101']
 allow=['console','usb-enumeration','display','touch','thermal-read']
 limitations=['No physical authorization','No deep sleep','No Trusty, Weaver, GNSS, camera, haptics or cellular services']
 if not i:
    cfg.update({k:'n' for k in 'SCSI_UFSHCD SCSI_UFS_EXYNOS PCIE_GS101 GSA_AOC AOC_DRIVER VIDEO_S5KGN1 VIDEO_IMX386 EEPROM_AT24 USB_STORAGE'.split()})
    packages+=['busybox-static']
    limitations+=['No modules in initramfs','No SSH, network or persistent root']
 else:
    packages+='device-google-oriole soc-google-gs101 oriole-system postmarketos-ui-phosh oriole-phosh mesa-dri-gallium'.split()
    allow+=['gpu','usb-host','wifi-managed','bluetooth','qualified-encrypted-root']
    cfg.update(SCSI_UFS_EXYNOS='y',DRM_GS101='m')
    if i==1:
        packages+='openssh build-base gdb strace oriole-sensors'.split()
        allow+=['sensors-ro-calibration']
        limitations+=['SSH disabled until host and client keys enrolled','No raw debug devices']
    else:
        cfg.update(MODULE_SIG_FORCE='y',LOCK_DOWN_KERNEL_FORCE_INTEGRITY='y',LOCK_DOWN_KERNEL_FORCE_NONE='n',SECURITY_LOCKDOWN_LSM='y',SECURITY_SELINUX_DEVELOP='n')
        packages+=['cryptsetup']
        limitations+=['Release blocked until module signing, verified updates, LUKS unlock and enforcing policy are qualified']
 data=dict(name=name,packages=packages,config=cfg,allow=allow,limitations=limitations,release=False,deny=['raw-slot','boot-lu','eeprom','rpmb','titan','persist-rw','automatic-reboot','flash'])
 Path('profiles/'+name+'.json').write_text(json.dumps(data,sort_keys=True,indent=2)+'\n')
