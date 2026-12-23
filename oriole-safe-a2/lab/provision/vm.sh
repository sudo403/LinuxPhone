#!/bin/bash
set -eu
cd "$(dirname "$0")"
D=${ORIOLE_VM_DIR:?}
[[ "$D" = /* && -f "$D/root.ext4" && ! -L "$D/root.ext4" ]]
[[ $(stat -c%s "$D/root.ext4") = 2684354560 && ! -e "$D/tree" && -f "$D/repo.ext4" ]]
exec timeout 1500 bwrap --unshare-all --die-with-parent --new-session --clearenv --ro-bind "$PWD/hostdb" / --dev /dev --proc /proc --tmpfs /tmp --tmpfs /vm --ro-bind "$PWD/guest/vm-kernel" /vm/Image --ro-bind "$PWD/guest/initramfs" /vm/ramdisk --ro-bind "$D/repo.ext4" /vm/repo.ext4 --bind "$D/root.ext4" /vm/root.ext4 --setenv PATH /usr/bin:/bin /usr/bin/qemu-system-aarch64 -M virt,gic-version=3 -cpu max -accel tcg,thread=multi -smp 3 -m 1000 -nodefaults -no-reboot -monitor none -serial stdio -display none -nic none -kernel /vm/Image -initrd /vm/ramdisk -append "console=ttyAMA0 loglevel=4 panic=2 random.trust_cpu=on" -drive file=/vm/root.ext4,format=raw,if=none,id=target,cache=writeback -device virtio-blk-pci,drive=target,disable-legacy=on -drive file=/vm/repo.ext4,format=raw,if=none,id=source,readonly=on -device virtio-blk-pci,drive=source,disable-legacy=on
