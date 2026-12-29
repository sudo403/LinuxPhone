#!/bin/bash
set -euo pipefail
umask 077
n=$(dirname "$(realpath "$0")")
p=$(realpath "$n/../../../../..")
b=$p/work/ni060/rescue-build
out=$p/outputs/oriole-interactive-06.0/rescue
exec 9<"$p"
flock -sn 9 || exit 1
"$p/nura-clean" --check --need-gib 1 --destination "$b"
mkdir -p "$b" "$out"
flags=(-Wall -Wextra -Werror -O1 -Wno-unused-function)
gcc "${flags[@]}" -fsanitize=address,undefined -fno-sanitize-recover=all -DUNIT "$n/init.c" -o "$b/health"
"$b/health"
gcc "${flags[@]}" -fsanitize=address,undefined -fno-sanitize-recover=all "$n/test-menu.c" -o "$b/menu"
"$b/menu" > "$b/native.raw"
cc=/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang
"$cc" "${flags[@]}" -static -fno-pie "$n/test-menu.c" -o "$b/menu-arm"
bwrap --unshare-all --die-with-parent --new-session --clearenv --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib /lib64 --ro-bind "$p/work/dependencies/mesa/host/usr" /host --setenv LD_LIBRARY_PATH /host/lib \
 --dev /dev --proc /proc --tmpfs /tmp --ro-bind "$b/menu-arm" /menu /host/bin/qemu-aarch64 /menu >"$b/arm.raw"
cmp "$b/native.raw" "$b/arm.raw"
python3 -IB - "$b/arm.raw" "$out/menu.png" <<'PY'
from PIL import Image
from pathlib import Path
import sys
Image.frombytes("RGB",(1080,2400),Path(sys.argv[1]).read_bytes(),"raw","BGRX").save(sys.argv[2])
PY
echo 'PASS ASan + UBSan, controls, ARM64 qemu-user pixels match host'
