#!/bin/bash
# No QEMU network, storage, USB passthrough or guest access to the host.
set -euo pipefail
umask 077
n=$(dirname "$(realpath "$0")")
p=$(realpath "$n/../../../../..")
exec 9<"$p"
flock -sn 9 || exit 1
"$p/nura-clean" --check --need-gib 1 --destination "$p/work/ni060/rescue-build"
v=$(realpath "$1")
x=$(mktemp -d "$p/work/ni060/rescue-build/virt.XXXXXXXX")
mkdir "$x/vm"
echo "$x"
cp "$p/work/no-ufs/vm/"{fixture,no-overlay}.dtb "$x/vm"
cp "$v/Image" "$x/vm"
P=$p X=$x bash "$n/../../oriole-safe-a2/lab/display/vm.sh" combine "$v" "$v" "$x/vm/rescue"
vm(){
 timeout -k 2 "$1" bwrap --unshare-all --die-with-parent --new-session --clearenv \
    --ro-bind "$p/work/build2/hostdb" / --dev /dev --proc /proc --tmpfs /tmp \
    --ro-bind "$p/work/dependencies/qmods/usr/lib/qemu" /usr/lib/qemu --ro-bind "$x/vm" /vm \
    /usr/bin/qemu-system-aarch64 -M virt,gic-version=3 -cpu max -accel tcg,thread=multi -smp 2 -m 1024 -nodefaults \
    -no-reboot -monitor none -serial stdio -display none -nic none -kernel /vm/Image \
    -append "console=ttyAMA0 loglevel=7 cma=128M rdinit=/init oops=panic panic=5 module.sig_enforce=1 bootconfig ${2}" "${@:3}"
}
vm 55 '' -dtb /vm/fixture.dtb -initrd /vm/rescue > "$x/independent.log"
for s in 'TIMER guards OK' 'RESCUE independent PID1' 'RESCUE health stop' 'RESCUE RESTART' 'Restarting system';do
 grep -q "$s" "$x/independent.log"
done
! grep -Eq 'Kernel panic|Oops:|BUG:|initramfs unpacking failed' "$x/independent.log" || exit 1
echo 'PASS independent PID1, missing sensors, no block, USB, UI or rootfs, restart'
vm 55 '' > "$x/panic.log"
grep -q 'Kernel panic - not syncing: VFS:' "$x/panic.log"
grep -q 'Rebooting in 5 seconds' "$x/panic.log"
echo 'PASS no initramfs -> panic +5s'
code=0
vm 18 '' -dtb /vm/no-overlay.dtb -initrd /vm/rescue > "$x/refuse.log" || code=$?
test "$code" == 124
grep -q 'TIMER STOP overlay' "$x/refuse.log"
echo 'PASS missing overlay refused, no automatic recovery'
code=0
vm 15 'initcall_debug=1' -dtb /vm/fixture.dtb -initrd /vm/rescue -S > "$x/hang.log" || code=$?
test "$code" == 124
test ! -s "$x/hang.log"
echo 'PASS stopped vCPU before entry requires external intervention'
