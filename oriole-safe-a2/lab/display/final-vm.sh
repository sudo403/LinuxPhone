#!/bin/bash
# Only execute AFTER the linked kernel and all boot images have been audited.
set -euo pipefail
umask 077
cd "$F"
M=$X/vm
C=$V/checks
cmp "$X/unpack/boot/ramdisk" "$V/initramfs"
cmp "$X/unpack/vendor_boot/vendor_ramdisk00" "$V/vendor.cpio.lz4"
cmp "$X/unpack/vendor_boot/bootconfig" "$V/bootconfig"
lz4 -qdc "$X/unpack/boot/kernel" > "$M/Image"
cmp "$M/Image" "$K/arch/arm64/boot/Image"
printf '%s %s' "$(sed -n 's/^vendor command line args: //p' "$C/vendor_boot.txt")" \
    "$(sed -n 's/^command line args: //p' "$C/boot.txt")" > "$M/cmd"
grep -q 'rdinit=/init panic=0 module.sig_enforce=1 bootconfig' "$M/cmd"
bash lab/display/vm.sh init
bash lab/display/vm.sh combine "$V" "$V" ram
cp "$V/initramfs" "$M/bare"
bash lab/display/vm.sh fixture ram Image reboot "$C/no-devices.log" > "$C/no-devices-result.txt" &
pid1=$!
python3 lab/display/screen_vm.py Image ram "$C" >"$C/screen-vm-result.txt" &
pid2=$!
negative(){
    bash lab/display/vm.sh "$1" "$2" Image "$3" "$C/reject-$1.log" >"$C/reject-$1.txt"
}
negative fixture bare vendor-fragment & a=$!
negative compact ram board & b=$!
wait "$a"; wait "$b"
negative no-overlay ram overlay & a=$!
negative wrong ram overlay & b=$!
wait "$a"; wait "$b"
negative storage ram tree & a=$!
negative normal ram normal-mode & b=$!
wait "$a"; wait "$b"
wait "$pid1"; wait "$pid2"
grep -Eq 'screen=1 usb=1111221000 dead=000 kmsg=[1-9]' "$C/no-devices.log"
cat "$C/no-devices-result.txt" "$C/screen-vm-result.txt"
grep -h 'TIMER STOP' "$C"/reject-*.txt
