#!/bin/bash
set -euo pipefail
umask 077
p=$HOME/Apps/LinuxPhone
w=$p/work/ni0441
k=$w/linux
ref=$p/work/ni02/kbuild-reference
ndk=/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64
case "$1" in
 physical) config=$p/outputs/oriole-interactive-04.4-adb/kernel.config;extra=(exynos/google/gs101-oriole.dtb modules drivers/power/supply/max77759_fg_model.i);;
 virtual) config=$p/work/ni042/virtual/.config; k=$w/linux-virtual;extra=();;
 *) exit 2;;
esac
out=$w/$1
# mkdir is exclusive. Never import a Kbuild output tree, even for a retry.
mkdir "$out"
here=$(realpath "$(dirname "$0")")
# The source snapshot may already be prepared. It is content-pinned below
# and is never writable from inside the compiler namespace.
if [[ ! -e $k ]]; then
mkdir "$k"
cp -a --reflink=auto "$p/work/ni03/linux/." "$k/"
patch -s -f -F0 -d "$k" -p1 < "$here/native.patch"
patch -s -f -F0 -d "$k" -p1 < "$here/response.patch"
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
# The NI-03 source snapshot lacks the NI-02 GPU counters and FTS fixes.
git -C "$k" apply --check "$here/../kernel/ni02-gpu.patch"
git -C "$k" apply "$here/../kernel/ni02-gpu.patch"
fi
# Qualification starts here, before any Kbuild invocation.
if [[ $1 == physical ]];then
 (
  cd "$k"
  [[ ! -e include/generated && ! -e arch/arm64/include/generated && ! -e include/config ]]
  [[ -z $(find . -type f \( -name '*.o' -o -name '*.a' -o -name '*.ko' -o -name '*.cmd' -o -name .config -o -name vmlinux \) -print -quit) ]]
  find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum
  find . -type l -printf '%p -> %l\n' | LC_ALL=C sort | sha256sum
 ) > "$w/inputs.sha256"
 sha256sum < "$config" >> "$w/inputs.sha256"
 cmp "$here/kernel.inputs" "$w/inputs.sha256"
fi
[[ -z $(find "$out" -mindepth 1 -print -quit) ]]
echo "empty O=, fresh source, config only: $out"
cp "$config" "$out/.config"
mkdir "$out/certs"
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
# An absolute path selects Kbuild's external-key rule. The default relative
# name would run GENKEY in a fresh O= and attempt to overwrite the RO bind.
run(){
 bwrap --unshare-all --new-session --die-with-parent --clearenv --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib /lib64 --dev /dev --proc /proc --tmpfs /tmp --ro-bind "$ndk" /llvm --ro-bind "$k" /linux --bind "$out" /out --chdir /linux --setenv CCACHE_DISABLE 1 --setenv PATH /usr/bin:/llvm/bin:/tools --setenv LC_ALL C --setenv HOME /tmp --setenv KBUILD_BUILD_TIMESTAMP @0 --ro-bind "$p/work/bc" /tools/bc "${bind[@]}" --ro-bind /etc/ssl/openssl.cnf /etc/ssl/openssl.cnf make -j14 CONFIG_MODULE_SIG_KEY=/out/certs/signing_key.pem O=/out ARCH=arm64 LLVM=1 LD=/llvm/bin/ld.lld HOSTCC=gcc HOSTCXX=g++ KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=pmos KBUILD_BUILD_HOST=oriole "$@"
}
"$k/scripts/config" --file "$out/.config" -d CPU_FREQ_DEFAULT_GOV_ONDEMAND -e CPU_FREQ_DEFAULT_GOV_SCHEDUTIL
run olddefconfig
if [[ $1 == physical ]];then cmp "$config" "$out/.config";fi
for key in "${opts[@]}" USB_CONFIGFS_NCM USB_CONFIGFS_ACM;do grep -qx "CONFIG_$key=y" "$out/.config" || { echo "missing $key";exit 1; };done
if grep -E '^CONFIG_.*UFS.*=[ym]' "$out/.config";then exit 1;fi
run Image "${extra[@]}"
sha256sum "$out/arch/arm64/boot/Image"
if [[ $1 == physical ]];then
 cmp "$config" "$out/.config"
 (cd "$out"; sha256sum .config include/generated/autoconf.h vmlinux arch/arm64/boot/Image arch/arm64/boot/dts/exynos/google/gs101-oriole.dtb drivers/gpu/drm/panfrost/*.o) > "$w/physical.sha256"
fi
