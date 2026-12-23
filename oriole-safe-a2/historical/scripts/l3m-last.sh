#!/bin/sh
# l3m-last.sh [Sekunden] [Runden]: Woran hängt der Ruhewert der IO-Schiene L3M (0,85 V, ~140 mA wach,
# Android `subsys-name = "IO"`)? Trennt Speichertakt und CPU-Takt über den Weg des MIF-Reglers selbst
# (INT vor MIF wie Android, keine Fremdsetzung): je Runde
#   ruhe1  – kein Zusatzlast, CPU-Kopplung an (Alltag, MIF meist 421 MHz)
#   last0  – ein Kern Dauerlast (taskset Kern 0), CPU-Kopplung aus → CPU-Takt hoch, MIF bleibt 421 MHz
#   last1  – dieselbe Last, CPU-Kopplung an → MIF 3172 MHz
# je [Sekunden] (Vorgabe 30). Wach, Display aus, USB nachgestellt ab (SSH treibt sonst MIF hoch).
# Kanäle m: MIF, LLDO3, L3M, L4M, L6M (PLL), LLDO2, L2M, CPUCL0; s: VDD2H, VDDQ, VDD2L, MLDO, LLDO1, LLDO4, SA, SD.
# Als root per systemd-run. Protokoll /var/tmp/l3m-last.log. Am Ende Last weg, cpu=1, USB wieder an.
L=/var/tmp/l3m-last.log; O=/home/user/kt/odpm.py; S=${1:-30}; RUNDEN=${2:-2}
P=/sys/module/gs101_mif/parameters; D=$(ls /sys/class/drm/card*-DSI-1/dpms | head -1)
U=/sys/kernel/config/usb_gadget/g1/UDC; R=$(ls -d /sys/class/usb_role/*/ | head -1)role; N=$(cat $U)
LASTPID=
usb_an() { [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; echo device > $R; sleep 1; echo "$N" > $U
	for w in $(seq 1 30); do [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; sleep 1; done
	echo "kein USB -> Neustart" >> $L; sync; echo b > /proc/sysrq-trigger; }
last_aus() { [ -n "$LASTPID" ] && kill $LASTPID 2>/dev/null; LASTPID=; }
ende() { last_aus; echo 1 > $P/cpu; usb_an; echo "=== fertig $(date +%T)" >> $L; sync; }
trap ende EXIT
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1) je $S s, $RUNDEN Runden, Display $(cat $D)" >> $L
grep -q On $D && { echo "Display an – Abbruch (Messung gilt nur bei Display aus)" >> $L; exit 1; }
python3 $O setze m:B1,B9,L3,L4,L6,B8,L2,B4 s:B4,B5,B10,B7,B3,B6,BA,BD >> $L 2>&1
for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
echo "" > $U; echo none > $R; sleep 10
abschnitt() {	# $1 Name, $2 cpu-Kopplung, $3 Last ja/nein
	echo $2 > $P/cpu
	[ "$3" = ja ] && [ -z "$LASTPID" ] && { taskset 1 sh -c 'while :; do :; done' & LASTPID=$!; }
	[ "$3" = nein ] && last_aus
	sleep 5
	f0=$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq)
	python3 $O start > /dev/null 2>&1
	: > /run/l3m-mif
	for i in $(seq 1 $S); do cut -d' ' -f2 $P/stand >> /run/l3m-mif; sleep 1; done
	echo "--- $1 (cpu=$2, Last $3, Kern0 $f0 kHz, $(date +%T))" >> $L
	python3 $O lies 2>&1 | grep mW | sed 's/(Summe 0x[0-9a-f]*)//; s/^/    /' >> $L
	echo "    MIF-Ist (kHz: Sekunden): $(sort /run/l3m-mif | uniq -c | awk '{printf "%s: %s  ", $2, $1}')" >> $L
}
for r in $(seq 1 $RUNDEN); do
	echo "Runde $r" >> $L
	abschnitt ruhe1 1 nein
	abschnitt last0 0 ja
	abschnitt last1 1 ja
	last_aus
done
rm -f /run/l3m-mif
