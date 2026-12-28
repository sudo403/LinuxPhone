#!/bin/bash
# Reuse the qualified 05.1 userland and Mesa with an isolated working tree.
set -euo pipefail
umask 077
n=$(dirname "$(realpath "$0")")
w=$(realpath "$n/../..")
p=$(realpath "$w/../..")
i=$n/../oriole-safe-a2/lab/interactive
old=$p/outputs/oriole-interactive-05.1/desktop
export NI35_TREE=$(realpath "${1:?private scratch}") PYTHONDONTWRITEBYTECODE=1
source "$i/desktop/env.sh"
(cd "$old"; sha256sum --strict --quiet -c SHA256SUMS)
if [[ ! -e $R ]]; then
 sq unsquashfs -lln "$old/nura.sqfs" > "$W/inventory"
 (umask 000; sq unsquashfs -no-progress -processors 2 -d "$R" "$old/nura.sqfs")
fi
test -f "$W/inventory"
test "$(stat -c%a "$R/usr/bin/busybox")" = 755
case "${2:?profile}" in
stable) file="$w/nura.sqfs"; pin=$i;;
connectivity) file="$w/connectivity.sqfs"; pin=$i/connectivity; test -f "$w/nura.sqfs";;
*) exit 2;;
esac
test ! -e "$file"
(cd "$R/opt/ni05-mesa";sha256sum --strict --quiet -c "$p/work/ni050/mesa/gles1/overlay.sha256")
umask 022
bash "$n/audio/install.sh" "$R" "$2"
unit="$R/usr/lib/systemd/user/mobi.phosh.OSK.service"
sed -i -e 's/^After=gnome-session-initialized.target$/After=gnome-session-manager.target\nBefore=mobi.phosh.Shell.service/' -e 's/^Type=simple$/Type=dbus\nTimeoutStartSec=20/' "$unit"
grep -qx 'Before=mobi.phosh.Shell.service' "$unit"
if [[ $2 == connectivity ]]; then
 python3 -IB "$n/wifi/install52.py" "$R"
fi
bash "$i/desktop/pack.sh" "$file"
for f in usr/local/bin/nura-session usr/local/bin/nura-thermal opt/ni03-gbm/nura-probe usr/local/sbin/nura-usb;do
 cmp <(sq unsquashfs -cat "$old/nura.sqfs" "$f") <(sq unsquashfs -cat "$file" "$f")
done
for f in usr/local/bin/{nura-edge,nura-shell,nura-navigate} usr/lib/systemd/user/nura-edge.service; do
 sq unsquashfs -cat "$file" "$f" | cmp - "$R/$f"
done
awk '/^P:/{p=substr($0,3)} /^V:/{print p"="substr($0,3)}' "$R/usr/lib/apk/db/installed" |LC_ALL=C sort > "$w/$2-packages.txt"
printf '%s %s\n' "$(stat -c%s "$file")" "$(sha256sum "$file" |cut -d' ' -f1)" > "$pin/root03.digest"
cat "$pin/root03.digest"
