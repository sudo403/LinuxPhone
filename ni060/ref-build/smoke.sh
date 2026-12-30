#!/bin/bash
# Boot donor ARM64 kernel only on virt, NIC-less and diskless, test package loader separately.
set -euo pipefail
umask 077
n=$(dirname "$(realpath "$0")")
w=$(realpath "$n/../../..")
p=$(realpath "$w/../..")
b=$w/ref-build
o=$p/outputs/oriole-interactive-06.0/reference
exec 9<"$p"; flock -sn 9 || exit 1
"$p/nura-clean" --check --need-gib 1 --destination "$b"
cd "$b"
cmp "$o/vmlinuz" root/boot/vmlinuz
cmp "$o/gs101-oriole.dtb" root/boot/dtbs/exynos/google/gs101-oriole.dtb
lz4 -qdc "$o/vmlinuz" >Image
python3 -IB - "$n" "$p" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0,str(Path(sys.argv[1]).parents[1]/'oriole-safe-a2'))
from safe.ramdisk import verify
from safe.lab_images import cpio
init=b'''#!/bin/busybox sh
export PATH=/bin
/bin/busybox --install -s /bin
echo "REFERENCE KERNEL $(uname -r)"
[ "$(uname -r)" = 7.3.11-gs101-r339 ] && echo "REFERENCE EARLY PASS"
poweroff -f
while :;do sleep 2;done
'''
Path('smoke.cpio.gz').write_bytes(cpio({'init':init,'bin/busybox':verify(Path(sys.argv[2])/'work')}))
PY
timeout -k 2 65 bwrap --unshare-all --die-with-parent --new-session --clearenv \
 --ro-bind "$p/work/build2/hostdb" / --dev /dev --proc /proc --tmpfs /tmp \
 --ro-bind "$p/work/dependencies/qmods/usr/lib/qemu" /usr/lib/qemu --ro-bind "$b/Image" /tmp/kernel --ro-bind "$b/smoke.cpio.gz" /tmp/initrd \
 /usr/bin/qemu-system-aarch64 -M virt,gic-version=3 -cpu max -accel tcg,thread=multi -smp 2 -m 1024 -nodefaults \
 -no-reboot -monitor none -serial stdio -display none -nic none -kernel /tmp/kernel -initrd /tmp/initrd \
 -append 'console=ttyAMA0 loglevel=6 cma=128M rdinit=/init oops=panic panic=5 module.sig_enforce=1' > boot.log
grep -F 'REFERENCE EARLY PASS' boot.log
if grep -E 'BUG:|Oops:|Kernel panic' boot.log; then exit 1; fi
for program in ffmpeg nmcli; do
 flag=--version
 if [[ $program == ffmpeg ]]; then flag=-version;fi
 bwrap --unshare-all --die-with-parent --new-session --clearenv --ro-bind /usr /usr \
 --symlink usr/lib /lib --symlink usr/lib /lib64 --ro-bind "$p/work/dependencies/mesa/host/usr" /host \
 --setenv LD_LIBRARY_PATH /host/lib --ro-bind "$b/root" /guest --dev /dev --proc /proc --tmpfs /tmp \
 /host/bin/qemu-aarch64 -L /guest /guest/usr/bin/"$program" "$flag" >"$program.log"
 head -1 "$program.log"
done
