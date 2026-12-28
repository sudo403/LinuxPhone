#!/bin/bash
# Offline ARM64 Linux QEMU, no NIC, no host file sharing and no device passthrough.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
base=$(realpath "$1")
out=$(realpath "$2")
kernel=$(realpath "$3")
root=$(realpath "$4")
sqfs=$(realpath "$5")
tmp=$(mktemp -d "$out/.vm.XXXXXX")
trap 'find "$tmp" -depth -delete' EXIT
mkdir -p "$tmp/ram"/{bin,lib,proc,sys,dev,tmp,lower,guest,lab}
cp -L "$root/usr/bin/busybox" "$tmp/ram/bin/"
mkdir -p "$tmp/ram/lib/firmware"
cp "$root"/usr/lib/firmware/regulatory.db{,.p7s} "$tmp/ram/lib/firmware/"
cp -L "$root/lib/ld-musl-aarch64.so.1" "$tmp/ram/lib/"
ln -s busybox "$tmp/ram/bin/sh"
install -m755 "$here/init" "$tmp/ram/init"
cp "$here"/{guest.sh,client.conf,https.py} "$tmp/ram/lab/"
cp "$base/work/build2/repo/main/aarch64/alpine-baselayout-data-3.8.0-r0.apk" "$tmp/ram/lab/fixture.apk"
date +%s >"$tmp/ram/lab/epoch"
openssl req -newkey rsa:2048 -noenc -x509 -days 2 -subj /CN=wlan.test \
 -addext subjectAltName=DNS:wlan.test -keyout "$tmp/ram/lab/test.key" \
 -out "$tmp/ram/lab/test.crt" 2>/dev/null
(cd "$tmp/ram"; find . -print0 | cpio -0 -o -H newc --owner=0:0 > "$tmp/init.cpio")
timeout 340 bwrap --unshare-all --new-session --die-with-parent --clearenv \
 --ro-bind "$base/work/build2/hostdb" / --ro-bind "$base/work/ni03/qmods/usr/lib/qemu" /usr/lib/qemu \
 --dev /dev --proc /proc --tmpfs /tmp --ro-bind "$kernel/arch/arm64/boot/Image" /tmp/Image \
 --ro-bind "$tmp/init.cpio" /tmp/init.cpio --ro-bind "$sqfs" /tmp/root.sqfs \
 /usr/bin/qemu-system-aarch64 -M virt,gic-version=3 -cpu max -accel tcg -smp 2 -m 512 \
 -nodefaults -no-reboot -display none -nic none -serial stdio -kernel /tmp/Image \
 -drive file=/tmp/root.sqfs,format=raw,readonly=on,if=none,id=rootfs -device virtio-blk-device,drive=rootfs -initrd /tmp/init.cpio \
 -device virtio-rng-device -append "console=ttyAMA0 loglevel=5 panic=1 net.ifnames=0 ni050_hwsim mac80211_hwsim.mlo=1" \
 >"$out/qemu.log" 2>&1
python3 -B "$here/evidence.py" "$out/qemu.log" "$kernel" "$sqfs" > "$out/hwsim.json"
cat "$out/hwsim.json"
