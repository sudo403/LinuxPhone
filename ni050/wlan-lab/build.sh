#!/bin/bash
# Dedicated QEMU virt ARM64 variant, isolated source and fresh object tree.
set -euo pipefail
src=$(realpath "$1")
out=$(realpath -m "$2")
ndk=${NDK_BIN:-/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin}
here=$(cd "$(dirname "$0")" && pwd)
mkdir "$out"
run() {
 nice -n 19 bwrap --unshare-all --new-session --die-with-parent --clearenv \
  --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib /lib64 \
  --dev /dev --proc /proc --tmpfs /tmp --ro-bind "$ndk/.." /llvm --ro-bind "$src" /linux \
  --bind "$out" /out --chdir /linux --ro-bind "$here/virt.fragment" /virt.fragment \
  --setenv PATH /usr/bin:/llvm/bin:/tools --setenv LC_ALL C --setenv HOME /tmp \
  --setenv KBUILD_BUILD_TIMESTAMP @0 --ro-bind "$(realpath "$BC")" /tools/bc \
  --ro-bind /etc/ssl/openssl.cnf /etc/ssl/openssl.cnf \
  make -j3 O=/out ARCH=arm64 LLVM=1 LD=/llvm/bin/ld.lld HOSTCC=gcc HOSTCXX=g++ \
  KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=nura KBUILD_BUILD_HOST=hwsim "$@"
}
run KCONFIG_ALLCONFIG=/virt.fragment allnoconfig
for key in MAC80211_HWSIM RFKILL NET_NS VIRTIO_BLK SQUASHFS_ZSTD OVERLAY_FS SERIAL_AMBA_PL011_CONSOLE BLK_DEV_INITRD;do
 grep -qx "CONFIG_$key=y" "$out/.config" || { echo "missing $key"; exit 1; }
done
run Image
sha256sum "$out/.config" "$out/arch/arm64/boot/Image"
