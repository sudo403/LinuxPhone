#!/bin/bash
set -euo pipefail
n=$(dirname "$(realpath "$0")")
p=$(realpath "$n/../../../..")
i=$n/../oriole-safe-a2/lab/interactive
w=$p/work/ni050
old=$p/outputs/oriole-interactive-04.4.1
export NI35_TREE=$(realpath "$1") PYTHONDONTWRITEBYTECODE=1
source "$i/desktop/env.sh"
if [[ ! -e $R ]]; then
 (cd "$old" && sha256sum --strict --quiet -c SHA256SUMS)
 sq unsquashfs -lln "$old/nura.sqfs" > "$W/inventory"
 (umask 000; sq unsquashfs -no-progress -processors 3 -d "$R" "$old/nura.sqfs")
fi
test -f "$W/inventory"
file="$w/nura.sqfs"
if [[ ${2:-} == --network-only ]];then file=$w/nura-net.sqfs;fi
test ! -e "$file"
test "$(stat -c%a "$R/usr/bin/busybox")" = 755
umask 022
echo "efc3fe3d4a3068892b10882cd5f17319f89b5766a46ad24399d4cb8c8436d16e  $w/mesa/gles1/overlay.sha256" | sha256sum --strict -c -
if [[ ${2:-} != --network-only ]]; then
  python3 -IB "$n/mesa/install.py" "$R" "$w/mesa/gles1"
fi
(cd "$R/opt/ni05-mesa";sha256sum --strict --quiet -c "$w/mesa/gles1/overlay.sha256")
client="$i/host03/overlay/usr/local/sbin/nura-usb"
test ! -L "$R/usr/local/sbin/nura-usb"
install -m755 "$client" "$R/usr/local/sbin/nura-usb"
# Ensure applications launched by UID 10000 can traverse the staged directory.
chmod 755 "$R/opt/ni05-mesa" "$R/opt/ni05-mesa"/{lib,lib/gbm,probe,run}
find "$R/opt/ni05-mesa" -type f -exec chmod a+r {} +
bash "$i/desktop/pack.sh" "$file"
sq unsquashfs -cat "$file" usr/local/sbin/nura-usb |cmp - "$client"
for f in usr/local/bin/nura-session usr/local/bin/nura-thermal opt/ni03-gbm/nura-probe;do
 cmp <(sq unsquashfs -cat "$old/nura.sqfs" "$f") <(sq unsquashfs -cat "$file" "$f")
done
(cd "$R";find opt/ni05-mesa -type f |sort) |while read -r f;do
 sq unsquashfs -cat "$file" "$f" |cmp - "$R/$f"
done
awk '/^P:/{p=substr($0,3)} /^V:/{print p"="substr($0,3)}' "$R/usr/lib/apk/db/installed" |LC_ALL=C sort > "$w/packages.txt"
printf '%s %s\n' "$(stat -c%s "$file")" "$(sha256sum "$file" |cut -d' ' -f1)" > "$i/root03.digest"
cat "$i/root03.digest"
