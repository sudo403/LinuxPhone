#!/bin/bash
# Actual release init and root-transfer path on diskless virt with no radio, NCM or framebuffer.
set -euo pipefail
umask 077
n=$(dirname "$(realpath "$0")")
w=$(realpath "$n/../..")
export P=$(realpath "$w/../..")
export X=$(mktemp -d "$w/vm-ram.XXXXXXXX")
echo "$X"
mkdir "$X/vm"
cp "$P/work/no-ufs/vm/fixture.dtb" "$X/vm/"
for name in connectivity desktop; do
 v="$P/outputs/oriole-interactive-05.2/$name"
 bash "$n/../oriole-safe-a2/lab/display/vm.sh" combine "$v" "$v" "$X/vm/test"
 timeout -k 3 100 bwrap --unshare-all --new-session --die-with-parent --clearenv \
  --ro-bind "$P/work/build2/hostdb" / --ro-bind "$P/work/ni03/qmods/usr/lib/qemu" /usr/lib/qemu \
  --dev /dev --proc /proc --tmpfs /tmp --ro-bind "$X/vm" /vm --ro-bind "$v/Image" /tmp/Image \
  /usr/bin/qemu-system-aarch64 -M virt,gic-version=3 -cpu max -accel tcg,thread=multi \
  -smp 2 -m 1280 -nodefaults -no-reboot -monitor none -serial stdio -display none -nic none \
  -kernel /tmp/Image -append 'console=ttyAMA0 loglevel=7 cma=128M rdinit=/init oops=panic panic=5 module.sig_enforce=1 bootconfig' \
  -dtb /vm/fixture.dtb -initrd /vm/test > "$X/$name.log"
 grep -E 'TIMER |NI052 DHD|Restarting system' "$X/$name.log"
 grep -q 'TIMER guards OK' "$X/$name.log"
 grep -q 'TIMER request_ns' "$X/$name.log"
 grep -q 'Restarting system' "$X/$name.log"
 if grep -Eq 'TIMER STOP|Kernel panic|BUG:|Oops:|initramfs unpacking failed' "$X/$name.log";then exit 1;fi
 echo "PASS $name without hardware"
done
python3 -IB "$n/return52.py" "$X"
