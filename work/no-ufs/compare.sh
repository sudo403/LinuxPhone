#!/bin/bash
set -u
cd "$W/vm"
try_vm() {
 local name=$1
 shift
 timeout 13 bwrap --unshare-all --die-with-parent --new-session --clearenv --ro-bind "$P/work/build2/hostdb" / --dev /dev --proc /proc --tmpfs /tmp --ro-bind "$W/vm" /vm --setenv PATH /usr/bin:/bin /usr/bin/qemu-system-aarch64 -M virt,gic-version=3 -cpu max -accel tcg,thread=multi -smp 2 -nodefaults -no-reboot -monitor none -serial stdio -display none -nic none -kernel /vm/Image -initrd /vm/combined -append "earlycon=pl011,mmio32,0x09000000 console=ttyAMA0 loglevel=7 $(cat "$W/cmd")" "$@" >"$name.log" 2>&1
 echo "$name" $?; tail -4 "$name.log" |cut -c1-151
}
try_vm simple -m 1024 &
try_vm devices -m 1024 -device qemu-xhci,id=usb -device usb-kbd,bus=usb.0 -device usb-tablet,bus=usb.0 &
try_vm synthetic -m 1024 -dtb /vm/fixture.dtb &
wait
