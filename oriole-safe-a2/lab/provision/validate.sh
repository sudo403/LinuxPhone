#!/bin/bash
set -euo pipefail
PYTHONPATH=../fork python3 -m safe.lab_images "$K" . "$O" "$P/diagnostic-inputs" "$ORIOLE_VM_DIR/root.ext4" >check/roundtrip.log
unpack_bootimg --boot_img "$O/boot.img" --out check/boot >check/boot.log
cmp check/boot/kernel "$O/Image.lz4"
for mode in ram external; do
    unpack_bootimg --boot_img "$O/$mode/vendor_boot.img" --out "check/$mode" >"check/$mode.log"
    cp "$O/$mode/initramfs.cpio.gz" "check/$mode/combined"
    ./bootconfig -a "$O/$mode/bootconfig" "check/$mode/combined"
    ./bootconfig -l "check/$mode/combined" >"check/$mode.xbc"
    cmp "check/$mode.xbc" "$O/$mode/bootconfig"
    gzip -dc "$O/$mode/initramfs.cpio.gz" | cpio -itv --quiet >"check/$mode.cpio"
    cmp "check/$mode/dtb" "$O/gs101-oriole.dtb"
    cmp "check/$mode/vendor_ramdisk00" "$O/$mode/initramfs.cpio.gz"
    cmp "check/$mode/bootconfig" "$O/$mode/bootconfig"
done
cat check/roundtrip.log
