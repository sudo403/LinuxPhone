#!/bin/bash
# Synthetic platform binding with no MMIO, disk, host USB or network.
# Never assert the qualification property, even in the VM.
set -euo pipefail
umask 077
n=$(dirname "$(realpath "$0")")
p=$(realpath "$n/../../../../..")
v=$p/outputs/oriole-interactive-05.1/storage-probe
k=$(realpath "$1")
x=$(mktemp -d "$p/work/ni051/gate.XXXXXXXX")
mkdir "$x/vm"
echo "$x"
cmp "$k/arch/arm64/boot/Image" "$v/Image"
cp "$v/Image" "$x/vm"
P=$p X=$x bash "$n/../../oriole-safe-a2/lab/display/vm.sh" combine "$v" "$v" "$x/vm/boot"
python3 - "$p/work/no-ufs/vm/fixture.dts" "$x/vm/lab.dts" <<'PY'
from pathlib import Path
import sys
s=Path(sys.argv[1]).read_text()
start=s.rindex('    soc@0 {')
assert 'google,gs101-ufs' not in s and 'nura,storage-qualification-complete' not in s
s=s[:start]+'''    soc@0 {
        compatible = "simple-bus";
        #address-cells = <2>;
        #size-cells = <2>;
        ranges;
        ufs@14700000 { compatible = "google,gs101-ufs"; status = "okay"; };
        phy@14704000 { status = "okay"; };
    };
    regulator-1 { status = "disabled"; };
};
'''
Path(sys.argv[2]).write_text(s)
PY
"$k/scripts/dtc/dtc" -qq -I dts -O dtb "$x/vm/lab.dts" -o "$x/vm/lab.dtb"
timeout -k 4 85 bwrap --unshare-all --die-with-parent --new-session --clearenv \
  --ro-bind "$p/work/build2/hostdb" / --dev /dev --proc /proc --tmpfs /tmp \
  --ro-bind "$p/work/ni03/qmods/usr/lib/qemu" /usr/lib/qemu --ro-bind "$x/vm" /vm \
  /usr/bin/qemu-system-aarch64 -M virt,gic-version=3 -cpu max -accel tcg,thread=multi -smp 2 -m 1024 \
  -nodefaults -no-reboot -monitor none -serial stdio -display none -nic none \
  -kernel /vm/Image -dtb /vm/lab.dtb -initrd /vm/boot \
  -append 'console=ttyAMA0 loglevel=7 cma=128M rdinit=/init oops=panic panic=5 module.sig_enforce=1 bootconfig' > "$x/log"
grep -F 'NI050 BLOCKED UFS qualification pending' "$x/log"
grep -F 'TIMER guards OK' "$x/log"
grep -F 'RESCUE RESTART' "$x/log"
grep -F 'Restarting system' "$x/log"
if grep -Eq 'NI050 (ALLOW|COMPLETE|GPT)|Kernel panic|Oops:|BUG:' "$x/log"; then exit 1;fi
echo 'PASS synthetic platform matched the GS101 driver and refused admission without issuing storage commands'
