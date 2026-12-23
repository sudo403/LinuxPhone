#!/bin/bash
# Synthetic virt DT only, no host devices, network, or writable host mounts.
set -euo pipefail
umask 077
cd "$X/vm"
case "${1-}" in
  init)
    for name in compact fixture no-overlay; do cp "$W/vm/$name.dtb" "$name.dtb"; done
    sed 's/oriole-20304-10000/oriole-20303-10000/' "$W/vm/fixture.dts" | "$K/scripts/dtc/dtc" -qqq -I dts -O dtb -o wrong.dtb
    sed '/phy@14704000/s/disabled/okay/' "$W/vm/fixture.dts" | "$K/scripts/dtc/dtc" -qqq -I dts -O dtb -o storage.dtb
    sed '/^    regulator-1/i\    reboot-mode { mode-normal = <1>; };' "$W/vm/fixture.dts" | "$K/scripts/dtc/dtc" -qqq -I dts -O dtb -o normal.dtb
    exit ;;
  combine)
    cat "$2/vendor.cpio.lz4" >"$4"
    dd if=/dev/zero bs=1 count=12 status=none >> "$4"
    cat "$3/generic.cpio.lz4" >>"$4"
    "$P/work/build2/bootconfig" -a "$2/bootconfig" "$4"
    exit ;;
esac
dt=$1 ram=$2 image=$3 expected=$4 log=$5
max=75
if [[ $expected != reboot ]]; then max=15; fi
code=0
timeout --kill-after=3s "$max" bwrap --unshare-all --die-with-parent --new-session --clearenv \
    --ro-bind "$P/work/build2/hostdb" / --dev /dev --proc /proc --tmpfs /tmp \
    --ro-bind "$X/vm" /vm --setenv PATH /usr/bin:/bin /usr/bin/qemu-system-aarch64 \
    -M virt,gic-version=3 -cpu max -accel tcg,thread=multi -smp 2 -m 1024 -nodefaults \
    -no-reboot -monitor none -serial stdio -display none -nic none -dtb "/vm/$dt.dtb" \
    -kernel "/vm/$image" -initrd "/vm/$ram" \
    -append "console=ttyAMA0 loglevel=7 $(cat cmd)" >"$log" 2>&1 || code=$?
echo "$log exit=$code"
grep -E 'TIMER |Restarting system|Reboot failed' "$log"
if grep -Eq 'Kernel panic|Oops:|BUG:|initramfs unpacking failed|Reboot failed' "$log"; then exit 1; fi
if [[ $expected = reboot ]]; then
    [[ $code == 0 ]]
    python3 - "$log" <<'PY'
import sys,re
s=open(sys.argv[1]).read()
a,b=[int(re.search('TIMER '+key+'_ns ([0-9]+)',s)[1]) for key in ('entry','request')]
beats=[int(t) for t in re.findall(r'NURA ND45-A1 PID=1 beat=\d+ uptime_ms=(\d+)',s)]
assert 45*10**9<=b-a<47*10**9 and s.count('Restarting system')==1 and s.count('TIMER request_ns')==1
assert 'TIMER guards OK' in s and 'TIMER STOP' not in s and 40<=len(beats)<=46 and beats==sorted(set(beats))
print('PID 1 delta_ns',b-a,'beats',len(beats))
PY
else
    [[ $code == 124 ]]
    grep -q "TIMER STOP $expected" "$log"
    if grep -Eq 'TIMER request_ns|Restarting system|NURA ND45' "$log"; then exit 1; fi
fi
