#!/bin/bash
set -euo pipefail
[[ "$0" == /run/nura-persistent-fixture.sh && -b /dev/vda && ! -b /dev/vdb &&
   "$(cat /run/nura/trial39)" == virtual && "$(cat /sys/class/block/vda/ro)" == 1 ]]
grep -qw nura_swipe52=1 /proc/cmdline
[[ "$(tr -d '\000' </sys/firmware/devicetree/base/compatible)" == linux,dummy-virt ]]
exec >/dev/ttyAMA0 2>&1
trap 'echo "SWP52_FAIL $LINENO"; systemctl --no-block poweroff' ERR
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
lab(){
 setpriv --reuid=10000 --regid=10000 --init-groups env HOME=/home/lab XDG_RUNTIME_DIR=/run/user/10000 \
   XDG_CURRENT_DESKTOP=Phosh:GNOME XDG_SESSION_TYPE=wayland WAYLAND_DISPLAY=wayland-0 GDK_BACKEND=wayland \
   DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/10000/bus "$@"
}
printf '%s\n' '@@SHELL@@  /usr/libexec/phosh' '@@LIBRARY@@  /usr/lib/libphosh-0.45.so.0' |sha256sum --quiet -c -
echo SWP52_ELF
[[ -e /run/nura/ready && -S /run/user/10000/bus ]]
[[ $(lab gsettings get mobi.phosh.shell.lockscreen require-unlock) == true ]]
echo SWP52_REQUIRED
[[ -S /run/user/10000/wayland-0 ]]
pgrep -x phoc >/dev/null
pgrep -x phosh >/dev/null
echo SWP52_PHOC
if grep -qi multitouch /proc/bus/input/devices; then echo SWP52_TOUCH; fi
sleep 5
echo SWP52_READY
for i in {1..17}; do
 if loginctl list-sessions --no-legend --no-pager |awk '$2==10000 {print $1}' |while read -r s;do loginctl show-session "$s" -p LockedHint --value; done |grep -q yes; then echo SWP52_LOCKED; fi
 sleep 2
done
echo SWP52_END
systemctl --no-block poweroff
