#!/bin/bash
set -eo pipefail
source "$(dirname "$0")/env.sh"
exec 9<"$p";flock -sn 9 || exit 1
"$p/nura-clean" --check --need-gib 2 --destination "$o"
for script in session nura-shell firstboot nura-usb-access; do bash -n "$n/$script"; done
python3 -IB "$n/integrate.py"
sh -n "$R/usr/lib/oriole-audio/oriole-audio"
bash "$desktop/pack.sh" "$b/rootfs.next"
mv "$b/rootfs.next" "$o/rootfs.sqfs"
for path in usr/local/bin/nura-greeter etc/group etc/phrog/greetd-config.toml usr/local/bin/nura-session usr/local/bin/nura-shell etc/nura39.nft usr/lib/firmware/aoc.bin etc/shadow usr/lib/oriole-system/oriole-wifi-recovery;do
    sq unsquashfs -cat "$o/rootfs.sqfs" "$path" | cmp - "$R/$path"
done
awk '/^P:/{p=substr($0,3)} /^V:/{print p"="substr($0,3)}' "$R/usr/lib/apk/db/installed" | LC_ALL=C sort >"$o/packages.txt"
(cd "$o";sha256sum rootfs.sqfs)
