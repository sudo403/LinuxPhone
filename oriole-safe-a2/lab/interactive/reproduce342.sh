#!/bin/bash
# Offline only. Requires the existing, local NI-03.4.1 working tree and cross tools.
set -euo pipefail
umask 022
cd "$(dirname "$0")"
source env.sh
cd lab/interactive
export NI342_TREE=$(mktemp -d "$X/rebuild.XXXXXXXX")
test -n "$NI342_TREE"
echo "$NI342_TREE"
cp -a --reflink=auto "$P/work/ni0341"/{root,inventory} "$NI342_TREE/"
bash mobile/install342.sh
Q="$P/work/ni02/mesa/host/usr"
cache="$NI342_TREE/hwdb-check"
mkdir -p "$cache/etc/udev" "$cache/usr/lib/udev"
cp -a "$NI342_TREE/root/usr/lib/udev/hwdb.d" "$cache/usr/lib/udev/"
LD_LIBRARY_PATH="$Q/lib" "$Q/bin/qemu-aarch64" -U LD_LIBRARY_PATH -L "$NI342_TREE/root" "$NI342_TREE/root/usr/bin/systemd-hwdb" --root="$cache" update
cmp "$cache/etc/udev/hwdb.bin" "$NI342_TREE/root/etc/udev/hwdb.bin"
bash desktop/pack.sh "$NI342_TREE/nura.sqfs"
read -r size digest <root03.digest
test "$size" = "$(stat -c %s "$NI342_TREE/nura.sqfs")"
echo "$digest  $NI342_TREE/nura.sqfs" | sha256sum -c -
cmp "$X/nura.sqfs" "$NI342_TREE/nura.sqfs"
unset NI342_TREE
bash release31.sh
