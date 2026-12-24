#!/bin/bash
set -euo pipefail
umask 077
P=$HOME/Apps/LinuxPhone
W=$P/work/ni03
linux=$W/linux
ref=$P/work/ni02/kbuild-reference
target=${1:-kbuild}
case $target in kbuild|virtual|repeat) ;; *) exit 1;; esac
out=$W/$target
if ! test -e "$out"; then
 mkdir -m700 "$out"
 rsync -a --exclude='signing_key.pem' --exclude='modules-root' "$ref/" "$out/"
fi
args=(-e OVERLAY_FS -e SQUASHFS -e SQUASHFS_ZSTD)
if test "$target" = virtual; then
 args+=(-e VIRTIO_MENU -e VIRTIO_CONSOLE -e VIRTIO_PCI -e VIRTIO_MMIO -e VIRTIO_BLK -e VIRTIO_INPUT -e DRM_VIRTIO_GPU -e HW_RANDOM_VIRTIO -e VIRTIO_NET)
fi
bash "$linux/scripts/config" --file "$out/.config" "${args[@]}"
b=(bwrap --unshare-all --new-session --die-with-parent --clearenv --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib /lib64 --dev /dev --proc /proc --tmpfs /tmp --ro-bind /opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64 /llvm --ro-bind "$linux" /linux --bind "$out" /out --chdir /linux --setenv PATH /usr/bin:/llvm/bin:/tools --setenv LC_ALL C --setenv HOME /tmp --setenv KBUILD_BUILD_TIMESTAMP @0 --ro-bind "$ref/certs/signing_key.pem" /out/certs/signing_key.pem --ro-bind /etc/ssl/openssl.cnf /etc/ssl/openssl.cnf --setenv KBUILD_BUILD_VERSION 1)
if ! test -x /usr/bin/bc; then b+=(--ro-bind "$P/diagnostic-inputs/bc" /tools/bc); fi
b+=(make -s -j7 O=/out ARCH=arm64 LLVM=1 LD=/llvm/bin/ld.lld HOSTCC=gcc HOSTCXX=g++ KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=pmos KBUILD_BUILD_HOST=oriole)
"${b[@]}" olddefconfig
for k in OVERLAY_FS SQUASHFS SQUASHFS_ZSTD USB_CONFIGFS_NCM; do grep -x CONFIG_$k=y "$out/.config"; done
if grep -E '^CONFIG_.*UFS.*=[my]' "$out/.config"; then exit 1; fi
"${b[@]}" Image exynos/google/gs101-oriole.dtb modules drivers/power/supply/max77759_fg_model.i
sha256sum "$out/arch/arm64/boot/Image"
