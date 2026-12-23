#!/bin/sh
# mif-l3m.sh [Sekunden] [Runden]: Hängt der Verbrauch von L3M/L4M und den Speicherschienen am Speichertakt?
# Wach, Display aus, USB nachgestellt ab. Je Runde erst CPU-Kopplung des MIF-Reglers an (gs101_mif.cpu=1,
# Alltag), dann aus (cpu=0: MIF bleibt auf 421 MHz, solange die GPU nichts verlangt), je [Sekunden]
# (Vorgabe 60). Daneben jede Sekunde der MIF-Stand, am Ende die Verteilung der Ist-Takte.
# Kanäle: m: MIF, INT, LLDO3, L3M, L4M, PLL, SLC, LLDO2; s: VDD2H, VDDQ, VDD2L, SA (IO), MLDO, LLDO1, LLDO4, SD (UFS).
# Als root per systemd-run. Protokoll /var/tmp/mif-l3m.log. Am Ende cpu=1 und USB wieder an.
L=/var/tmp/mif-l3m.log; O=/home/user/kt/odpm.py; S=${1:-60}; RUNDEN=${2:-2}
P=/sys/module/gs101_mif/parameters
U=/sys/kernel/config/usb_gadget/g1/UDC; R=$(ls -d /sys/class/usb_role/*/ | head -1)role; N=$(cat $U)
usb_an() { [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; echo device > $R; sleep 1; echo "$N" > $U
	for w in $(seq 1 30); do [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; sleep 1; done
	echo "kein USB -> Neustart" >> $L; sync; echo b > /proc/sysrq-trigger; }
ende() { echo 1 > $P/cpu; usb_an; echo "=== fertig $(date +%T)" >> $L; sync; }
trap ende EXIT
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1) je $S s, $RUNDEN Runden, Display $(cat /sys/class/drm/card*-DSI-1/dpms)" >> $L
python3 $O setze m:B1,B5,B9,L3,L4,L6,L15,B8 s:B4,B5,B10,BA,B7,B3,B6,BD >> $L 2>&1
echo "" > $U; echo none > $R; sleep 10
for r in $(seq 1 $RUNDEN); do
	for m in 1 0; do
		echo $m > $P/cpu; sleep 5
		python3 $O start > /dev/null 2>&1
		: > /run/mif-stand
		for i in $(seq 1 $S); do cut -d' ' -f2 $P/stand >> /run/mif-stand; sleep 1; done
		echo "--- Runde $r, cpu=$m ($(date +%T))" >> $L
		python3 $O lies >> $L 2>&1
		echo "MIF-Ist (kHz: Sekunden): $(sort /run/mif-stand | uniq -c | awk '{printf "%s: %s  ", $2, $1}')" >> $L
		echo "$P: hoch $(cat $P/zahl_hoch) mittel $(cat $P/zahl_mittel) niedrig $(cat $P/zahl_niedrig) setzen $(cat $P/zahl_setzen)" >> $L
	done
done
rm -f /run/mif-stand
