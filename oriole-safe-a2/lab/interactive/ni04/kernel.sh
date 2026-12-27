#!/bin/bash
set -euo pipefail
umask 077
p=$HOME/Apps/LinuxPhone
w=$p/work/ni044
k=$w/linux
ref=$p/work/ni02/kbuild-reference
ndk=/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64
case "$1" in
 physical) old=$p/work/ni042/physical;extra=(exynos/google/gs101-oriole.dtb modules drivers/power/supply/max77759_fg_model.i);;
 virtual) old=$p/work/ni042/virtual;extra=();;
 *) exit 2;;
esac
out=$w/$1
if [[ ! -d $k ]];then cp -a --reflink=auto "$p/work/ni03/linux" "$k"; patch -d "$k" -p1 < "$(dirname "$0")/native.patch"; fi
here=$(realpath "$(dirname "$0")")
if ! patch --dry-run -s -R -f -d "$k" -p1 < "$here/response.patch" >/dev/null 2>&1;then
 patch --dry-run -s -R -f -d "$k" -p1 < "$here/native.patch"
 patch -s -f -d "$k" -p1 < "$here/response.patch"
fi
# Verify both patches together, outside the actual build tree.
audit=$(mktemp -d "$w/check.XXXXXXXX")
(cd "$k"; awk '/^--- a\// { print substr($2,3) }' "$here"/{native,response}.patch |sort -u |xargs cp --parents -t "$audit")
patch -s -R -f -d "$audit" -p1 < "$here/response.patch"
patch --dry-run -s -R -f -d "$audit" -p1 < "$here/native.patch"
cp "$(dirname "$0")/response.h" "$k/drivers/thermal/ni44-response.h"
cp "$(dirname "$0")/cold.h" "$k/drivers/thermal/ni04-cold.h"
python3 -B "$(dirname "$0")/policy.py" --header | cmp - "$(dirname "$0")/limits.h"
cp "$(dirname "$0")/limits.h" "$k/drivers/thermal/ni04-limits.h"
if [[ $1 == physical ]];then
 # Derive the thermal properties from one source. pack.py still requires
 # the pinned NI-04.2 DTB before making any physical kit.
 dt=arch/arm64/boot/dts/exynos/google/gs101-oriole.dts
 python3 -B "$(dirname "$0")/policy.py" --dtsi > "$w/thermal.dtsi"
 cat "$p/work/ni03/linux/$dt" "$w/thermal.dtsi" > "$k/$dt.new"
 mv "$k/$dt.new" "$k/$dt"
fi
if [[ ! -d $out ]]; then
 mkdir "$out"
 rsync -a --exclude='signing_key.pem' --exclude='modules-root' "$old/" "$out/"
fi
opts=(FUSE_FS NF_CONNTRACK NF_NAT NF_TABLES NF_TABLES_INET NFT_CT NFT_NAT NFT_MASQ NFT_REJECT NFT_REJECT_INET NFT_REJECT_IPV4 NFT_REJECT_IPV6)
for opt in "${opts[@]}";do "$k/scripts/config" --file "$out/.config" -e "$opt";done
bind=()
if [[ $1 == physical ]];then bind+=(--ro-bind "$ref/certs/signing_key.pem" /out/certs/signing_key.pem);else
 mkdir -p "$w/vthermal"
 cp -a --reflink=auto "$k/drivers/thermal/." "$w/vthermal/"
 PYTHONPATH="$w/src/oriole-safe-a2" python3 -B -m lab.interactive.ni04.replay44 "$p/logs/ni.sin6sjx1" > "$w/vthermal/replay44.inc"
 cp "$(dirname "$0")/virt.c" "$w/vthermal/ni04virt.c"
 echo 'CFLAGS_gov_power_allocator.o += -DNI042_VIRT' >> "$w/vthermal/Makefile"
 echo 'thermal_sys-y += ni04virt.o' >> "$w/vthermal/Makefile"
 bind+=(--ro-bind "$p/work/ni037n/kernel/certs/signing_key.pem" /out/certs/signing_key.pem
        --ro-bind "$w/vthermal" /linux/drivers/thermal)
fi
run(){
 bwrap --unshare-all --new-session --die-with-parent --clearenv --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib /lib64 --dev /dev --proc /proc --tmpfs /tmp --ro-bind "$ndk" /llvm --ro-bind "$k" /linux --bind "$out" /out --chdir /linux --setenv PATH /usr/bin:/llvm/bin:/tools --setenv LC_ALL C --setenv HOME /tmp --setenv KBUILD_BUILD_TIMESTAMP @0 --ro-bind "$p/work/bc" /tools/bc "${bind[@]}" --ro-bind /etc/ssl/openssl.cnf /etc/ssl/openssl.cnf make -s -j7 O=/out ARCH=arm64 LLVM=1 LD=/llvm/bin/ld.lld HOSTCC=gcc HOSTCXX=g++ KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=pmos KBUILD_BUILD_HOST=oriole "$@"
}
"$k/scripts/config" --file "$out/.config" -d CPU_FREQ_DEFAULT_GOV_ONDEMAND -e CPU_FREQ_DEFAULT_GOV_SCHEDUTIL
run olddefconfig
for key in "${opts[@]}" USB_CONFIGFS_NCM USB_CONFIGFS_ACM;do grep -qx "CONFIG_$key=y" "$out/.config" || { echo "missing $key";exit 1; };done
if grep -E '^CONFIG_.*UFS.*=[ym]' "$out/.config";then exit 1;fi
run Image "${extra[@]}"
sha256sum "$out/arch/arm64/boot/Image"
