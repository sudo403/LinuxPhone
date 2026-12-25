#!/bin/bash
# Offline, append-only release staging. No kernel compilation or device access.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
out=$(mktemp -d "$HOME/Apps/LinuxPhone/work/ni0351/release.XXXXXXXX")
echo "$out"
bash repack03.sh >"$out/a"
bash repack03.sh >"$out/b"
a=$(head -1 "$out/a")
b=$(head -1 "$out/b")
for f in boot.img init initramfs images.json kernel.config Image.lz4 vendor_boot.img ram-overlays.img; do cmp "$a/$f" "$b/$f"; done
base=$HOME/Apps/LinuxPhone/outputs/oriole-interactive-03.4.2
for f in vendor_boot.img vendor.cpio.lz4 gs101-oriole.dtb ram-overlays.img kernel.config bootconfig Image.lz4; do cmp "$a/$f" "$base/$f"; done
cp "$HOME/Apps/LinuxPhone/work/ni0351/nura.sqfs" "$a/"
cp "$base/"{Image,installed.txt,packages.lock,mesa-runtime.sha256,FONT-LICENSE,virtual.config} "$a/"
cp -a "$base/"{patches,licenses} "$a/"
cp "$base/checks/"{modules.order,modules.builtin,client.sha256} "$a/checks/"
cp host-check.sh 70-nura-pixel6.rules nura-run report.py gpu_report.py root03.digest "$a/"
chmod 755 "$a/"{nura-run,host-log.sh,host-check.sh,monitor.py}
if [[ ${1:-} == --candidate ]]; then cp "$a/images.json" images.json; fi
cmp "$a/images.json" images.json
source env.sh
export V="$a" O="$a"
cmp "$a/Image" "$K/arch/arm64/boot/Image"
python3 lab/interactive/audit03.py "$a" > "$a/checks/audit03.txt"
python3 lab/interactive/release_check.py "$a" > "$a/checks/release03.txt"
python3 lab/interactive/verify.py
echo PASS "$a"
