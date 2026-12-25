#!/bin/bash
set -euo pipefail
umask 077
P=$HOME/Apps/LinuxPhone
W=$P/work/ni03
Q=$P/work/ni0342/vm/$1
mkdir -p "$Q"
cd "$P/work/ni0342/src/oriole-safe-a2"
/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang -static -Wall -Werror -O2 lab/interactive/vm03.c -o "$Q/init"
python3 -B -c 'from safe.lab_images import cpio;import sys;sys.stdout.buffer.write(cpio({"init":open(sys.argv[1],"rb").read()}))' "$Q/init" > "$Q/initrd"
exec bwrap --unshare-all --new-session --die-with-parent --clearenv --ro-bind "$P/work/build2/hostdb" / --ro-bind "$W/qmods/usr/lib/qemu" /usr/lib/qemu --dev /dev --proc /proc --tmpfs /tmp --ro-bind "$W/virtual/arch/arm64/boot/Image" /tmp/Image --ro-bind "$2" /tmp/root.sqfs --bind "$Q" /tmp/q --setenv PATH /usr/bin:/bin /usr/bin/qemu-system-aarch64  -M virt,gic-version=3 -cpu max -accel tcg,thread=multi -smp 4 -m 3584 -nodefaults -no-reboot -display none -nic none -serial file:/tmp/q/serial -qmp unix:/tmp/q/sock,server=on,wait=off  -device virtio-gpu-pci,xres=720,yres=1600 -device virtio-tablet-pci -device virtio-keyboard-pci -device virtio-rng-pci  -drive file=/tmp/root.sqfs,if=virtio,format=raw,readonly=on -kernel /tmp/Image -initrd /tmp/q/initrd  -append 'console=ttyAMA0 rdinit=/init module.sig_enforce=1 systemd.log_level=info systemd.show_status=1 loglevel=7'
