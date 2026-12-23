#!/bin/bash
# Only host QEMU virt with private devices, no passthrough, no disk, no network.
set -euo pipefail
umask 077
cd "$X/vm"
for name in compact fixture no-overlay; do cp "$W/vm/$name.dtb" "$name.dtb"; done
sed 's/oriole-20304-10000/oriole-20303-10000/' "$W/vm/fixture.dts" | "$K/scripts/dtc/dtc" -qqq -I dts -O dtb -o wrong.dtb
sed '/phy@14704000/s/disabled/okay/' "$W/vm/fixture.dts" | "$K/scripts/dtc/dtc" -qqq -I dts -O dtb -o storage.dtb
sed '/^    regulator-1/i\    reboot-mode { mode-normal = <1>; };' "$W/vm/fixture.dts" | "$K/scripts/dtc/dtc" -qqq -I dts -O dtb -o normal.dtb
for t in 7; do
    U="$X/unpack-${t}s"
    lz4 -qdc "$U/boot/kernel" > "Image$t"
    cmp "Image$t" "$K/arch/arm64/boot/Image"
    cat "$U/vendor_boot/vendor_ramdisk00" > "ram$t"
    dd if=/dev/zero bs=1 count=12 status=none >> "ram$t"
    cat "$U/boot/ramdisk" >> "ram$t"
    "$P/work/build2/bootconfig" -a "$U/vendor_boot/bootconfig" "ram$t"
done
cp "$X/unpack-7s/boot/ramdisk" bare
probe() {
    local dt=$1 ram=$2 sec=$3 logfile=$4 expected=$5 max=$6 code=0
    timeout --kill-after=3s "$max" bwrap --unshare-all --die-with-parent --new-session --clearenv \
      --ro-bind "$P/work/build2/hostdb" / --dev /dev --proc /proc --tmpfs /tmp \
      --ro-bind "$X/vm" /vm --setenv PATH /usr/bin:/bin /usr/bin/qemu-system-aarch64 \
      -M virt,gic-version=3 -cpu max -accel tcg,thread=multi -smp 2 -m 1024 -nodefaults \
      -no-reboot -monitor none -serial stdio -display none -nic none -dtb "/vm/$dt.dtb" \
      -kernel "/vm/Image$sec" -initrd "/vm/$ram" \
      -append "console=ttyAMA0 loglevel=7 $(cat "$W/cmd")" >"$logfile" 2>&1 || code=$?
    echo "$logfile exit=$code"
    grep -E 'TIMER |Restarting system|Reboot failed' "$logfile"
    if grep -Eq 'Kernel panic|Oops:|BUG:|initramfs unpacking failed|Reboot failed' "$logfile"; then return 1; fi
    if [[ $expected == reboot ]]; then
        [[ $code == 0 ]]
        [[ $(grep -c 'TIMER request_ns' "$logfile") == 1 ]]
        [[ $(grep -c 'Restarting system' "$logfile") == 1 ]]
        grep -q 'TIMER guards OK' "$logfile"
        grep -q 'Restarting system' "$logfile"
        ! grep -q 'TIMER STOP' "$logfile"
    elif [[ $expected == refused ]]; then
        [[ $code == 124 ]]
        [[ $(grep -c 'TIMER request_ns' "$logfile") == 1 ]]
        grep -q 'TIMER STOP reboot-returned' "$logfile"
        ! grep -q 'Restarting system' "$logfile"
    else
        [[ $code == 124 ]]
        grep -q "TIMER STOP $expected" "$logfile"
        ! grep -Eq 'TIMER request_ns|Restarting system' "$logfile"
    fi
}

probe fixture ram7 7 timer7.log reboot 27 &
p=$!
probe fixture invalid 7 refusal.log refused 18 &
q=$!
probe fixture bare 7 bare.log vendor-fragment 15 &
a=$!
probe compact ram7 7 foreign.log board 15 &
b=$!
wait "$a"; wait "$b"; wait "$p"; wait "$q"
probe no-overlay ram7 7 overlay.log overlay 15 &
a=$!
probe wrong ram7 7 wrong.log overlay 15 &
b=$!
probe storage ram7 7 storage.log tree 15 &
c=$!
probe normal ram7 7 normal.log normal-mode 15 &
d=$!
wait "$a"; wait "$b"; wait "$c"; wait "$d"
python3 - <<'VM'
from pathlib import Path
import re
for case in ('timer7','refusal'):
 s=Path(case+'.log').read_text()
 a,b=[int(re.search('TIMER '+key+'_ns ([0-9]+)',s)[1]) for key in ('entry','request')]
 assert 7*10**9<=b-a<8*10**9
 print(case,'PID1 delta ns',b-a)
VM
