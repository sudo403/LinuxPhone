#!/bin/bash
# Offline compile only. Never sign or load CPIF, never expose /dev or a phone.
set -euo pipefail
umask 077
here=$(dirname "$(realpath "$0")")
p=$(realpath "$here/../../../../..")
o=$(realpath "$1")
dst=$(realpath -m "$2")
rev=77ad5bc2e668fedf652e307efbb2243c5fc136e3
ndk=/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64
[[ $(basename "$o") == wifi-probe && ! -e "$dst" && -s "$o/Module.symvers" ]]
for key in PCIE_GS101 MODULE_SIG_FORCE; do grep -qx "CONFIG_$key=y" "$o/.config"; done
cmp "$o/Module.symvers" "$o/vmlinux.symvers"
mkdir -p "$dst"/{src,out}
git -C "$p/cpif-gs101" archive "$rev" | tar -xf - -C "$dst/src"
printf '%s\n' "$rev" > "$dst/REVISION"
(cd "$o" && sha256sum .config Module.symvers include/generated/autoconf.h arch/arm64/boot/Image) > "$dst/before"
bwrap --unshare-all --new-session --die-with-parent --clearenv \
  --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib /lib64 \
  --dev /dev --proc /proc --tmpfs /tmp --ro-bind "$ndk" /llvm \
  --ro-bind "$p/work/ni0441/linux" /linux --ro-bind "$o" /out --tmpfs /out/certs \
  --ro-bind "$dst/src" /cpif --bind "$dst/out" /mod --chdir /linux \
  --setenv PATH /usr/bin:/llvm/bin --setenv LC_ALL C --setenv HOME /tmp \
  --setenv KBUILD_BUILD_TIMESTAMP @0 --setenv CCACHE_DISABLE 1 \
  make -j2 O=/out ARCH=arm64 LLVM=1 LD=/llvm/bin/ld.lld HOSTCC=gcc HOSTCXX=g++ \
       KBUILD_BUILD_VERSION=1 KBUILD_BUILD_USER=pmos KBUILD_BUILD_HOST=oriole \
       M=/cpif MO=/mod CPIF_ROOT=/cpif modules
(cd "$o" && sha256sum --quiet -c "$dst/before")
release=$(cat "$o/include/config/kernel.release")
cd "$dst/out"
for name in boot_device_spi cpif_page shm_ipc cpif; do
  f="$name.ko"
  [[ $(modinfo -F vermagic "$f") == "$release "* && -z $(modinfo -F signer "$f") ]]
  readelf -h "$f" | grep -q 'Machine:.*AArch64'
  sha256sum "$f"
done > "$dst/SHA256SUMS"
echo 'BUILD PASS offline CPIF only, unsigned modules, hardware BLOCKED'
