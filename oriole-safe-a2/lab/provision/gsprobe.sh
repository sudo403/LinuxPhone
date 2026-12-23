#!/bin/bash
set -eu
cd "$(dirname "$0")"
D=${ORIOLE_VM_DIR:?}
[[ "$D" = /* && -f "$D/root.ext4" && ! -L "$D/root.ext4" ]]
exec timeout 300 bwrap --unshare-all --die-with-parent --new-session --clearenv --ro-bind "$PWD/hostdb" / --dev /dev --proc /proc --tmpfs /tmp --tmpfs /vm --ro-bind "$O/Image" /vm/Image --ro-bind "$PWD/gs-virt/initramfs" /vm/ramdisk --ro-bind "$D/root.ext4" /vm/root.ext4 --setenv PATH /usr/bin:/bin /usr/bin/qemu-system-aarch64 -M virt,gic-version=3 -cpu max -accel tcg,thread=multi -smp 3 -m 1500 -nodefaults -no-reboot -monitor none -serial stdio -display none -nic none -kernel /vm/Image -initrd /vm/ramdisk -append "console=ttyAMA0 loglevel=6 cma=128M pcie_aspm=off samsung_iommu.durchlass=0 rdinit=/init panic=0 module.sig_enforce=1 bootconfig systemd.unit=multi-user.target systemd.show_status=1 random.trust_cpu=on" -drive file=/vm/root.ext4,format=raw,if=none,id=target,readonly=on -device qemu-xhci,id=xhci -device usb-storage,bus=xhci.0,drive=target
