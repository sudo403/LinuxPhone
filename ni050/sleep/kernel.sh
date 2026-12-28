#!/bin/bash
# Tiny ARM64 QEMU virt only. No Exynos config, PCI, SCSI or UFS.
set -euo pipefail
umask 077
here=$(dirname "$(realpath "$0")")
p=$(realpath "$here/../../../../..")
k=$p/work/ni0441/linux
o=$(realpath "$1")
[[ "$o" == /tmp/ni052-pm.* && -d "$o" ]]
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
test -z "$(ls -A "$o")"
run tinyconfig
flags=()
for name in PRINTK TTY SERIAL_AMBA_PL011 SERIAL_AMBA_PL011_CONSOLE RTC_CLASS RTC_INTF_SYSFS \
 RTC_DRV_PL031 PM SUSPEND SUSPEND_FREEZER PM_DEBUG PM_SLEEP_DEBUG PM_SLEEP_SMP \
 DEVTMPFS BLK_DEV_INITRD RD_GZIP BINFMT_ELF PROC_FS SYSFS KALLSYMS KERNEL_GZIP;do flags+=(-e "$name");done
"$k/scripts/config" --file "$o/.config" "${flags[@]}" -d INPUT -d VT -d PCI -d SCSI -d HIBERNATION -d RTC_HCTOSYS
run olddefconfig
for name in PRINTK SERIAL_AMBA_PL011_CONSOLE RTC_DRV_PL031 RTC_INTF_SYSFS PM SUSPEND SYSFS BLK_DEV_INITRD; do
 grep -x "CONFIG_$name=y" "$o/.config"
done
if grep -E '^CONFIG_(PCI|SCSI|SCSI_UFSHCD|ARCH_EXYNOS|HIBERNATION)=[ym]' "$o/.config";then exit 1;fi
run Image
sha256sum "$o"/{arch/arm64/boot/Image,.config}
