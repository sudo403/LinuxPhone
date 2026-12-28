#!/bin/bash
# Only QEMU virt, no USB, networking, host disks, GS101 DT, or firmware.
set -euo pipefail
umask 077
n=$(dirname "$(realpath "$0")")
s=$(realpath "$n/../..")
p=$(realpath "$s/../../..")
v=$p/outputs/oriole-interactive-05.0/wifi-probe
x=$(mktemp -d "$p/work/ni050/module-vm.XXXXXXXX")
echo "$x"
mkdir "$x/vm"
/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android35-clang \
    -static -s -Wall -Werror -O2 "$n/vm-init.c" -o "$x/init"
cd "$s/oriole-safe-a2"
h=$p/work/live/hostdb
for file in regulatory.db regulatory.db.p7s;do
 "$h/lib/ld-musl-x86_64.so.1" --library-path "$h/lib:$h/usr/lib" "$h/usr/bin/unsquashfs" -cat \
    "$p/outputs/oriole-interactive-05.0/desktop/nura.sqfs" "usr/lib/firmware/$file" > "$x/$file"
 test -s "$x/$file"
done
python3 -B - "$x" "$v" "$p/work/ni050/symbols/wifi-probe/bcmdhd4389.ko" <<'PY'
from pathlib import Path
import sys, subprocess
from safe.lab_images import cpio
x,v,ko=map(Path,sys.argv[1:])
unsigned=ko.read_bytes()
signed=subprocess.check_output(['zstd','-dc',v/'bcmdhd4389.ko.zst'])
if not signed.startswith(unsigned) or signed==unsigned:raise ValueError('module')
(x/'vm/init.gz').write_bytes(cpio({'init':(x/'init').read_bytes(),'unsigned.ko':unsigned,'signed.ko':signed,
    'regulatory.db':(x/'regulatory.db').read_bytes(),'regulatory.db.p7s':(x/'regulatory.db.p7s').read_bytes()}))
PY
timeout -k 4 100 bwrap --unshare-all --die-with-parent --new-session --clearenv \
 --ro-bind "$p/work/build2/hostdb" / --dev /dev --proc /proc --tmpfs /tmp \
 --ro-bind "$p/work/ni03/qmods/usr/lib/qemu" /usr/lib/qemu --ro-bind "$x/vm" /vm \
 --ro-bind "$v/Image" /tmp/Image \
 /usr/bin/qemu-system-aarch64 -M virt,gic-version=3 -cpu max -accel tcg,thread=multi -smp 2 -m 1024 \
 -nodefaults -no-reboot -monitor none -serial stdio -display none -nic none \
 -kernel /tmp/Image -initrd /vm/init.gz \
 -append 'console=ttyAMA0 loglevel=7 cma=128M rdinit=/init oops=panic panic=5 module.sig_enforce=1 firmware_class.path=/ ni050_module_vm' > "$x/log"
grep -F 'NI050 VM unsigned rejected' "$x/log"
grep -F '_dhd_module_init' "$x/log" | sed -n "1p"
test "$(grep -c 'failed to get device node of BRCM WLAN' "$x/log")" = 1
grep -F 'NI050 VM signed result -19 end' "$x/log"
grep -F 'Power down' "$x/log"
if grep -Eq 'Kernel panic|Oops:|BUG:|Unknown symbol|WARNING:|failed to load regulatory.db|regulatory.db is malformed' "$x/log"; then exit 1;fi
echo 'PASS VM kernel verified signature and entered DHD init. No physical endpoint.'
