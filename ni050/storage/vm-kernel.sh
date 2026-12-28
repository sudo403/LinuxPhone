#!/bin/bash
# Dedicated QEMU virt controller. Never applied to an Exynos image.
set -euo pipefail
umask 077
here=$(dirname "$(realpath "$0")")
p=$(realpath "$here/../../../../..")
k=$p/work/ni0441/linux
o=$(realpath "$1")
[[ "$o" == /tmp/ni052-ufs.* && -d "$o" ]]
ndk=/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64
extra=()
run(){
 nice -n 15 bwrap --unshare-all --new-session --die-with-parent --clearenv \
 --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib /lib64 \
 --dev /dev --proc /proc --tmpfs /tmp --ro-bind "$ndk" /llvm --ro-bind "$k" /linux \
 --bind "$o" /out --chdir /linux --setenv CCACHE_DISABLE 1 \
 --setenv PATH /usr/bin:/llvm/bin:/tools --setenv LC_ALL C --setenv HOME /tmp \
 --setenv KBUILD_BUILD_TIMESTAMP @0 --ro-bind "$p/work/bc" /tools/bc "${extra[@]}" \
 make -j2 O=/out ARCH=arm64 LLVM=1 LD=/llvm/bin/ld.lld HOSTCC=gcc HOSTCXX=g++ \
 KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=nura KBUILD_BUILD_HOST=virt "$@"
}
if [[ ${2:-} != --resume ]];then
 test -z "$(ls -A "$o")"
 run tinyconfig
 flags=()
 for name in PRINTK TTY SERIAL_AMBA_PL011 SERIAL_AMBA_PL011_CONSOLE PCI PCI_HOST_GENERIC \
 SCSI SCSI_LOWLEVEL BLOCK SCSI_UFSHCD SCSI_UFSHCD_PCI PM PM_DEVFREQ DEVTMPFS \
 BLK_DEV_INITRD RD_GZIP BINFMT_ELF PROC_FS SYSFS KALLSYMS KERNEL_GZIP;do flags+=(-e "$name");done
 "$k/scripts/config" --file "$o/.config" "${flags[@]}"
 run olddefconfig
fi
overlay=$(mktemp -d "$o/fixture.XXXXXXXX")
bash "$here/prepare.sh" "$k" "$o/.config" "$overlay"
"$k/scripts/config" --file "$o/.config" -d SCSI_UFSHCD_PLATFORM -d PHY_SAMSUNG_UFS -d SCSI_UFS_EXYNOS
# A QEMU PCI endpoint has no DT. Give its software node only the fixed lab geometry.
python3 - "$k/drivers/ufs/host/ufshcd-pci.c" "$overlay/pci.c" <<'PY'
import sys
from pathlib import Path
s=Path(sys.argv[1]).read_text()
needle='\terr = ufshcd_init(hba, mmio_base, pdev->irq);'
assert s.count(needle)==1
s=s.replace(needle,'''	if (pdev->vendor != PCI_VENDOR_ID_REDHAT || pdev->device != 0x0013)
		return -ENODEV;
	{
		static const u64 geom[] = {
			4096,1024,0, 4096,1024,0, 4096,1024,0, 4096,1024,0
		};
		const struct property_entry test[] = {
			PROPERTY_ENTRY_U64_ARRAY("nura,verified-gpt-geometry", geom), {}
		};
		err = device_create_managed_software_node(&pdev->dev, test, NULL);
		if (err)
			return err;
	}
'''+needle)
Path(sys.argv[2]).write_text(s)
PY
extra=(--ro-bind "$overlay/drivers/ufs/core/ufshcd.c" /linux/drivers/ufs/core/ufshcd.c --ro-bind "$overlay/pci.c" /linux/drivers/ufs/host/ufshcd-pci.c)
run olddefconfig
for key in SCSI_UFSHCD_PCI SERIAL_AMBA_PL011_CONSOLE BLK_DEV_INITRD PCI_HOST_GENERIC;do grep -x "CONFIG_$key=y" "$o/.config";done
if grep -E '^CONFIG_(BLK_DEV_SD|SCSI_UFS_BSG|SCSI_UFS_CRYPTO|SCSI_UFS_EXYNOS|SCSI_UFSHCD_PLATFORM|PCIE_GS101|CHR_DEV_SG|BLK_DEV_BSG)=[ym]' "$o/.config";then exit 1;fi
run Image
sha256sum "$overlay/drivers/ufs/core/ufshcd.c" "$o"/{arch/arm64/boot/Image,.config}
