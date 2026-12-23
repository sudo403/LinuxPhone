#!/bin/sh
# ufs-s2idle-deep.sh [runden] [s]: Abnahme „UFS nach abgebrochenem Schlaf“ (r286). Je Runde erst s2idle – die PHY
# bleibt bestromt wie nach einem vorzeitig abgebrochenen deep, „cal done“ kommt nicht –, danach ein echtes deep.
# Bis r285 liefen dabei die PHY-Zähler auseinander (phy_power_on scheiterte mit -110); vor dem nächsten
# Verbindungsaufbau nach echtem deep fehlte dann die PRE_INIT-Kalibrierung (Verdacht für den Hänger vom 02.12.).
# Nach jeder Runde 16 MiB schreiben (fsync), Seitencache verwerfen, Prüfsumme vergleichen.
# Als root per systemd-run (SSH sperrt den Schlaf, daher suspend -i). Protokoll /var/tmp/ufs-s2idle-deep.log.
L=/var/tmp/ufs-s2idle-deep.log; N=${1:-3}; S=${2:-30}; D=/run/systemd/sleep.conf.d/99-ufs-test.conf; F=/var/tmp/ufs-test.bin
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1), $N × (s2idle + deep) je $S s" > $L
for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
mkdir -p /run/systemd/sleep.conf.d
schlaf() {	# $1 = s2idle|deep, $2 = Marke
	printf "[Sleep]\nMemorySleepMode=%s\n" "$1" > $D
	echo "ufs-s2idle-deep: $2" > /dev/kmsg
	rtcwake -m no -s $S >/dev/null 2>&1; systemctl suspend -i; sleep 15
	k=$(dmesg | sed -n "/ufs-s2idle-deep: $2\$/,\$p")
	echo "$2 $(date +%T): $(echo "$k" | grep -o 'PM: suspend entry ([a-z0-9]*)' | tail -1), $(echo "$k" | grep -o 'WAKEUP_STAT 0x[0-9a-f]*' | tail -1), UFS $(cat /sys/bus/platform/devices/14700000.ufs/power_info/link_state), PHY-Kalibrierung offen $(echo "$k" | grep -c 'Kalibrierung Spur\|cal done'), poweron-Fehler $(echo "$k" | grep -c 'phy poweron failed'), UFS-Fehler $(echo "$k" | grep -ciE 'ufs.*(err|fail|timeout|reset)')" >> $L
}
for r in $(seq 1 $N); do
	schlaf s2idle "Runde $r s2idle"
	schlaf deep "Runde $r deep"
	dd if=/dev/urandom of=$F bs=1M count=16 conv=fsync 2>/dev/null; a=$(sha256sum < $F)
	echo 3 > /proc/sys/vm/drop_caches; b=$(sha256sum < $F)
	[ "$a" = "$b" ] && echo "Runde $r: Datei gleich" >> $L || echo "Runde $r: Datei UNGLEICH" >> $L
done
rm -f $D $F
grep -E "errors|Resets|aborts" /sys/kernel/debug/ufshcd/*/stats | sed 's/^/    /' >> $L
echo "=== fertig $(date +%T)" >> $L; sync
