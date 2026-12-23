#!/bin/bash
# Only host QEMU virt with private devices, no passthrough, no disk, no network.
set -euo pipefail
umask 077
cd "$X/vm"
for name in compact fixture no-overlay; do cp "$W/vm/$name.dtb" "$name.dtb"; done
sed 's/oriole-20304-10000/oriole-20303-10000/' "$W/vm/fixture.dts" | "$K/scripts/dtc/dtc" -qqq -I dts -O dtb -o wrong.dtb
sed '/phy@14704000/s/disabled/okay/' "$W/vm/fixture.dts" | "$K/scripts/dtc/dtc" -qqq -I dts -O dtb -o storage.dtb
sed '/^    regulator-1/i\    reboot-mode { mode-normal = <1>; };' "$W/vm/fixture.dts" | "$K/scripts/dtc/dtc" -qqq -I dts -O dtb -o normal.dtb
for t in 27 43; do
    U="$X/unpack-${t}s"
    lz4 -qdc "$U/boot/kernel" > "Image$t"
    cmp "Image$t" "$K/arch/arm64/boot/Image"
    cat "$U/vendor_boot/vendor_ramdisk00" > "ram$t"
    dd if=/dev/zero bs=1 count=12 status=none >> "ram$t"
    cat "$U/boot/ramdisk" >> "ram$t"
    "$P/work/build2/bootconfig" -a "$U/vendor_boot/bootconfig" "ram$t"
done
cp "$X/unpack-27s/boot/ramdisk" bare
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
if [[ ${1-} == refused ]]; then
    probe fixture invalid 27 refusal.log refused 37
    exit
fi
probe fixture ram27 27 timer27.log reboot 55 &
p=$!
probe fixture ram43 43 timer43.log reboot 75 &
q=$!
probe fixture bare 27 bare.log vendor-fragment 10 &
a=$!
probe compact ram27 27 foreign.log board 10 &
b=$!
wait "$a"; wait "$b"
probe no-overlay ram27 27 overlay.log overlay 9 &
a=$!
probe wrong ram43 43 wrong.log overlay 9 &
b=$!
wait "$a"; wait "$b"
probe storage ram43 43 storage.log tree 9 &
a=$!
probe normal ram27 27 normal.log normal-mode 9 &
b=$!
wait "$a"; wait "$b"; wait "$p"; wait "$q"
python3 - <<'PY'
from pathlib import Path
import re
for sec in (27,43):
 s=Path(f'timer{sec}.log').read_text()
 a,b=[int(re.search('TIMER '+key+'_ns ([0-9]+)',s)[1]) for key in ('entry','request')]
 assert sec*10**9<=b-a<(sec+1)*10**9
 print(f'{sec}s PID1 to pre-syscall stamp {(b-a)/1e9:.9f} s')
PY
