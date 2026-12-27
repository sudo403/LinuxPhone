#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
p=$HOME/Apps/LinuxPhone
w=$p/work/ni044
[[ $PWD == "$w/src/oriole-safe-a2/lab/interactive" ]]
old=$p/work/ni037n/final
echo "f9cb9d26655456a9b9dc09fe07daa919031e8360bcedd5762a33ca02173e3863  $old/native.sqfs" | sha256sum -c -
mkdir "$w/final"
cp -a --reflink=auto "$old"/{root,inventory} "$w/final/"
r=$w/final/root
python3 -B ni039/install.py "$r"
python3 -B ni04/cache44.py "$r"
s="$p/work/ni02/mesa/sysroot"
clang --target=aarch64-alpine-linux-musl --sysroot="$s" \
 --gcc-install-dir="$s/usr/lib/gcc/aarch64-alpine-linux-musl/15.2.0" \
 --ld-path=/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/ld.lld \
 -shared -fPIC -O2 -Wall -Wextra -Werror -Wl,-z,relro,-z,now,-z,noexecstack,--build-id=none,-s \
 ni04/app.c -o "$r/usr/lib/ni44-app.so"
bash gpu-cc.sh -Wall -Wextra -Werror mobile/probe.c mobile/render392.c -o "$w/scene"
install -m755 "$w/scene" "$r/opt/ni03-gbm/nura-probe"
for file in nura-session nura-shell nura-diagnostic;do bash -n "$r/usr/local/bin/$file";done
systemd-analyze --root="$r" --generators=no --man=no verify nura-desktop.target nura-probe.target ni039-filter.service ni039-collect.service
NI35_TREE="$w/final" bash desktop/pack.sh "$w/nura.sqfs"
echo "$(stat -c %s "$w/nura.sqfs") $(sha256sum "$w/nura.sqfs"|cut -d' ' -f1)" >root03.digest
cat root03.digest
