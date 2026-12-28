#!/bin/bash
# Mesa for selected clients only. Reuse the pinned NI-02 host tools, never its objects.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
P=${P:-$HOME/Apps/LinuxPhone}
M=$P/work/ni02/mesa
W=${W:-$P/work/ni050/mesa/gles1}
A=$P/work/build2/repo/main/aarch64
mkdir -p "$W"
cd "$W"
while read -r sha file; do
    if ! test -f "$file"; then
        if test -f "$A/$file"; then cp "$A/$file" .
        else curl -fsSL --proto '=https' --max-time 120 "https://dl-cdn.alpinelinux.org/alpine/edge/main/aarch64/$file" -o "$file"; fi
    fi
    echo "$sha  $file" | sha256sum -c -
    "$P/work/build2/host/apk" --keys-dir "$P/pmbootstrap/pmb/data/keys" verify "$file"
done < "$here/alpine.lock"
temp=$(mktemp -d /tmp/ni050-mesa.XXXXXXXX)
echo "$temp" > "$W/builddir"
cd "$temp"
src=mesa-26.3.2
fix=9001-panfrost-mali-g78-gs101.patch
fork=$here/../../oriole-safe-a2/components/pmaports-oriole/forks/mesa
(cd "$P/distfiles" && grep "  $src.tar.xz$" "$fork/APKBUILD" | sha512sum -c -)
(cd "$fork" && grep "  $fix$" APKBUILD | sha512sum -c -)
tar xf "$P/distfiles/$src.tar.xz"
patch -d "$src" -p1 --fuzz=0 < "$fork/$fix"
cp -a "$M/sysroot" .
while read -r sha file; do
    tar xzf "$W/$file" -C sysroot --exclude='.*' --no-same-owner 2>> "$W/extract.log"
done < "$here/alpine.lock"
sed -e "s|$M/sysroot|$PWD/sysroot|g" -e "s|$M=.|$PWD=.|g" \
    -e "s|^pkg_config_libdir=.*|pkg_config_libdir=['$PWD/sysroot/usr/lib/pkgconfig','$PWD/sysroot/usr/share/pkgconfig']|" "$M/target.ini" > target.ini
export X=$M/host/usr SOURCE_DATE_EPOCH=1700000000 LC_ALL=C.UTF-8
export PYTHONPATH=$X/lib/python3.14/site-packages PATH=$M/hostbuild/src/compiler/clc:$M/hostbuild/src/compiler/spirv:$M/hostbuild/src/panfrost/clc:$X/bin:$PATH LD_LIBRARY_PATH=$X/lib
meson setup arm "$src" --cross-file=target.ini --prefix=/opt/ni05-mesa --libdir=lib \
 -Db_ndebug=true -Dgallium-drivers=panfrost,softpipe -Dvulkan-drivers= -Dglx=disabled \
 -Dplatforms=wayland -Dopengl=true -Dgles1=enabled -Dgallium-va=disabled \
 -Dshader-cache=disabled -Dxmlconfig=disabled -Dzstd=disabled -Dexpat=disabled \
 -Dbuild-tests=false --wrap-mode=nodownload -Doptimization=s -Ddebug=false --strip \
 -Degl=enabled -Dgbm=enabled -Dgles2=enabled -Dllvm=disabled -Dmesa-clc=system \
 -Dprecomp-compiler=system -Dglvnd=disabled > "$W/config.log" 2>&1 || { tail -22 "$W/config.log"; exit 1; }
ninja -j"${JOBS:-3}" -C arm > "$W/ninja.log" 2>&1 || { tail -16 "$W/ninja.log"; exit 1; }
DESTDIR=$PWD/install meson install -C arm --no-rebuild > "$W/install.log"
unset LD_LIBRARY_PATH PYTHONPATH

P="$P" W="$W" bash "$here/package.sh"
