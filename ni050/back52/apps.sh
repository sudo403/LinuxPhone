#!/bin/bash
set -eu
test "$HOME" = /tmp/home && test -f /fixture/lab.sh && test -S /tmp/.X11-unix/X99
export DBUS_SYSTEM_BUS_ADDRESS=$DBUS_SESSION_BUS_ADDRESS
export XDG_SESSION_TYPE=x11
gdbus call --session --dest org.a11y.Bus --object-path /org/a11y/bus --method org.a11y.Bus.GetAddress >/dev/null
nautilus --new-window /tmp/home >/tmp/files.log 2>&1 &
files=$!
kgx --working-directory=/tmp/home >/tmp/term.log 2>&1 &
term=$!
gnome-control-center >/tmp/settings.log 2>&1 &
settings=$!
firefox --no-remote --profile /tmp/firefox about:blank >/tmp/firefox.log 2>&1 &
firefox=$!
LD_LIBRARY_PATH=/host/lib /host/bin/qemu-aarch64 -L /guest \
 -E LD_LIBRARY_PATH=/usr/lib:/lib -E XDG_DATA_DIRS=/guest/usr/share:/usr/share \
 -E GSETTINGS_SCHEMA_DIR=/guest/usr/share/glib-2.0/schemas \
 /guest/usr/bin/phosh-mobile-settings >/tmp/mobile.log 2>&1 &
mobile=$!
sleep 42
python3 -IB /fixture/inventory.py "$files" "$term" "$settings" "$mobile" "$firefox"
