#!/bin/bash
# Disposable offline reproduction on the build host. No actual handset clients.
set -euo pipefail
umask 077
source "$(dirname "$0")/env.sh"
test -z "${NI_MESA-}" || test -d "$NI_MESA/runtime"
original="${1:-$V}"
python3 lab/interactive/release_check.py "$original"
base="$X"
df -h "$base"
X=$(mktemp -d "$base/offline.XXXXXXXX")
export X V="$X/oriole-interactive-02" O="$X/oriole-interactive-02"
echo "Offline verification under $X"
mkdir -p "$V/checks" "$X/vm"
python3 -m lab.interactive.pack
for f in boot.img vendor_boot.img ram-overlays.img initramfs init Image.lz4 bootconfig kernel.config; do
    cmp "$V/$f" "$original/$f"
done
diff -qr "$original/runtime" "$V/runtime"
python3 lab/interactive/release_check.py "$V"
python3 -c "from lab.display.audit import kernel,images,V;kernel();images(V,b'NI-02')"
python3 lab/first/audit.py > "$V/checks/modules.txt"
python3 lab/interactive/kernel/power_test.py "$base/linux" "$K"
python3 lab/display/handoff_replay.py
python3 lab/interactive/verify.py
sha256sum -c "$original/checks/client.sha256"
bash lab/first/client_check.sh "$V"
NI_GL_TEST=1 python3 lab/interactive/simulate.py "$V/screenshots"
python3 lab/interactive/sample.py "$V"
python3 lab/interactive/host_test.py
python3 lab/interactive/transition_test.py
python3 lab/interactive/usb_pty.py "$V/monitor.py"
clang -Wall -Wextra -Werror -fsanitize=undefined -fno-sanitize-recover=all -O2 lab/interactive/thermal_test.c -o "$X/thermal"
"$X/thermal"
bash lab/interactive/mesa/check.sh
bash lab/interactive/mesa/noop.sh
bash lab/interactive/mesa/helper.sh
bash lab/interactive/mesa/exec.sh "$V"
cp "$H/vm/cmd" "$X/vm/"
cp "$K/arch/arm64/boot/Image" "$X/vm/"
bash lab/display/vm.sh init
bash lab/display/vm.sh combine "$V" "$V" "$X/vm/ni"
bash lab/interactive/vm_memory.sh
bash lab/interactive/fault.sh
bash lab/interactive/loop.sh
ORIOLE_TEST_LUKS=1 ORIOLE_FACTORY="$P/recovery/oriole-cp3a.261005.002.a2-factory-3213dfd8.zip" python3 -m unittest discover -v
if [[ ${NI_SOAK:-0} == 1 ]]; then
    python3 lab/interactive/qemu.py Image ni "$V/checks/soak"
    python3 lab/interactive/soak_report.py "$V/checks/soak"
fi
echo "PASS $X"
