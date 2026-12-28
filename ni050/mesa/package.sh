#!/bin/bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
P=${P:-$HOME/Apps/LinuxPhone}
W=${W:-$P/work/ni050/mesa/gles1}
cd "$(cat "$W/builddir")"
fork=$here/../../oriole-safe-a2/lab/interactive
prefix=$PWD/install/opt/ni05-mesa
out=$W/overlay
mkdir -p "$out/lib/gbm"
for lib in libEGL.so.1 libgbm.so.1 libGLESv2.so.2 gbm/dri_gbm.so; do
    install -m755 "$prefix/lib/$lib" "$out/lib/$lib"
done
# System libGL.so.1 (GLX) itself needs Alpine Gallium's X11 loader exports.
# Keep both SONAME and private Gallium symbols separate, including TLS dispatch.
old=libgallium-26.3.2.so
new=libnura050-26.3.2.so
install -m755 "$prefix/lib/$old" "$out/lib/$new"
nm -D --defined-only "$out/lib/$new" | awk '{print $3,"ni050_"$3}' > private.symbols
patchelf --rename-dynamic-symbols private.symbols --set-soname "$new" "$out/lib/$new"
for lib in libEGL.so.1 libGLESv2.so.2 gbm/dri_gbm.so; do
    patchelf --rename-dynamic-symbols private.symbols --replace-needed "$old" "$new" "$out/lib/$lib"
done
test ! -e "$out/lib/$old"
cc=(clang --target=aarch64-alpine-linux-musl --sysroot="$PWD/sysroot"
    --gcc-install-dir="$PWD/sysroot/usr/lib/gcc/aarch64-alpine-linux-musl/15.2.0"
    --ld-path=/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/ld.lld
    -I"$prefix/include" -L"$prefix/lib" -Wl,-z,relro,-z,now,-z,noexecstack,--build-id=none,-s
    -Wall -Werror -Os)
patch --fuzz=0 -o app.c "$fork/ni04/app.c" "$here/app.patch"
"${cc[@]}" -I"$here" -fPIC -shared app.c -o "$out/app.so"
"${cc[@]}" -fPIE -pie "$here/probe.c" -o "$out/probe" -lEGL -lGLESv2 -lgbm -lwayland-client
"${cc[@]}" -fPIE -pie -Imesa-26.3.2/src -Imesa-26.3.2/include "$fork/mesa/model.c" \
    arm/src/panfrost/model/libpanfrost_model_lib.a.p/pan_model.c.o -o model
install -m755 model "$W/model"
install -m755 "$here/run" "$out/run"
install -m755 "$here/scroll.py" "$out/scroll.py"
(cd "$out"; sha256sum run scroll.py app.so probe lib/*.so* lib/gbm/*.so > "$W/overlay.sha256")
