#!/bin/bash
set -eu
K=$1
exec bwrap --unshare-all --die-with-parent --new-session --clearenv --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib /lib64 --ro-bind "$K/scripts/dtc" /tools --ro-bind "$PWD/stock" /stock --bind "$PWD/dtcheck" /lab --tmpfs /tmp --dev /dev --setenv PATH /usr/bin:/tools --chdir /lab bash -ec '
dtc -q -q -q -I dtb -O dts oriole.dtb > oriole.dts
for dtb in /stock/stock-*.dtb; do dtc -q -q -q -I dtb -O dts "$dtb" > /dev/null; done
for dtbo in /stock/overlay-*.dtbo; do
    dtc -q -q -q -I dtb -O dts "$dtbo" > /dev/null
    echo "overlay ${dtbo##*/}"
    for base in oriole.dtb /stock/stock-0.dtb /stock/stock-1.dtb; do
        if fdtoverlay -i "$base" -o /tmp/test.dtb "$dtbo" 2>/tmp/err; then echo "$base applied"; else echo "$base $(tail -1 /tmp/err)"; fi
    done
done'
