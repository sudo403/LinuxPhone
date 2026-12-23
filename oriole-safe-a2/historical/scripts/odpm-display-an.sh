#!/bin/sh
# odpm-display-an.sh ["sätze"] [s] [helligkeit]: vollständige Schienenbilanz bei eingeschaltetem, ruhendem Display
# (Sperrbildschirm, Hibernation wie eingestellt) – Gegenstück zu odpm-wach-alle.sh (Display aus). USB nachgestellt ab,
# Lader aus; vor jedem Satz Display aus und an (setzt die Leerlaufzeit des Sperrbildschirms zurück, ~85 s), dann
# s Sekunden (Vorgabe 40) messen: odpm-Satz (Vorgabe "0 1 2 3 4 5"), current_now 1×/s, MIF-Stand, CPU-Auslastung.
# Helligkeit Vorgabe 10 (von 2047). Als root per systemd-run. Am Ende Helligkeit, Lader, USB zurück, Display aus.
# Protokoll /var/tmp/odpm-display-an.log.
L=/var/tmp/odpm-display-an.log; O=/home/user/kt/odpm.py; SAETZE=${1:-"0 1 2 3 4 5"}; S=${2:-40}; H=${3:-10}
C=/sys/class/power_supply/max170xx_battery/current_now; D=$(ls /sys/class/drm/card*-DSI-1/dpms | head -1)
B=/sys/class/backlight/s6e3fc3/brightness; B0=$(cat $B); P=/sys/module/gs101_mif/parameters
U=/sys/kernel/config/usb_gadget/g1/UDC; R=$(ls -d /sys/class/usb_role/*/ | head -1)role; N=$(cat $U)
usb_an() { [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; echo device > $R; sleep 1; echo "$N" > $U
	for w in $(seq 1 30); do [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; sleep 1; done
	echo "kein USB -> Neustart" >> $L; sync; echo b > /proc/sysrq-trigger; }
taste() { python3 /home/user/kt/power-taste.py >/dev/null 2>&1; }
ende() { echo $B0 > $B; python3 /var/tmp/lader.py an >/dev/null 2>&1; grep -q On $D && taste; usb_an
	echo "=== fertig $(date +%T), Display $(cat $D)" >> $L; sync; }
trap ende EXIT
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1) Sätze $SAETZE, je $S s, Helligkeit $H, hibernation $(cat /sys/module/gs101_drm/parameters/hibernation)" > $L
python3 /var/tmp/lader.py aus >/dev/null 2>&1
for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
echo "" > $U; echo none > $R; sleep 10
for s in $SAETZE; do
	python3 $O satz $s 2>&1 | head -1 >> $L
	grep -q On $D && { taste; sleep 3; }; taste; sleep 3; echo $H > $B; sleep 2
	read -r _ u0 n0 s0 i0 rest < /proc/stat
	python3 $O start >/dev/null 2>&1
	: > /run/odpm-da-mif
	strom=$(python3 -c "
import time, statistics, subprocess
w = []
for i in range($S):
	w.append(-int(open('$C').read()) / 1000)
	open('/run/odpm-da-mif', 'a').write(open('$P/stand').read().split()[1] + '\n')
	time.sleep(1)
print(f'{statistics.mean(w):6.1f} mA (±{statistics.pstdev(w):4.1f})')")
	read -r _ u1 n1 s1 i1 rest < /proc/stat
	busy=$(( (u1 - u0) + (n1 - n0) + (s1 - s0) )); idle=$(( i1 - i0 ))
	echo "--- Satz $s ($(date +%T)), Akku $strom, Display $(cat $D), CPU belegt $(( 100 * busy / (busy + idle) )) %, MIF (kHz: s) $(sort /run/odpm-da-mif | uniq -c | awk '{printf "%s: %s  ", $2, $1}')" >> $L
	python3 $O lies 2>&1 | grep mW | sed 's/(Summe 0x[0-9a-f]*)//; s/^/    /' >> $L
done
rm -f /run/odpm-da-mif
