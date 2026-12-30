#!/bin/bash
# Produce a static comparison rootfs. No flashing, provisioning or automatic boot.
set -euo pipefail
umask 077
n=$(dirname "$(realpath "$0")")
w=$(realpath "$n/../../..")
p=$(realpath "$w/../..")
b=$w/ref-build
o=$p/outputs/oriole-interactive-06.0/reference
exec 9<"$p"; flock -sn 9 || exit 1
"$p/nura-clean" --check --need-gib 2 --destination "$o"
export P=$p NI35_TREE=$b
source "$n/../../oriole-safe-a2/lab/interactive/desktop/env.sh"
image=$o/reference-rootfs.sqfs
test ! -e "$image"
cd "$R"
test "$(grep -c '^P:' usr/lib/apk/db/installed)" = 1187
cp boot/dtbs/exynos/google/gs101-oriole.dtb boot/vmlinuz "$o/"
awk '/^P:/{p=substr($0,3)} /^V:/{print p"="substr($0,3)}' usr/lib/apk/db/installed |LC_ALL=C sort > "$o/installed.txt"
for f in oriole-system=1.12.0-r0 device-google-oriole=6-r74 linux-postmarketos-gs101=7.3.11-r339 \
  ffmpeg-libavcodec=9.1-r107 pipewire-spa-libcamera=99990.8.0-r56 networkmanager-wifi=99991.58.0-r104; do
 grep -Fxq "$f" "$o/installed.txt"
done
rev=7.3.11-gs101-r339
modules=usr/lib/modules/$rev
depmod -b "$R/usr" "$rev"
grep -q 'updates/bcmdhd4389.ko.zst: .*pcie-gs101.*cfg80211' "$modules/modules.dep"
grep -q 'updates/cpif.ko.zst: .*shm_ipc.*boot_device_spi' "$modules/modules.dep"
test "$(wc -l < "$modules/modules.dep")" = 812
if [[ -e usr/share/glib-2.0/schemas/99_nura.gschema.override ]]; then
 mv usr/share/glib-2.0/schemas/99_nura.gschema.override "$b/"
fi
glib-compile-schemas usr/share/glib-2.0/schemas
python3 -IB "$n/tree.py" | sq mksquashfs - "$image.tmp" -tar -comp zstd -Xcompression-level 6 -b 256K \
 -processors 4 -mem 256M -noappend -no-progress -exit-on-error -mkfs-time 0 -root-uid 0 -root-gid 0 -root-mode 0755 -root-time 1700000000
for f in boot/vmlinuz boot/dtbs/exynos/google/gs101-oriole.dtb usr/lib/apk/db/installed \
 "$modules/modules.dep" "$modules/updates/bcmdhd4389.ko.zst" "$modules/updates/cpif.ko.zst" \
 usr/lib/firmware/aoc.bin usr/lib/systemd/system/oriole-wifi-recovery.service; do
 sq unsquashfs -cat -processors 2 "$image.tmp" "$f" | cmp - "$f"
done
sq unsquashfs -ls "$image.tmp" >"$b/list"
if grep -E '/(nura-desktop.service|nura-diagnostics.desktop|nura-trace.so|nura-pin|60-oriole.conf|apk.log|ssh_host_.*key)$' "$b/list";then exit 1;fi
mv "$image.tmp" "$image"
sha256sum "$image"
