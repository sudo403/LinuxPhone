#!/bin/bash
# Build an independent PIE against the exact NI-02 musl + Mesa sysroot.
set -eu
d=${NI_MESA:-"$HOME/Apps/LinuxPhone/work/ni02/mesa"}
s=$d/sysroot
ld=/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/ld.lld
exec /usr/bin/clang --target=aarch64-alpine-linux-musl --sysroot="$s" \
    --gcc-install-dir="$s/usr/lib/gcc/aarch64-alpine-linux-musl/15.2.0" \
    --ld-path="$ld" -O2 -fPIE -pie -ffile-prefix-map="$PWD"=. \
    -I"$s/usr/include/libdrm" -I"$d/install/usr/include" \
    -L"$d/install/usr/lib" -Wl,-z,relro,-z,now,-z,noexecstack,--build-id=none,-s \
    "$@" -lEGL -lGLESv2 -lgbm -ldrm -lm
