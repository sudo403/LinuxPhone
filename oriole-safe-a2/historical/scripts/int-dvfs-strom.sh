#!/bin/sh
# int-dvfs-strom.sh ["khz-liste"] [s] [runden]: Nutzen der INT-Leerlaufstufe bei Display aus. Android geht im Leerlauf
# auf INT 100 MHz (gs101-b0.dts freq_info min 100000; mif_int_map: MIF ≤ 546 MHz → INT 100 MHz), gs101_mif hält
# INT nie unter 200 MHz (INT_BASIS_KHZ, „ungeprüft“). Als root per systemd-run, Display aus, USB darf stecken
# (ODPM misst die Schienen direkt). Für die Dauer des Laufs CPU-Kopplung von gs101_mif aus und MIF fest auf 421 MHz,
# damit der Regler INT nicht zurückstellt. Je Stufe (Vorgabe "200000 100000") s Sekunden (Vorgabe 30) ODPM
# (INT, INT_M, MIF, Bucks); am Ende INT 200 MHz und Kopplung zurück. Protokoll /var/tmp/int-dvfs-strom.log.
L=/var/tmp/int-dvfs-strom.log; O=/home/user/kt/odpm.py; K=/home/user/kt/dvfsrate.ko
M=/sys/module/gs101_mif/parameters; D=$(ls /sys/class/drm/card*-DSI-1/dpms | head -1)
STUFEN=${1:-"200000 100000"}; S=${2:-30}; N=${3:-3}
setze() { insmod $K id=$1 khz=$2 2>/dev/null; dmesg | grep "dvfsrate: $3" | tail -1 | sed 's/^\[[^]]*\] //'; }
ende() { setze 1 200000 int >> $L; echo 1 > $M/cpu; echo "stand: $(cat $M/stand)" >> $L; echo "=== fertig $(date +%T)" >> $L; sync; }
trap ende EXIT
echo "=== $(date +%T) $(uname -v | cut -d" " -f1) INT-Stufen $STUFEN, je ${S} s, $N Runden, dpms $(cat $D)" > $L
grep -q Off $D || { echo "Display nicht aus – Abbruch" >> $L; exit 1; }
python3 $O setze m:B5,B7,B1,B2,B3,B4 s:B1,B2 >> $L 2>&1
echo 0 > $M/cpu; sleep 1; setze 0 421000 mif >> $L; sleep 2
for runde in $(seq 1 $N); do for k in $STUFEN; do
	echo "Runde $runde: $(setze 1 $k int)" >> $L; sleep 3
	python3 $O start >/dev/null 2>&1; sleep $S
	python3 $O lies 2>&1 | grep -E "mW" | sed 's/(Summe 0x[0-9a-f]*)//; s/^/    /' >> $L
done; done
