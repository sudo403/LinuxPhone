#!/bin/bash
# One clean build per variant. Do not reuse generated files or module trees.
set -euo pipefail
umask 077
w=$(realpath "$(dirname "$0")/../..")
p=$(realpath "$w/../..")
d=$w/donor
archives=$p/work/dependencies/gs101-r339
recipe=$d/pmaports-oriole/device/linux-postmarketos-gs101
mode=${1:?native or reference}
case "$mode" in native|reference) ;; *) exit 2;; esac
test "$(git -C "$d/pmaports-oriole" rev-parse HEAD)" = 5503e040a1a3ddf42f73195837679120f58cc2ce
git -C "$d/pmaports-oriole" diff --exit-code HEAD -- device
(cd "$archives"; grep -E '^[a-f0-9]{128}  .*tar.gz$' "$recipe/APKBUILD" | sha512sum -c -)
(cd "$recipe"; grep -E '^[a-f0-9]{128}  config-' APKBUILD | sha512sum -c -)
b=$(realpath -m "${2:?new temporary directory}")
exec 9<"$p"
flock -sn 9 || exit 1
"$p/nura-clean" --check --need-gib 6 --destination "$b"
mkdir "$b"
echo "$b" > "$w/$mode.path"
mkdir "$b/out"
for a in bcmdhd-gs101-1.4 cpif-gs101-1.1; do
 tar --no-same-owner -C "$b" -xzf "$archives/$a.tar.gz"
done
k=$archives/linux-gs101-7.3.11-r339
# Compare every file against the pinned release, including names absent from the archive.
python3 -IB "$w/src/ni060/source.py" "$k"
o=$b/out
[[ ! -e $k/include/generated && ! -e $k/include/config && ! -e $k/.config ]]
[[ -z $(find "$k" -type f \( -name '*.o' -o -name '*.ko' -o -name '*.cmd' \) -print -quit) ]]
cp "$recipe/config-postmarketos-gs101.aarch64" "$o/.config"
cfg(){ "$k/scripts/config" --file "$o/.config" "$@"; }
cfg --set-str LOCALVERSION -gs101-r339
if [[ $mode == native ]]; then
 cfg --set-str LOCALVERSION -gs101-r339-ni060 -e MODULE_SIG_FORCE -e GS101_ACPM_TMU \
     -e USB_CONFIGFS -e SQUASHFS -e SQUASHFS_ZSTD -e OVERLAY_FS -e BLK_DEV_DM -e DM_CRYPT \
     -e DEBUG_INFO_NONE -d DEBUG_INFO_DWARF5 -d DEBUG_INFO_BTF -d DEBUG_INFO_BTF_MODULES
fi
ndk=/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64
run(){
 bwrap --unshare-all --new-session --die-with-parent --clearenv --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib /lib64 --dev /dev --proc /proc --tmpfs /tmp --ro-bind "$ndk" /llvm --bind "$b" /build --ro-bind "$k" /linux --ro-bind "$p/work/dependencies/signing/certs/signing_key.pem" /key.pem --chdir /linux --setenv CCACHE_DISABLE 1 --setenv PATH /usr/bin:/llvm/bin:/tools --setenv LC_ALL C --setenv HOME /tmp --setenv KBUILD_BUILD_TIMESTAMP @0 --ro-bind "$p/work/bc" /tools/bc --ro-bind /etc/ssl/openssl.cnf /etc/ssl/openssl.cnf make -j"${JOBS:-10}" CONFIG_MODULE_SIG_KEY=/key.pem O=/build/out ARCH=arm64 LLVM=1 LD=/llvm/bin/ld.lld HOSTCC=gcc HOSTCXX=g++ KBUILD_BUILD_VERSION=340-postmarketOS KBUILD_BUILD_USER=pmos KBUILD_BUILD_HOST=oriole "$@"
}
run olddefconfig
for opt in SCSI_UFS_EXYNOS PHY_SAMSUNG_UFS BLK_DEV_SD DRM_PANFROST BATTERY_MAX77759_FG_MODEL CHARGER_MAX77759 MODULE_SIG_ALL; do
 grep -qx "CONFIG_$opt=y" "$o/.config" || { echo "missing $opt"; exit 1; }
done
if [[ $mode == native ]]; then
 for opt in MODULE_SIG_FORCE GS101_ACPM_TMU USB_CONFIGFS_ACM USB_CONFIGFS_NCM SQUASHFS_ZSTD OVERLAY_FS DEBUG_INFO_NONE; do
  grep -qx "CONFIG_$opt=y" "$o/.config" || { echo "missing $opt"; exit 1; }
 done
fi
run Image Image.lz4 exynos/google/gs101-oriole.dtb modules
run INSTALL_MOD_STRIP=1 INSTALL_MOD_PATH=/build/stage/usr DEPMOD=true modules_install
for mod in bcmdhd-gs101-1.4 cpif-gs101-1.1; do
 args=(M=/build/$mod BCMDHD_ROOT=/build/$mod CPIF_ROOT=/build/$mod KERNEL_SRC=/linux)
 run "${args[@]}" modules
 run "${args[@]}" INSTALL_MOD_STRIP=1 INSTALL_MOD_PATH=/build/stage/usr DEPMOD=true modules_install
done
echo BUILD_OK
