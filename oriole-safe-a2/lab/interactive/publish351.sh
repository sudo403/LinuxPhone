#!/bin/bash
# Local packaging only, no phone client or hardware enumeration.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
source env.sh
cd lab/interactive
A=$(realpath "$1")
test -f "$A/checks/audit03.txt"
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
cp -a --reflink=auto "$A" "$V"
cp ni0351/*.md "$V/"
cp nura-run report.py gpu_report.py monitor.py diagnosis35.py stability351.py "$V/"
cp "$X/checks/"{immutable-runtime.json,serializer-benchmark.json,arm64-final.log,child-final.log,power-final.log,fault-final.log,interaction-final.log} "$V/checks/"
# Keep physical material local and explicitly separate from source publication.
mkdir -p "$V/analysis"
replay=$(cat "$X/checks/replay-path")
first=$(python3 -B -c 'import os;print(os.environ["NI351_SESSIONS"].split(",")[0])')
cp -a "$replay/$first" "$V/analysis/problem-session"
mkdir "$V/src"
git -C "$F/.." archive HEAD oriole-safe-a2 | tar -x -C "$V/src"
git rev-parse HEAD > "$V/REVISION"
cd "$V"
find . -type f ! -path ./SHA256SUMS -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > SHA256SUMS
sha256sum SHA256SUMS
./nura-run check
