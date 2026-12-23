#!/bin/bash
# vm.sh TESTSKRIPT [Kernelparameter] - Skript relativ zu ~/nacht/mfc/sim
cd ~/nacht/mfc
timeout ${T:-600} qemu-system-x86_64 -enable-kvm -cpu host -smp 4 -m 4G -nographic -no-reboot -nic none \
 -kernel vm/arch/x86/boot/bzImage \
 -fsdev local,id=wurzel,path=/,security_model=none,readonly=on,multidevs=remap -device virtio-9p-pci,fsdev=wurzel,mount_tag=/dev/root \
 -virtfs local,path=$HOME/nacht/mfc,mount_tag=work,security_model=none,multidevs=remap \
 -append "console=ttyS0 root=/dev/root rootfstype=9p rootflags=trans=virtio,version=9p2000.L,msize=512000,cache=loose ro init=$HOME/nacht/mfc/sim/init.sh mfctest=$1 cma=768M@0-3G nokaslr panic=-1 loglevel=6 quiet $2" < /dev/null
