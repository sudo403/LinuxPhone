#!/bin/bash
set -euo pipefail
d=$(mktemp -d "$X/fault.XXXXXXXX")
python3 - "$d" <<'PY'
from lab.interactive.userspace import *
build(Path(sys.argv[1]),Path(os.environ['T'])/'vendor.cpio.lz4',[src/k for k in ('fault.c','power.c','input.c','usb.c')])
PY
bash lab/display/vm.sh combine "$V" "$d" "$X/vm/fault"
cd "$X/vm"
log="$V/checks/fault.log"
timeout 40 bwrap --unshare-all --die-with-parent --new-session --clearenv \
  --ro-bind "$P/work/build2/hostdb" / --dev /dev --proc /proc --tmpfs /tmp \
  --ro-bind "$X/vm" /vm --setenv PATH /usr/bin:/bin /usr/bin/qemu-system-aarch64 \
  -M virt,gic-version=3 -cpu max -accel tcg,thread=multi -smp 2 -m 1024 -nodefaults \
  -no-reboot -monitor none -serial stdio -display none -nic none -dtb /vm/fixture.dtb \
  -kernel /vm/Image -initrd /vm/fault -append "console=ttyAMA0 loglevel=7 $(cat cmd)" >"$log"
grep -q 'screen=2 respawns=2 reason=1' "$log"
test "$(grep -c 'GUI respawn' "$log")" = 2
test "$(grep -c 'Restarting system' "$log")" = 1
for p in 'wrong overlay' 'normal normal-mode' 'storage tree'; do
    read -r dt stop <<<"$p"
    bash "$F/lab/display/vm.sh" "$dt" ni Image "$stop" "$V/checks/$dt.log"
done
