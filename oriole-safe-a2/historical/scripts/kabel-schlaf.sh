#!/bin/sh
# Kabeltest Teil 3 (HSI0 Schritt 4): Schlaf mit Kabelwechsel, Taschenlampe als Zeichen.
# Runde A: Dauerlicht = Kabel ziehen; Schlaf 30 s; Dauerlicht nach dem Aufwachen = Kabel stecken.
# Runde B: 3x Blinken, dann Schlaf 45 s mit Kabel; im Schlaf ziehen; Dauerlicht nach dem Aufwachen = stecken.
T="/sys/class/leds/white:torch/brightness"; L=/var/tmp/kabel-log.txt
an() { echo 3 > "$T"; }; aus() { echo 0 > "$T"; }
sag() { echo "$(date +%T) SKRIPT $1" >> $L; }
schlaf() { for w in $(seq 1 20); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
  rtcwake -m no -s $1 >/dev/null 2>&1; s0=$(cat /sys/power/suspend_stats/success); systemctl suspend; sleep 8
  sag "Schlaf vorbei, ok=+$(( $(cat /sys/power/suspend_stats/success) - s0 ))"; }
warte_udc() { for w in $(seq 1 $2); do [ "$(cat /sys/class/udc/*/state)" = "$1" ] && return 0; sleep 1; done; return 1; }
sleep 45
sag "Runde A: Licht an = Kabel ziehen"; an
warte_udc "not attached" 60 || { sag "A: Kabel wurde nicht gezogen"; aus; exit 1; }
aus; sleep 3; schlaf 30
sag "A: Licht an = Kabel stecken"; an
warte_udc configured 90 && sag "A: USB eingerichtet" || sag "A: USB NICHT eingerichtet"
aus; sleep 15
sag "Runde B: 3x Blinken, dann Schlaf mit Kabel – im Schlaf ziehen"
for i in 1 2 3; do an; sleep 1; aus; sleep 1; done
schlaf 45
sag "B: wach, udc=$(cat /sys/class/udc/*/state) – Licht an = Kabel stecken (falls gezogen)"; an
sleep 5; warte_udc configured 90 && sag "B: USB eingerichtet" || sag "B: USB NICHT eingerichtet"
aus; sag "fertig"
