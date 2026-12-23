#!/bin/sh
# ufs-h8-abnahme.sh [runden]: RAM-Abnahme für Änderungen am UFS-Hibern8-Pfad (Kernel r282). Viele Hibern8-Wechsel
# (kurze Direktlesezugriffe mit Pausen > clkgate_delay 150 ms), Schreib-/Lesevergleich mit fsync, UFS-Fehler im
# Kernelprotokoll, Zähler der Hibern8-Fehler (debugfs stats). Als root. Protokoll /var/tmp/ufs-h8-abnahme.log.
L=/var/tmp/ufs-h8-abnahme.log; N=${1:-300}; D=/var/tmp/ufs-h8-test.bin
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1), $N Runden" > $L
dmesg | grep -ciE "ufs.*(err|fail|timeout|reset)" | sed 's/^/UFS-Fehlermeldungen vorher: /' >> $L
dd if=/dev/urandom of=$D bs=1M count=64 conv=fsync 2>/dev/null; s1=$(md5sum $D | cut -d' ' -f1)
B=$(df /var/tmp | awk 'NR==2{print $1}'); echo "Blockgerät $B" >> $L
i=0; while [ $i -lt $N ]; do
	dd if=$D of=/dev/null bs=4k count=8 skip=$(( (i * 37) % 16000 )) iflag=direct 2>/dev/null
	usleep $(( 160000 + (i % 7) * 60000 )) 2>/dev/null || sleep 0.2
	i=$((i + 1)); done
echo 3 > /proc/sys/vm/drop_caches; s2=$(md5sum $D | cut -d' ' -f1)
echo "Prüfsumme $( [ "$s1" = "$s2" ] && echo gleich || echo ABWEICHEND ) ($s1)" >> $L
rm -f $D; sync
dmesg | grep -ciE "ufs.*(err|fail|timeout|reset)" | sed 's/^/UFS-Fehlermeldungen nachher: /' >> $L
grep -E "errors|Resets|aborts" /sys/kernel/debug/ufshcd/*/stats | sed 's/^/    /' >> $L
echo "Verbindung jetzt: $(cat /sys/bus/platform/devices/14700000.ufs/power_info/link_state)" >> $L
echo "=== fertig $(date +%T)" >> $L; cat $L
