#!/bin/bash
# Only QEMU virt. No host block devices, USB passthrough, network or privileged guest mounts.
set -euo pipefail
umask 077
cd "$W/vm"
qemu() {
    bwrap --unshare-all --die-with-parent --new-session --clearenv \
        --ro-bind "$P/work/build2/hostdb" / --dev /dev --proc /proc --tmpfs /tmp \
        --bind "$W/vm" /vm --setenv PATH /usr/bin:/bin /usr/bin/qemu-system-aarch64 \
        -cpu max -accel tcg,thread=multi -smp 2 -m 1024 -nodefaults -no-reboot \
        -monitor none -serial stdio -display none -nic none \
        -device qemu-xhci,id=usb -device usb-kbd,bus=usb.0 -device usb-tablet,bus=usb.0 "$@"
}
qemu -M virt,gic-version=3,dumpdtb=/vm/virt.dtb
DTC=$K/scripts/dtc/dtc
"$DTC" -qqq -I dtb -O dts virt.dtb > virt.dts
# Extra nodes in a separate VM-only fixture. Never include it in the boot kit.
python3 - <<'PY'
from pathlib import Path
s=Path('virt.dts').read_text()
assert s.count('compatible = "linux,dummy-virt";')==1
s=s.replace('compatible = "linux,dummy-virt";','compatible = "linux,dummy-virt", "google,gs101-oriole";')
s=s.replace('chosen {','chosen {\n        oriole,first-boot = "oriole-20304-10000";',1)
s+='''\n/ {
    soc@0 {
        status = "disabled";
        ufs@14700000 { status = "disabled"; };
        phy@14704000 { status = "disabled"; };
    };
    regulator-1 { status = "disabled"; };
};
'''
Path('fixture.dts').write_text(s)
PY
"$DTC" -qqq -I dts -O dtb fixture.dts -o fixture.dtb
# Repack the padded 1 MiB dump before using it as an external DTB.
"$DTC" -qqq -I dts -O dtb virt.dts -o compact.dtb
sed '/oriole,first-boot =/d' fixture.dts | "$DTC" -qqq -I dts -O dtb -o no-overlay.dtb
if [[ ${1-} == dt-only ]]; then exit; fi
lz4 -qdc "$W/extract-boot/kernel" > Image
cmp Image "$K/arch/arm64/boot/Image"
cat "$W/extract-vendor_boot/vendor_ramdisk00" "$W/extract-boot/ramdisk" > combined
"$P/work/build2/bootconfig" -a "$W/extract-vendor_boot/bootconfig" combined
cp "$W/extract-boot/ramdisk" generic
run() {
    local ram=$1 dt=$2 log=$3 expected=$4 rc=0
    local args=$(cat "$W/cmd")
    if [[ $ram == oldgap ]]; then args=$(cat "$P/work/no-ufs/cmd"); fi
    timeout "$5" bwrap --unshare-all --die-with-parent --new-session --clearenv \
        --ro-bind "$P/work/build2/hostdb" / --dev /dev --proc /proc --tmpfs /tmp \
        --ro-bind "$W/vm" /vm --setenv PATH /usr/bin:/bin /usr/bin/qemu-system-aarch64 \
        -cpu max -accel tcg,thread=multi -smp 2 -m 1024 -nodefaults -no-reboot \
        -monitor none -serial stdio -display none -nic none \
        -device qemu-xhci,id=usb -device usb-kbd,bus=usb.0 -device usb-tablet,bus=usb.0 \
        -M virt,gic-version=3 -dtb "/vm/$dt.dtb" -kernel /vm/Image -initrd "/vm/$ram" \
        -append "earlycon=pl011,mmio32,0x09000000 $args console=ttyAMA0 loglevel=7" >"$log" 2>&1 || rc=$?
    echo "vm $log rc=$rc"; [[ "$rc" == 124 ]]
    grep -F "ORIOLE STOP $expected" "$log"
    if grep -Eq 'Kernel panic|Oops:|BUG:|initramfs unpacking failed' "$log"; then exit 1; fi
}
# Regression for the first probe with the inter-fragment gap seen in ABL.
cmp "$OLD/Image.lz4" "$O/Image.lz4"
[[ $(stat -c%s "$OLD/vendor.cpio.lz4") == 292 ]]
cat "$OLD/vendor.cpio.lz4" > oldgap
dd if=/dev/zero bs=1 count=12 status=none >> oldgap
cat "$OLD/generic.cpio.lz4" >> oldgap
"$P/work/build2/bootconfig" -a "$OLD/bootconfig" oldgap
run oldgap compact old-gap.log board 12 &
g=$!
run generic compact single.log vendor-fragment 12 &
s=$!
run combined compact foreign.log board 12 &
f=$!
run combined no-overlay no-overlay.log overlay 12 &
m=$!
run combined fixture fixture.log udc 48 &
u=$!
wait "$g"
wait "$s"
wait "$f"
wait "$m"
wait "$u"
grep -F 'ORIOLE P2 INIT' fixture.log
grep -F 'ORIOLE TREE oriole-20304-10000 UFS-off' fixture.log
grep -E 'input: .*QEMU USB Keyboard' fixture.log
grep -E 'input: .*QEMU USB Tablet' fixture.log
