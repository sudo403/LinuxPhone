#!/bin/sh
# pmic-schlaf-diff.sh [schlaf-s]: Welche PMIC-Register ändert der erste Systemschlaf? Liest die Registerbänke beider
# PMICs (regmap-debugfs pmic-1/pmic-2, nur der lesbare Bereich – die IRQ-Register 0x00–0x05 mit Löschen-beim-Lesen
# liegen außerhalb) vor und nach einem deep-Schlaf und misst dazu Leistung und Strom der AoC-Schienen (U = P/I).
# Anlass: L2S_VDD_AOC_RET 0,64 V vor, 0,75 V nach dem ersten deep; S9S_VDD_AOC 4,6 → 24 mA (2026-11-30).
# Wach, Display aus, USB bleibt. Direkt nach einem Neustart als root per systemd-run. Protokoll /var/tmp/pmic-diff/.
V=/var/tmp/pmic-diff; O=/home/user/kt/odpm.py; SCHLAF=${1:-60}; R=/sys/kernel/debug/regmap
D=$(ls /sys/class/drm/card*-DSI-1/dpms | head -1); mkdir -p $V; L=$V/log
lesen() { for p in 1 2; do cat $R/firmware:power-management:pmic-$p-pmic/registers > $V/pmic$p-$1.txt; done
	python3 $O start >/dev/null 2>&1; sleep 15
	echo "##### $1 ($(date +%T), seit Start $(cut -d' ' -f1 /proc/uptime) s, Display $(cat $D))" >> $L
	python3 $O lies 2>&1 | grep -E "mW|mA" | sed 's/(Summe 0x[0-9a-f]*)//; s/^/    /' >> $L; }
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1) Schlaf $SCHLAF s" > $L
grep -q On $D && { echo "Display an – Abbruch" >> $L; exit 1; }
python3 $O setze m:L1,L1~I s:B9,B9~I,L2,L2~I,L1,L1~I >> $L 2>&1
for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
lesen vorher
rtcwake -m no -s $SCHLAF >/dev/null 2>&1; systemctl suspend; sleep 15
echo "Schlaf: $(journalctl -k -n 400 --no-pager 2>/dev/null | grep -o 'PM: suspend entry ([a-z0-9]*)' | tail -1)" >> $L
lesen nachher
for p in 1 2; do echo "--- pmic-$p: geänderte Register (vorher → nachher)" >> $L
	diff $V/pmic$p-vorher.txt $V/pmic$p-nachher.txt | awk '/^</{a[$2]=$3} /^>/{b[$2]=$3} END{for(k in b) print "    " k, a[k], "->", b[k]}' | sort >> $L; done
echo "=== fertig $(date +%T)" >> $L; sync
