#!/bin/sh
# K.4: CPU-Last von Snapshot (Vorschau, ohne Fotos) mit Umgebung "$@", 10 s gemessen.
export XDG_RUNTIME_DIR=/run/user/$(id -u) DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus WAYLAND_DISPLAY=wayland-0
pkill -x snapshot; sleep 2
env "$@" snapshot > /dev/null 2>&1 &
P=$!
sleep 10
WP=$(pgrep -u "$(id -u)" -x wireplumber | head -1)
t() { awk '{print $14 + $15}' /proc/$1/stat; }
a=$(t $P); w=$(t $WP); sleep 10; b=$(t $P); x=$(t $WP)
echo "Variante [$*]: snapshot $(( (b - a) * 10 / 100 )) %, wireplumber/ISP $(( (x - w) * 10 / 100 )) % eines Kerns"
kill $P
