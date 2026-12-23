#!/bin/bash
# Run from the checkout after Kbuild with a new W/dt directory.
set -euo pipefail
mkdir -m 700 "$W/dt"
cd "$W/dt"
d=arch/arm64/boot/dts/exynos/google
src=$P/linux-gs101
mkdir -p "$d"
cp "$src/$d"/*.dts* "$d/"
for patch in "$F"/components/pmaports-oriole/device/linux-postmarketos-gs101/*.patch; do
    git apply --include="$d/*" "$patch"
done
inc=$src/scripts/dtc/include-prefixes
gcc -E -nostdinc -I "$inc" -I "$src/$d" -undef -D__DTS__ -x assembler-with-cpp -o board.tmp "$d/gs101-oriole.dts"
"$K/scripts/dtc/dtc" -qqq -o plain.dtb -b 0 -i "$d" -i "$inc" board.tmp
cmp plain.dtb "$K/$d/gs101-oriole.dtb"
"$K/scripts/dtc/dtc" -qqq -@ -o symbols.dtb -b 0 -i "$d" -i "$inc" board.tmp
cd "$F"
PYTHONPATH=. python3 lab/first/device_tree.py
