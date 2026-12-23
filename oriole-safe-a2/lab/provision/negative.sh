#!/bin/bash
set -eu
cd "$(dirname "$0")"
exec timeout 22 bwrap --unshare-all --die-with-parent --new-session --clearenv --ro-bind "$PWD/hostdb" / --dev /dev --proc /proc --tmpfs /tmp --tmpfs /vm --ro-bind "$O/Image" /vm/Image --ro-bind "$PWD/check/ram/combined" /vm/ramdisk --setenv PATH /usr/bin:/bin /usr/bin/qemu-system-aarch64 -M virt,gic-version=3 -cpu max -accel tcg,thread=multi -smp 2 -m 640 -nodefaults -no-reboot -monitor none -serial stdio -display none -nic none -kernel /vm/Image -initrd /vm/ramdisk -append "console=ttyAMA0 loglevel=6 cma=128M pcie_aspm=off samsung_iommu.durchlass=0 rdinit=/init panic=0 module.sig_enforce=1 bootconfig systemd.unit=multi-user.target systemd.show_status=1 random.trust_cpu=on"
