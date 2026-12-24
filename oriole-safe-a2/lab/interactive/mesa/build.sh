#!/bin/bash
# Rebuild in a new directory from pinned source + authenticated package inputs.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
export P=${P:-$HOME/Apps/LinuxPhone}
export NI_MESA=${NI_MESA:-"$P/work/ni02/mesa"}
N=$(cd "$here/../../.." && pwd)
cache=${NI_MESA_CACHE:-"$P/work/ni02/mesa"}
mkdir -p "$NI_MESA"
cd "$NI_MESA"
test ! -e arm && test ! -e host || { echo 'use a new NI_MESA directory' >&2; exit 2; }
mkdir host sysroot
src=mesa-26.3.2.tar.xz
patch=9001-panfrost-mali-g78-gs101.patch
fork=$N/components/pmaports-oriole/forks/mesa
(cd "$P/distfiles" && grep "  $src$" "$fork/APKBUILD" | sha512sum -c -)
(cd "$fork" && grep "  $patch$" APKBUILD | sha512sum -c -)
tar xf "$P/distfiles/$src"
patch -d mesa-26.3.2 -p1 --fuzz=0 < "$fork/$patch"
while read -r f h; do
    if [[ -f "$cache/$f" ]]; then
        cp "$cache/$f" .
    else
        curl -fsSL --proto '=https' --max-time 150 -o "$f" \
            "https://archive.archlinux.org/packages/${f:0:1}/${f%%-[0-9]*}/$f"
    fi
    echo "$h  $f" | sha256sum -c -
    case "$f" in
        qemu-user-*) tar xf "$f" -C host usr/bin/qemu-aarch64 ;;
        capstone-*) tar xf "$f" -C host usr/lib ;;
        *) tar xf "$f" -C host usr ;;
    esac
done < "$here/arch.lock"
ln -s /usr/lib/libLLVM*.so* /usr/lib/libclang-cpp* /usr/lib/clang host/usr/lib/
sed -i "s@prefix=/usr@prefix=$PWD/host/usr@" host/usr/lib/pkgconfig/LLVMSPIRVLib.pc
A=$P/work/build2/repo/main/aarch64
for f in linux-headers-7.3.10-r0 libdrm-dev-2.4.134-r0 zlib-dev-1.4-r0 expat-dev-2.11.0-r0 libexpat-2.11.0-r0 libstdc++-15.2.0-r9 libstdc++-dev-15.2.0-r9 libgcc-15.2.0-r9 libgcc-static-15.2.0-r9 gcc-15.2.0-r9 musl-1.2.6-r7 musl-dev-1.2.6-r7 zlib-1.4-r0 libdrm-2.4.134-r0; do
 p=$A/$f.apk
 if ! test -f "$p"; then
  p=$f.apk
  if [[ -f "$cache/$p" ]]; then cp "$cache/$p" .; fi
  test -f "$p" || curl -fsSL --max-time 30 -o "$p" https://dl-cdn.alpinelinux.org/alpine/edge/main/aarch64/"$p"
 fi
 "$P/work/build2/host/apk" --keys-dir "$P/pmbootstrap/pmb/data/keys" verify "$p"
 grep "  $f.apk$" "$here/alpine.sha256" | (cd "$(dirname "$p")" && sha256sum -c -)
 tar -xzf "$p" -C sysroot --exclude='.*' --no-same-owner 2>> alpine.log
done
set -e
export X=$PWD/host/usr SOURCE_DATE_EPOCH=1700000000 LC_ALL=C.UTF-8
export PYTHONPATH=$X/lib/python3.14/site-packages PATH=$X/bin:$PATH LD_LIBRARY_PATH=$X/lib PKG_CONFIG_PATH=$X/lib/pkgconfig
opts=(--prefix=/usr --libdir=lib -Db_ndebug=true -Dgallium-drivers=panfrost -Dvulkan-drivers= -Dglx=disabled -Dplatforms= -Dopengl=false -Dgles1=disabled -Dgallium-va=disabled -Dshader-cache=disabled -Dxmlconfig=disabled -Dzstd=disabled -Dexpat=disabled -Dbuild-tests=false --wrap-mode=nodownload)
CC=clang CXX=clang++ meson setup hostbuild mesa-26.3.2 "${opts[@]}" --buildtype=plain -Degl=disabled -Dgbm=disabled -Dgles2=disabled -Dllvm=enabled -Dshared-llvm=enabled -Dinstall-mesa-clc=true -Dinstall-precomp-compiler=true > native.log 2>&1 || { tail -20 native.log; exit 1; }
ninja -C hostbuild -j5 src/compiler/clc/mesa_clc src/compiler/spirv/vtn_bindgen2 src/panfrost/clc/panfrost_compile > native.ninja 2>&1 || { tail -18 native.ninja; exit 1; }
export PATH=$PWD/hostbuild/src/compiler/clc:$PWD/hostbuild/src/compiler/spirv:$PWD/hostbuild/src/panfrost/clc:$PATH
unset PKG_CONFIG_PATH
d=$PWD/sysroot
ld=/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/ld.lld
cat > target.ini <<EOF
[binaries]
c=['/usr/bin/clang','--target=aarch64-alpine-linux-musl','--sysroot=$d','--gcc-install-dir=$d/usr/lib/gcc/aarch64-alpine-linux-musl/15.2.0','-Qunused-arguments','--ld-path=$ld']
cpp=['/usr/bin/clang++','--target=aarch64-alpine-linux-musl','--sysroot=$d','--gcc-install-dir=$d/usr/lib/gcc/aarch64-alpine-linux-musl/15.2.0','-Qunused-arguments','--ld-path=$ld']
ar='$X/bin/llvm-ar'
strip='$X/bin/llvm-strip'
pkg-config='/usr/bin/pkg-config'
[properties]
sys_root='$d'
pkg_config_libdir='$d/usr/lib/pkgconfig'
needs_exe_wrapper=true
[host_machine]
system='linux'
cpu_family='aarch64'
cpu='armv8-a'
endian='little'
[built-in options]
c_args=['-ffile-prefix-map=$PWD=.']
cpp_args=['-ffile-prefix-map=$PWD=.']
EOF
meson setup arm mesa-26.3.2 "${opts[@]}" --cross-file=target.ini -Doptimization=s -Ddebug=false --strip -Degl=enabled -Dgbm=enabled -Dgles2=enabled -Dllvm=disabled -Dmesa-clc=system -Dprecomp-compiler=system -Dglvnd=disabled -Dglx=disabled > target.log 2>&1 || { tail -18 target.log; exit 1; }
ninja -j5 -C arm >target.ninja 2>&1 || { tail -15 target.ninja; exit 1; }
DESTDIR=$PWD/install meson install -C arm --no-rebuild >target.install
unset LD_LIBRARY_PATH PYTHONPATH
python3 "$here/runtime.py"
bash "$here/check.sh"
