#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
d=$HOME/Apps/LinuxPhone/work/ni03
t=$d/$1
bash assemble03.sh "$1"
cp "$t/root03.digest" root03.digest
bash package03.sh "$1"
v=$(head -1 "$t/build.log")
cp "$v/images.json" images.json
bash repack03.sh > "$t/repack.log"
v2=$(head -1 "$t/repack.log")
for f in boot.img init initramfs Image.lz4 vendor_boot.img ram-overlays.img kernel.config; do cmp "$v/$f" "$v2/$f"; done
bash desktop/pack.sh "$t/repeated.sqfs"
cmp "$t/nura.sqfs" "$t/repeated.sqfs"
source env.sh
export V=$v
python3 lab/interactive/release_check.py "$v"
python3 lab/interactive/verify.py
cmp "$K/arch/arm64/boot/Image" "$d/repeat/arch/arm64/boot/Image"
for f in vendor_boot.img vendor.cpio.lz4 gs101-oriole.dtb ram-overlays.img bootconfig; do cmp "$v/$f" "$P/outputs/oriole-interactive-02/$f"; done
echo 'PASS NI03 artifacts reproduced'
