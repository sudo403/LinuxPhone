#!/bin/bash
# NI-05.2. Каждый профиль получает собственные .config, generated/ и O=.
set -euo pipefail
umask 077
n=$(dirname "$(realpath "$0")")
p=$(realpath "$n/../../../..")
here=$n/../oriole-safe-a2/lab/interactive/ni04
w=$(realpath "${2:?temporary build directory}")
k=$p/work/ni0441/linux
ref=$p/work/ni02/kbuild-reference
ndk=/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64
config=$p/outputs/oriole-interactive-04.4.1/kernel.config
case "$1" in physical|rescue|storage-probe|wifi-probe|media) ;; *) exit 2;; esac
out=$w/$1
mkdir "$out"
(
 cd "$k"
 [[ ! -e include/generated && ! -e arch/arm64/include/generated && ! -e include/config ]]
 [[ -z $(find . -type f \( -name '*.o' -o -name '*.a' -o -name '*.ko' -o -name '*.cmd' -o -name .config -o -name vmlinux \) -print -quit) ]]
 find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum
 find . -type l -printf '%p -> %l\n' | LC_ALL=C sort | sha256sum
 sha256sum < "$config"
) > "$out.inputs"
cmp "$here/kernel.inputs" "$out.inputs"
cp "$config" "$out/.config"
mkdir "$out/certs"
bind=(--ro-bind "$ref/certs/signing_key.pem" /out/certs/signing_key.pem)
cfg(){ "$k/scripts/config" --file "$out/.config" "$@"; }
extra=(exynos/google/gs101-oriole.dtb)
case "$1" in
 physical) extra+=(modules drivers/power/supply/max77759_fg_model.i);;
 rescue|storage-probe)
  if [[ $1 == rescue ]]; then cfg -d DRM_PANFROST; else cfg -d DRM -d FB; fi
  cfg -d SOUND -d MEDIA_SUPPORT -d WLAN -d BT -d CFG80211 -d WIRELESS -d USB_VIDEO_CLASS -d HID -d USB_NET_DRIVERS -d INFINIBAND -d NET_VENDOR_BROADCOM -d NET_VENDOR_INTEL -d ETHERNET -d NETFILTER -d SQUASHFS -d OVERLAY_FS -d EXT4_FS -d BTRFS_FS -d XFS_FS -d F2FS_FS -d PCI -d USB_STORAGE -d BLK_DEV_SD
  if [[ $1 == storage-probe ]]; then
    overlay=$out.overlay
    mkdir "$overlay"
    bash "$n/storage/prepare.sh" "$k" "$out/.config" "$overlay"
    while read -r file; do
      test -f "$k/$file"
      bind+=(--ro-bind "$overlay/$file" "/linux/$file")
    done < <(cd "$overlay"; find . -type f -printf '%P\n' | sort)
  fi;;
 media)
  cfg -m VIDEO_IMX386 -m VIDEO_S5KGN1 -m VIDEO_AK7377
  extra+=(modules)
  dt=arch/arm64/boot/dts/exynos/google/gs101-oriole.dts
  cat "$k/$dt" "$n/media/isolate.dtsi" > "$out.dts"
  bind+=(--ro-bind "$out.dts" "/linux/$dt");;
 wifi-probe)
  cfg -e BT -e BT_RFCOMM -e BT_BREDR -e CRYPTO_CMAC -e CRYPTO_LIB_SHA256 -e BT_LE -e BT_HIDP -e UHID -e BT_HCIUART -e BT_HCIUART_BCM -d BT_HCIUART_QCA -d BT_HCIUART_LL -d BT_HCIUART_MRVL -e PCIE_GS101 -e CFG80211 -e RFKILL -e WLAN_VENDOR_BROADCOM
  extra+=(modules_prepare)
  bash "$n/wifi/source.sh" "$p" "$out.dhd"
  dt=arch/arm64/boot/dts/exynos/google/gs101-oriole.dts
  overlay=$out.overlay
  mkdir "$overlay"
  bash "$n/bluetooth/prepare.sh" "$k" "$overlay"
  for file in drivers/bluetooth/{btbcm,hci_bcm}.c; do
    bind+=(--ro-bind "$overlay/$file" "/linux/$file")
  done
  cat "$k/$dt" > "$out.dts"
  printf '\n&pcie_0 { status = "disabled"; };\n' >> "$out.dts"
  (cd "$overlay"; sha256sum drivers/bluetooth/*.c) > "$out.patch-hashes"
  bind+=(--bind "$out.dhd" /dhd --ro-bind "$out.dts" "/linux/$dt")
  ;;
esac
run(){
 bwrap --unshare-all --new-session --die-with-parent --clearenv --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib /lib64 --dev /dev --proc /proc --tmpfs /tmp --ro-bind "$ndk" /llvm --ro-bind "$k" /linux --bind "$out" /out --chdir /linux --setenv CCACHE_DISABLE 1 --setenv PATH /usr/bin:/llvm/bin:/tools --setenv LC_ALL C --setenv HOME /tmp --setenv KBUILD_BUILD_TIMESTAMP @0 --ro-bind "$p/work/bc" /tools/bc "${bind[@]}" --ro-bind /etc/ssl/openssl.cnf /etc/ssl/openssl.cnf make -j"${JOBS:-10}" CONFIG_MODULE_SIG_KEY=/out/certs/signing_key.pem O=/out ARCH=arm64 LLVM=1 LD=/llvm/bin/ld.lld HOSTCC=gcc HOSTCXX=g++ KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=pmos KBUILD_BUILD_HOST=oriole "$@"
}
run olddefconfig
for key in USB_CONFIGFS_ACM GS101_ACPM_TMU BATTERY_MAX77759_FG_MODEL CHARGER_MAX77759 MODULE_SIG_FORCE CPU_FREQ_DEFAULT_GOV_SCHEDUTIL;do
 grep -qx "CONFIG_$key=y" "$out/.config" || { echo "missing $key";exit 1; }
done
if [[ $1 != storage-probe ]] && grep -E '^CONFIG_.*UFS.*=[ym]' "$out/.config";then exit 1;fi
if [[ $1 != wifi-probe ]] && grep -E '^CONFIG_PCIE_GS101=[ym]' "$out/.config";then exit 1;fi
if [[ $1 == physical ]];then cmp "$config" "$out/.config";fi
if [[ $1 == rescue || $1 == storage-probe ]];then
 if grep -E '^CONFIG_(DRM_PANFROST|BLK_DEV_SD)=[ym]' "$out/.config";then exit 1;fi
fi
if [[ ${3:-} == --config-only ]]; then exit 0; fi
run Image "${extra[@]}"
if [[ $1 == media ]]; then run INSTALL_MOD_PATH=/out/install DEPMOD=true modules_install; fi
sha256sum "$out/arch/arm64/boot/Image"
if [[ $1 == wifi-probe ]];then
 grep -qx CONFIG_PCIE_GS101=y "$out/.config"
 # Only use symbols that this very vmlinux provides. The probe must not
 # rely on any unshipped modules or imports from a different GS101 build.
 cp "$out/vmlinux.symvers" "$out/Module.symvers"
 run M=/dhd KERNEL_SRC=/linux BCMDHD_ROOT=/dhd modules
 run M=/dhd KERNEL_SRC=/linux BCMDHD_ROOT=/dhd INSTALL_MOD_PATH=/out/install DEPMOD=true modules_install
fi
if [[ $1 == physical ]];then
 cp "$out.inputs" "$w/inputs.sha256"
 (cd "$out"; sha256sum .config include/generated/autoconf.h vmlinux arch/arm64/boot/Image arch/arm64/boot/dts/exynos/google/gs101-oriole.dtb drivers/gpu/drm/panfrost/*.o) > "$w/physical.sha256"
 python3 -B "$here/layout.py" "$out"
fi
