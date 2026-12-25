#!/bin/bash
# Finish a previously verified candidate after commit. Never modify an existing kit.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
source env.sh
cd lab/interactive
A=$(realpath "$1")
test "$A" != "$V"; test -f "$A/checks/audit03.txt"
test ! -e "$V"
test -z "$(git status --porcelain)"
cmp images.json "$A/images.json"
cmp root03.digest "$A/root03.digest"
base="$P/outputs/oriole-interactive-03.4.2"
(cd "$base"; sha256sum --strict --quiet -c SHA256SUMS)
for f in Image Image.lz4 vendor_boot.img bootconfig vendor.cpio.lz4 gs101-oriole.dtb ram-overlays.img kernel.config mesa-runtime.sha256;do cmp "$base/$f" "$A/$f";done
(
 source desktop/env.sh
 for path in "$R"/opt/ni03-gbm/{nura-probe,lib*.so.*,libgallium*.so,gbm/dri_gbm.so} "$R"/usr/bin/phoc "$R"/usr/libexec/phosh "$R"/usr/lib/nura-trace.so;do
   name=${path#"$R"/}
   test -f "$path"
   sq unsquashfs -cat "$base/nura.sqfs" "$name" | cmp - "$path"
   sq unsquashfs -cat "$A/nura.sqfs" "$name" | cmp - "$path"
 done
)
cp -a "$A" "$V"
cp -a "$X/symbols" "$V/"
m="$P/work/ni02/mesa/arm/src"
cp -L "$m/gbm/libgbm.so.1" "$m/egl/libEGL.so.1" "$m/mesa/glapi/es2api/libGLESv2.so.2" "$V/symbols/"
id34(){ readelf -n "$1" |awk '/Build ID:/{print $3}'; }
for f in "$V/symbols/"*;do
 [[ "$f" != "$V/symbols/BUILD-ID" ]] || continue
 name=$(basename "$f")
 [[ "$name" != dri_gbm.so ]] || name=gbm/dri_gbm.so
 id=$(id34 "$f")
 test -n "$id" && test "$id" = "$(id34 "$X/root/opt/ni03-gbm/$name")" || exit 1
 echo "$name $id"
done > "$V/symbols/BUILD-ID"
cp -a "$X/screens" "$V/"
PYTHONPATH="$F" python3 -B overview35.py "$P/logs/ni.pati_ndl" "$V/performance.html"
cp REPORT-035.md THERMAL_ANALYSIS.md CPU_POWER_MANAGEMENT.md GPU_PERFORMANCE.md FRAME_PACING.md PHOSH_STABILITY.md WALLPAPER_FIX.md TELEMETRY.md REPORT-0342.md DESKTOP_STARTUP_AUDIT.md STARTUP_OPTIMIZATION.md CPU_AFFINITY.md PLYMOUTH_REPORT.md ELIGIBILITY.md GPU_ROOT_CAUSE.md DMA_BUF_REPORT.md GPU_DISPLAY_COMPATIBILITY.md HARDWARE_COMPOSITION.md PERFORMANCE_REPORT.md THERMAL_REPORT.md CRASH_DIAGNOSTICS.md TEST_REPORT.md FIRST_TRIAL.md RECOVERY.md KNOWN_LIMITATIONS.md "$V/"
cp nura-run diagnosis35.py report.py gpu_report.py monitor.py "$V/"
mkdir "$V/src"
cd "$X/src"
git rev-parse HEAD >"$V/REVISION"
git bundle create "$V/ni035.bundle" "refs/heads/$(git branch --show-current)"
git bundle verify "$V/ni035.bundle"
git archive HEAD oriole-safe-a2|tar -x -C "$V/src"
cd "$V"
find . -type f ! -path ./SHA256SUMS -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > SHA256SUMS
sha256sum SHA256SUMS
./nura-run check
