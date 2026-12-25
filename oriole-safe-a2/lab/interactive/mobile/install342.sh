#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
source ../desktop/env.sh
old=$P/work/ni0341/root
diff -qr --no-dereference "$old/opt/ni03-gbm" "$R/opt/ni03-gbm"
s=$R/etc/systemd/system
u=$R/etc/systemd/user
drop(){ mkdir -p "$s/$1.d";cat >"$s/$1.d/80-nura.conf"; }
mask(){ if [[ -L $1 && $(readlink "$1") == /dev/null ]];then return;fi;ln -s /dev/null "$1"; }
for f in "$R"/usr/lib/systemd/system/*plymouth*;do mask "$s/$(basename "$f")";done
for f in udiskie.service usb-moded-notify.service fbd-alert-slider.service clampazzo.path;do mask "$u/$f";done
for f in etc/udev/hwdb.bin var/lib/systemd/catalog/database usr/share/applications/mimeinfo.cache usr/share/glib-2.0/schemas/gschemas.compiled usr/share/mime/mime.cache;do
 test -s "$R/$f";cmp "$old/$f" "$R/$f"
done
mask "$s/systemd-hwdb-update.service"
mask "$s/systemd-journal-catalog-update.service"
# Keep the services available for explicit activation, outside sysinit.
for f in systemd-resolved.service systemd-timesyncd.service;do
 link="$s/sysinit.target.wants/$f"
 if [[ -L $link ]];then mv "$link" "$W/$f.deferred";fi
done
drop systemd-udevd.service <<'UNIT'
[Unit]
After=systemd-journald.service
[Service]
CPUAffinity=0-3
ExecStart=
ExecStart=/usr/lib/systemd/systemd-udevd --children-max=2
UNIT
drop systemd-udev-trigger.service <<'UNIT'
[Unit]
Requires=systemd-udevd.service
After=systemd-udevd.service
[Service]
ExecStart=
ExecStart=/usr/bin/udevadm trigger --action=add --subsystem-match=drm --subsystem-match=graphics --subsystem-match=input --subsystem-match=tty --subsystem-match=backlight --subsystem-match=power_supply --subsystem-match=sound --subsystem-match=net
UNIT
drop nura-desktop.service <<'UNIT'
[Unit]
Requires=nura-hardware.service
After=nura-hardware.service
[Service]
CPUAffinity=0-7
Restart=no
UNIT
drop user@.service <<'UNIT'
[Service]
CPUAffinity=0-7
UNIT
drop user.slice <<'UNIT'
[Slice]
AllowedCPUs=0-5
UNIT
install -m644 desktop342/nura-{desktop.target,hardware.service} "$s/"
install -m755 desktop342/nura-{watch,thermal,shell} bin/nura-session "$R/usr/local/bin/"
for f in nura-thermal nura-shell nura-session nura-watch;do bash -n "$R/usr/local/bin/$f";done
