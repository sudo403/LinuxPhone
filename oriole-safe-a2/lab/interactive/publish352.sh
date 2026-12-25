#!/bin/bash
# Local output packaging. No ADB/Fastboot or physical device access.
set -euo pipefail
source "$(dirname "$0")/env.sh"
cd lab/interactive
A=$(realpath "$1")
test -f "$A/checks/audit03.txt"
test ! -e "$V"
test -z "$(git status --porcelain)"
cmp images.json "$A/images.json"
cmp root03.digest "$A/root03.digest"
base="$P/outputs/oriole-interactive-03.5.1"
for f in Image Image.lz4 vendor_boot.img bootconfig vendor.cpio.lz4 gs101-oriole.dtb ram-overlays.img kernel.config mesa-runtime.sha256 nura.sqfs;do cmp "$base/$f" "$A/$f";done
cp -a --reflink=auto "$A" "$V"
cp ni0352/*.md "$V/"
cp nura-run report.py gpu_report.py monitor.py diagnosis35.py stability351.py power352.py "$V/"
cp "$X/checks/"{baseline-reproduction.log,transitions.log,arm64.log,reports.log,power-shell.log,child.log,qemu-system-summary.json,immutable.json} "$V/checks/"
mkdir -p "$V/analysis"
cp -a "$(cat "$X/checks/replay-path")" "$V/analysis/previous-power-probe"
printf '%s\n' 'Локальный пользовательский анализ; не публиковать каталог analysis.' > "$V/analysis/LOCAL-ONLY.md"
mkdir "$V/src"
git -C "$F/.." archive HEAD oriole-safe-a2 | tar -x -C "$V/src"
git rev-parse HEAD > "$V/REVISION"
cd "$V"
find . -type f ! -path ./SHA256SUMS -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > SHA256SUMS
sha256sum SHA256SUMS
./nura-run check
