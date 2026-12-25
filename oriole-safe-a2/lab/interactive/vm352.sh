#!/bin/bash
# QEMU virt fixture only: no handset init identity bypass is added to phone code.
set -euo pipefail
source "$(dirname "$0")/env.sh"
export PYTHONPATH="$F"
q=$(mktemp -d "$X/qemu-system.XXXXXXXX")
cd lab/interactive
sed 's/handoff03("offline"/handoff03("power"/' vm03.c > "$q/vm352.c"
/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang -static -Wall -Werror -O2 -I. "$q/vm352.c" -o "$q/init"
python3 -B -c 'from safe.lab_images import cpio;import sys;sys.stdout.buffer.write(cpio({"init":open(sys.argv[1],"rb").read()}))' "$q/init" > "$q/initrd"
printf '%s\n' "$q" > "$X/checks/qemu-system-path"
# USB, host networking, writable disks and handset peripherals are absent.
set +e
timeout -k 2 75 bwrap --unshare-all --new-session --die-with-parent --clearenv \
 --ro-bind "$P/work/build2/hostdb" / --ro-bind "$P/work/ni03/qmods/usr/lib/qemu" /usr/lib/qemu \
 --dev /dev --proc /proc --tmpfs /tmp --ro-bind "$P/work/ni03/virtual/arch/arm64/boot/Image" /tmp/Image \
 --ro-bind "$X/nura.sqfs" /tmp/root.sqfs --bind "$q" /tmp/q --setenv PATH /usr/bin:/bin \
 /usr/bin/qemu-system-aarch64 -M virt,gic-version=3 -cpu max -accel tcg,thread=multi \
 -smp 2 -m 3584 -nodefaults -no-reboot -display none -nic none -serial file:/tmp/q/serial \
 -device virtio-gpu-pci -device virtio-rng-pci -drive file=/tmp/root.sqfs,if=virtio,format=raw,readonly=on \
 -kernel /tmp/Image -initrd /tmp/q/initrd -append 'console=ttyAMA0 rdinit=/init module.sig_enforce=1 systemd.log_level=info systemd.show_status=1 loglevel=7'
rc=$?
set -e
[[ $rc == 124 || $rc == 0 ]]
python3 -B - "$q/serial" "$X/checks/qemu-system-summary.json" <<'PY'
import json,sys
from pathlib import Path
s=Path(sys.argv[1]).read_text(errors='replace')
r=dict(virtual_only=True,systemd_pid1=('systemd[1]' in s),ram_root=('VM03 mounted RAM SquashFS + overlay' in s),no_gpu_probe_started=('nura-gles[' not in s),physical_gs101_test=False)
Path(sys.argv[2]).write_text(json.dumps(r,indent=2)+'\n')
assert r['systemd_pid1'] and r['ram_root'],s[-2000:]
print('PASS ARM64 QEMU system boot: RAM root + systemd PID1; GS101 policies not emulated, no physical eligibility credit')
PY
