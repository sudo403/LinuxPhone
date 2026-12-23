#!/bin/sh
# deep-kabel-ab.sh: wartet, bis das USB-Kabel abgezogen ist (UDC nicht mehr "configured", 5 s stabil, höchstens 15 min),
# und startet 45 s später deep-ohne-aoc.sh (ein deep-Schlaf, RTC 25 s). So schläft das Handy wie unter Android ohne
# USB-Verbindung, ohne dass der Controller abgehängt wird (das Abhängen lässt den Schlaf hängen, Logbuch 2026-11-14).
#   sudo systemd-run --on-active=3 /home/user/kt/deep-kabel-ab.sh      (ohne AoC: vorher oriole-audio maskieren + Neustart)
# Protokoll: /var/tmp/deep-ohne-aoc.log
L=/var/tmp/deep-ohne-aoc.log
zustand() { cat /sys/class/udc/*/state 2>/dev/null | head -1; }
echo "== $(date '+%F %T') warte auf Kabel ab (udc: $(zustand))" >> $L; sync
ab=0; n=0
while [ $n -lt 900 ]; do
  n=$((n+1)); [ "$(zustand)" = configured ] && ab=0 || ab=$((ab+1))
  [ $ab -ge 5 ] && break; sleep 1
done
[ $ab -ge 5 ] || { echo "Kabel blieb dran, Abbruch $(date +%T)" >> $L; sync; exit 1; }
echo "Kabel ab $(date +%T) (udc: $(zustand))" >> $L; sync
# Lehnt ein Treiber den Schlaf ab (z. B. bcmdhd wegen eben empfangener Pakete: "failed to suspend"), weicht systemd
# auf s2idle aus und der Versuch zählt nicht – dann bis zu viermal wiederholen.
sleep 45
for v in 1 2 3 4; do
  vor=$(dmesg | grep -c "failed to suspend")
  /home/user/kt/deep-ohne-aoc.sh
  [ "$(dmesg | grep -c "failed to suspend")" = "$vor" ] && { echo "Versuch $v: deep ohne Ablehnung" >> $L; sync; exit 0; }
  echo "Versuch $v: Schlaf abgelehnt, wiederhole" >> $L; sync; sleep 20
done
