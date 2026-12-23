#!/bin/sh
# Kamera K.4 (auf dem Handy als user): Snapshot mit Umgebung "$@" starten, 6 Fotos per
# Taste „t“ auslösen, prüfen, ob Snapshot noch läuft. Aufruf: snap-test.sh [VAR=wert ...]
#
# Die Taste kommt von taste.py über /dev/uinput (root). Das Hilfsprogramm muss root gehören
# und darf für andere nicht beschreibbar sein (nicht aus /tmp), z. B.:
#   sudo install -o root -g root -m 0755 taste.py /usr/local/bin/taste.py
# sudo-Passwort nie ins Skript: entweder vorher `sudo -v` in derselben Sitzung (dann sudo -n)
# oder SUDO_PW in der Umgebung setzen.
export XDG_RUNTIME_DIR=/run/user/$(id -u) DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus WAYLAND_DISPLAY=wayland-0
TASTE=${TASTE:-/usr/local/bin/taste.py}

# root-eigen und ohne Schreibrecht für Gruppe/andere?
m=$(stat -c '%u %a' "$TASTE" 2>/dev/null) || { echo "$TASTE fehlt"; exit 1; }
modus=${m#* }
go=${modus#"${modus%??}"}
case "${m%% *}:$go" in
0:[014][014]|0:[014]5|0:5[014]|0:55) ;;
*) echo "$TASTE muss root gehören und darf für Gruppe/andere nicht beschreibbar sein ($m)"; exit 1 ;;
esac

vorher=$(ls ~/Pictures/Camera | wc -l)
pkill -x snapshot; sleep 2
env "$@" snapshot > /tmp/snap-test.log 2>&1 &
P=$!
sleep 10
if [ -n "$SUDO_PW" ]; then
	printf '%s\n' "$SUDO_PW" | sudo -S -p '' python3 "$TASTE" 20 6 4 2>&1 | tail -1
else
	sudo -n python3 "$TASTE" 20 6 4 2>&1 | tail -1
fi
sleep 3
if kill -0 $P 2>/dev/null; then z=läuft; else z=ABGESTÜRZT; fi
echo "Variante [$*]: Snapshot $z, Fotos +$(( $(ls ~/Pictures/Camera | wc -l) - vorher ))"
grep -iE "make_current|assert|crit" /tmp/snap-test.log | sort | uniq -c | head -5
