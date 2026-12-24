#!/bin/bash
# Run the actual packaged PIE in a disposable ARM64 machine with a test-only PID 1.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
P=${P:-"$HOME/Apps/LinuxPhone"}
O=${1:-"$P/outputs/oriole-interactive-02"}
O=$(realpath "$O")
cd "$(mktemp -d "${NI_MESA:-$P/work/ni02/mesa}/exec.XXXXXXXX")"
cc=/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang
"$cc" -O2 -static -I"$here/.." "$here/exec.c" -o probe
lz4 -qdc "$O/Image.lz4" > Image
cat "$O/generic.cpio.lz4" > guest
# The uncompressed newc header must start at an aligned offset.
size=$(stat -c %s guest)
dd if=/dev/zero bs=1 count=$((16 - size % 4)) status=none >>guest
echo probe | cpio -o -H newc --quiet >>guest
sha256sum "$O/generic.cpio.lz4" "$O/Image.lz4"
echo "Offline log in $PWD/serial.log"
timeout --kill-after=2s 50s bwrap --unshare-all --die-with-parent --new-session --clearenv \
 --ro-bind "$P/work/build2/hostdb" / --dev /dev --proc /proc --tmpfs /tmp \
 --ro-bind "$PWD" /tmp/probe-vm --setenv PATH /usr/bin:/bin /usr/bin/qemu-system-aarch64 \
 -M virt,gic-version=3 -cpu max -accel tcg,thread=multi -smp 2 -m 1024 -nodefaults \
 -no-reboot -monitor none -serial stdio -display none -nic none \
 -kernel /tmp/probe-vm/Image -initrd /tmp/probe-vm/guest \
 -append 'console=ttyAMA0 loglevel=7 rdinit=/probe panic=2' >serial.log 2>&1
grep 'NI02-VM-IPC' serial.log
grep -q 'NI02-VM-IPC GPU FAIL DRM stage=1' serial.log
grep -q 'NI02-VM-IPC GPU end cmd=2 state=3' serial.log
grep -q 'NI02-VM-IPC end cpu=240' serial.log
! grep -Eq 'Kernel panic|Oops:|BUG:|initramfs unpacking failed|NI02-VM-IPC STOP' serial.log
