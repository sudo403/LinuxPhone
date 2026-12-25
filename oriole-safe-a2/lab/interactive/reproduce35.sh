#!/bin/bash
# Offline only. Requires the existing, local NI-03.4.2 working tree and cross tools.
set -euo pipefail
umask 022
cd "$(dirname "$0")"
source env.sh
cd lab/interactive
export NI35_TREE=$(mktemp -d "$X/rebuild.XXXXXXXX")
test -n "$NI35_TREE"
echo "$NI35_TREE"
cp -a --reflink=auto "$P/work/ni0342"/{root,inventory} "$NI35_TREE/"
bash mobile/install35.sh
Q="$P/work/ni02/mesa/host/usr"
cache="$NI35_TREE/hwdb-check"
mkdir -p "$cache/etc/udev" "$cache/usr/lib/udev"
cp -a "$NI35_TREE/root/usr/lib/udev/hwdb.d" "$cache/usr/lib/udev/"
LD_LIBRARY_PATH="$Q/lib" "$Q/bin/qemu-aarch64" -U LD_LIBRARY_PATH -L "$NI35_TREE/root" "$NI35_TREE/root/usr/bin/systemd-hwdb" --root="$cache" update
cmp "$cache/etc/udev/hwdb.bin" "$NI35_TREE/root/etc/udev/hwdb.bin"
bash desktop/pack.sh "$NI35_TREE/nura.sqfs"
read -r size digest <root03.digest
test "$size" = "$(stat -c %s "$NI35_TREE/nura.sqfs")"
echo "$digest  $NI35_TREE/nura.sqfs" | sha256sum -c -
cmp "$X/nura.sqfs" "$NI35_TREE/nura.sqfs"
unset NI35_TREE
bash release31.sh --candidate
