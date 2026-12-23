#!/bin/sh
# fde-deep.sh [runden] [s] [danach…]: Abnahme Verschlüsselung (#10 V9) – runden × deep-Schlaf von s Sekunden auf der
# verschlüsselten Wurzel (FMP/inlinecrypt). Vor dem ersten Schlaf eine Bezugsdatei (64 MiB Zufall); nach jedem Aufwachen
# Seitencache leeren, Bezugsdatei gegen ihre Prüfsumme lesen, 16 MiB neu schreiben (fsync), Cache leeren, zurücklesen.
# Dazu Schlafart, WAKEUP_STAT und Kernelmeldungen zu UFS, blk-crypto, ext4 und E/A-Fehlern.
# Als root per systemd-run (SSH sperrt den Schlaf). Weitere Argumente werden danach als Befehl ausgeführt
# (z. B. die Strommessung). Protokoll /var/tmp/fde-deep.log.
L=/var/tmp/fde-deep.log; N=${1:-20}; S=${2:-30}; shift 2 2>/dev/null
T=/var/tmp/fde-deep; mkdir -p $T
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1), $N × deep $S s, Wurzel $(dmsetup table root | awk '{print $3}')" > $L
leeren() { sync; echo 3 > /proc/sys/vm/drop_caches; }
dd if=/dev/urandom of=$T/bezug bs=1M count=64 2>/dev/null; sync; b=$(sha256sum < $T/bezug | cut -c1-16); leeren
[ "$(sha256sum < $T/bezug | cut -c1-16)" = "$b" ] && echo "Bezug $b gelesen ok" >> $L || echo "Bezug FEHLER schon vor dem Schlaf" >> $L
for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
[ "$(wc -c < $T/bezug)" = 67108864 ] || { echo "Bezugsdatei falsch groß, Abbruch" >> $L; exit 1; }
echo 1 > /sys/module/exynos_pmu/parameters/gs101_deep
f=0
for r in $(seq 1 $N); do
	echo "fde-deep: Runde $r" > /dev/kmsg
	rtcwake -m no -s $S >/dev/null 2>&1; systemctl suspend; sleep 15
	k=$(dmesg | sed -n "/fde-deep: Runde $r\$/,\$p")
	leeren; [ "$(sha256sum < $T/bezug | cut -c1-16)" = "$b" ] && bz=ok || { bz=FEHLER; f=$((f+1)); }
	dd if=/dev/urandom of=$T/neu bs=1M count=16 2>/dev/null; n1=$(sha256sum < $T/neu | cut -c1-16); sync -f $T/neu 2>/dev/null; sync; leeren
	[ "$(sha256sum < $T/neu | cut -c1-16)" = "$n1" ] && nz=ok || { nz=FEHLER; f=$((f+1)); }
	m=$(echo "$k" | grep -ciE 'ufs.*(err|fail|timeout|reset)|blk-crypto|keyslot|EXT4-fs (error|warning)|I/O error|device-mapper.*(error|fail)')
	echo "Runde $r $(date +%T): $(echo "$k" | grep -o 'PM: suspend entry ([a-z0-9]*)' | tail -1), $(echo "$k" | grep -o 'WAKEUP_STAT 0x[0-9a-f]*' | tail -1), Bezug $bz, neu $nz, Meldungen $m" >> $L
done
rm -rf $T
echo "=== fertig $(date +%T), Fehler $f, Schlaf ok $(cat /sys/power/suspend_stats/success) gescheitert $(cat /sys/power/suspend_stats/fail)" >> $L; sync
[ $# -gt 0 ] && exec "$@"
exit 0
