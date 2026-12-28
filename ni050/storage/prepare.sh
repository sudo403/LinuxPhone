#!/usr/bin/env bash
# Construct only the six modified files. Never patch the baseline tree.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
src=$(realpath "$1")
config=$(realpath "$2")
overlay=$(realpath -m "$3")
test -f "$config"
test "$overlay" != "$src"
mkdir -p "$overlay"
test -z "$(ls -A "$overlay")"
for path in arch/arm64/boot/dts/exynos/google/gs101-oriole.dts \
 drivers/phy/samsung/{phy-gs101-ufs,phy-samsung-ufs}.c drivers/phy/samsung/phy-samsung-ufs.h \
 drivers/ufs/{core/ufshcd,host/ufs-exynos}.c; do
  install -Dm644 "$src/$path" "$overlay/$path"
done
patch --batch --fuzz=0 -p1 -d "$overlay" < "$here/storage.patch"
patch --batch --fuzz=0 -p1 -d "$overlay" < "$here/ni052.patch"
echo '&pcie_1 { status = "disabled"; };' >> "$overlay/arch/arm64/boot/dts/exynos/google/gs101-oriole.dts"
# Inline the two includes so a read-only mount of each changed file suffices.
sed -i -e "/^#include \"ni050-disk.h\"$/ { r $here/ni050-disk.h
d
}" -e "/^#include \"ni050-host.h\"$/ { r $here/ni050-host.h
d
}" "$overlay/drivers/ufs/core/ufshcd.c"
while read -r flag; do
  case "$flag" in
    CONFIG_*=y) "$src/scripts/config" --file "$config" -e "${flag%=y}";;
    '# CONFIG_'*' is not set') flag=${flag#\# }; "$src/scripts/config" --file "$config" -d "${flag%% *}";;
    *) exit 2;;
  esac
done < "$here/probe.fragment"
