#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
w="$HOME/Apps/LinuxPhone/work/ni0441"
p="$HOME/Apps/LinuxPhone"
bash kernel.sh virtual
timeout 75 bwrap --unshare-all --new-session --die-with-parent --clearenv \
 --ro-bind "$p/work/build2/hostdb" / --ro-bind "$p/work/ni03/qmods/usr/lib/qemu" /usr/lib/qemu \
 --dev /dev --proc /proc --tmpfs /tmp --ro-bind "$w/virtual/arch/arm64/boot/Image" /tmp/Image \
 /usr/bin/qemu-system-aarch64 -M virt,gic-version=3 -cpu max -accel tcg -smp 2 -m 1024 \
 -nodefaults -no-reboot -display none -nic none -serial stdio -kernel /tmp/Image \
 -append 'console=ttyAMA0 loglevel=7' > "$w/virt.log"
grep N04 "$w/virt.log"
grep -q 'N04 VM 0 0' "$w/virt.log"
! grep -E 'WARNING:|BUG:|Oops:|Kernel panic' "$w/virt.log"
