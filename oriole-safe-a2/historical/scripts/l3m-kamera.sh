#!/bin/sh
# l3m-kamera.sh [s] ["sensoren"]: Ändert ein Kamerastart den Ruhewert der IO-Schienen (L3M = Analogversorgung
# u. a. MIPI CSI, L4M)? Wach, Display aus, USB bleibt (L3M/L4M hängen nicht an USB). Ablauf: Ruhe s Sekunden
# (Vorgabe 30) messen, dann je Sensor über den I²C-Pfad (Vorgabe "10910000 sensor@3d" = Front IMX355, Haupt GN1) 3 Bilder per cam, 10 s warten, Ruhe erneut messen.
# Als root per systemd-run. Protokoll /var/tmp/l3m-kamera.log.
L=/var/tmp/l3m-kamera.log; O=/home/user/kt/odpm.py; S=${1:-30}; SENS=${2:-"10910000 sensor@3d"}
D=$(ls /sys/class/drm/card*-DSI-1/dpms | head -1)
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1) je $S s, Sensoren $SENS, Display $(cat $D)" > $L
grep -q On $D && { echo "Display an – Abbruch" >> $L; exit 1; }
python3 $O setze m:L3,L4,B9,L6,B8,L2,B5,B1 s:B7,B6,B3,B1,B9,L2,L8,BA >> $L 2>&1
ruhe() {
	python3 $O start > /dev/null 2>&1; sleep $S
	echo "--- Ruhe $1 ($(date +%T)), csis $(grep -E '^csis ' /sys/kernel/debug/pm_genpd/pm_genpd_summary | tr -s ' ' | cut -d' ' -f2)" >> $L
	python3 $O lies 2>&1 | grep mW | sed 's/(Summe 0x[0-9a-f]*)//; s/^/    /' >> $L
}
for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
su user -c "cam -l 2>/dev/null" | grep -E "^[0-9]+:" > /run/l3m-camliste.txt
cat /run/l3m-camliste.txt >> $L
ruhe vorher
for s in $SENS; do
	c=$(grep -i "$s" /run/l3m-camliste.txt | head -1 | cut -d: -f1)
	[ -z "$c" ] && { echo "$s nicht gefunden" >> $L; continue; }
	python3 $O start > /dev/null 2>&1
	echo "--- $s = cam $c ($(date +%T)): $(su user -c "timeout 40 cam -c $c --capture=3 2>&1 | grep -E 'fps|rror|fail' | tail -1")" >> $L
	python3 $O lies 2>&1 | grep -E "L3M|L4M|S9M" | sed 's/(Summe 0x[0-9a-f]*)//; s/^/    (mit Kamera) /' >> $L
	dmesg | grep -q "Internal error" && { echo OOPS >> $L; exit 1; }
	sleep 10
	ruhe "nach $s"
done
rm -f /run/l3m-camliste.txt
echo "=== fertig $(date +%T)" >> $L; sync
