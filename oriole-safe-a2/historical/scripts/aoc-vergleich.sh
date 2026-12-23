#!/bin/sh
# aoc-vergleich.sh [schlaf-s]: AoC vor und nach einem Systemschlaf vergleichen – Leistung und Strom der AoC-Schienen
# (U = P/I, odpm.py Strommodus) und die Firmware-Statistik der AoC-Debug-Shell (dbg power, sys stats, mif votes,
# force_nominal_voltage, monitor_mode). Anlass: S9S_VDD_AOC ~4 mW nach frischem Start, ~18 mW nach dem ersten deep
# (2026-11-30). Wach, Display aus, USB bleibt (der Schlaf läuft am Kabel deep). Als root per systemd-run, am besten
# direkt nach einem Neustart. Protokoll /var/tmp/aoc-vergleich.log.
L=/var/tmp/aoc-vergleich.log; O=/home/user/kt/odpm.py; A=/home/user/kt/aoc-debug.py; SCHLAF=${1:-60}
D=$(ls /sys/class/drm/card*-DSI-1/dpms | head -1)
stand() {
	python3 $O start >/dev/null 2>&1; sleep 20
	echo "##### $1 ($(date +%T), seit Start $(cut -d' ' -f1 /proc/uptime) s, Display $(cat $D))" >> $L
	python3 $O lies 2>&1 | grep -E "mW|mA" | sed 's/(Summe 0x[0-9a-f]*)//; s/^/    /' >> $L
	for c in "dbg power" "sys stats" "mif votes" "force_nominal_voltage status" "monitor_mode debug_domain_status"; do
		echo "--- aoc: $c" >> $L
		python3 $A -t 3 "$c" 2>&1 | grep -v "^ *$" >> $L
	done
}
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1) Schlaf $SCHLAF s" > $L
grep -q On $D && { echo "Display an – Abbruch" >> $L; exit 1; }
python3 $O setze m:L1,L1~I,L20 s:B9,B9~I,L2,L2~I,L7 >> $L 2>&1
for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
stand "vorher"
rtcwake -m no -s $SCHLAF >/dev/null 2>&1; systemctl suspend; sleep 15
echo "Schlaf: $(journalctl -k -n 400 --no-pager 2>/dev/null | grep -o 'PM: suspend entry ([a-z0-9]*)' | tail -1)" >> $L
stand "nach dem Schlaf"
echo "=== fertig $(date +%T)" >> $L; sync
