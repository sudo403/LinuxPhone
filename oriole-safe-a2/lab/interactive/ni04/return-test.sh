#!/bin/bash
# Two diskless virt fixtures. Neither guest gets a USB, network or block backend.
set -euo pipefail
umask 077
cd "$(dirname "$0")/../../.."
export P="$HOME/Apps/LinuxPhone" PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1
w="$P/work/ni050"
v="$P/outputs/oriole-interactive-04.4-adb"
export X="$(mktemp -d "$w/return.XXXXXXXX")"
echo "$X"
mkdir "$X/vm"
python3 - "$X" "$v" <<'PY'
from lab.interactive.userspace import build,src,Path,sys
build(Path(sys.argv[1]),Path(sys.argv[2])/'vendor.cpio.lz4',[src/'ui.c',src/'ni04/no-display.c'])
PY
bash lab/display/vm.sh combine "$v" "$X" "$X/vm/test"
cp "$P/work/no-ufs/vm/fixture.dtb" "$X/vm/"
run() {
 timeout -k 3 55 bwrap --unshare-all --new-session --die-with-parent --clearenv \
  --ro-bind "$P/work/build2/hostdb" / --ro-bind "$P/work/ni03/qmods/usr/lib/qemu" /usr/lib/qemu \
  --dev /dev --proc /proc --tmpfs /tmp --ro-bind "$X/vm" /vm \
  --ro-bind "${NI050_BUILD:?}/physical/arch/arm64/boot/Image" /tmp/Image \
  /usr/bin/qemu-system-aarch64 -M virt,gic-version=3 -cpu max -accel tcg,thread=multi \
  -smp 2 -m 1024 -nodefaults -no-reboot -monitor none -serial stdio -display none -nic none \
  -kernel /tmp/Image -append 'console=ttyAMA0 loglevel=7 cma=128M rdinit=/init oops=panic panic=5 module.sig_enforce=1 bootconfig' "$@"
}
run -dtb /vm/fixture.dtb -initrd /vm/test > "$X/gui.log"
# With neither initramfs nor disks, Linux panics on missing root.
run > "$X/panic.log"
python3 - "$X" <<'PY'
from pathlib import Path
import sys,re
gui,panic=[(Path(sys.argv[1])/name).read_text() for name in ('gui.log','panic.log')]
t=[int(re.search('TIMER '+k+'_ns +([0-9]+)',gui)[1]) for k in ('entry','request')]
assert 'VM kernel panic_on_oops=1 panic=5' in gui
assert re.search(r'NI031 ERROR stage=Receive code=Emergency_\d+ fn=gate31 .* reason=7 .* bytes=176160768 ',gui)
assert 'TIMER guards OK' in gui and 'Kernel panic' not in gui and 'TIMER STOP' not in gui
assert gui.count('Restarting system')==1 and gui.count('TIMER request_ns')==1
assert 12e9<=t[1]-t[0]<15e9 and 'NI03 systemd handoff' not in gui
assert 'Kernel panic - not syncing: VFS:' in panic and 'Rebooting in 5 seconds' in panic
print('PASS no fb/USB, no delivery completion, request_ns after entry', t[1]-t[0])
print('PASS VFS panic -> emergency restart, QEMU only')
PY
