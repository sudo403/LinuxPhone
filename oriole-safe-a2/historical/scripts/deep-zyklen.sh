#!/bin/sh
# deep-zyklen.sh [runden] [s]: RAM-Abnahme – runden × deep-Schlaf von s Sekunden (RTC-Wecker, systemctl suspend),
# danach je Runde Schlafart, WAKEUP_STAT, UFS-Zustand und UFS-Fehler. Als root per systemd-run (SSH sperrt den
# Schlaf). Protokoll /var/tmp/deep-zyklen.log.
L=/var/tmp/deep-zyklen.log; N=${1:-3}; S=${2:-30}
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1), $N × deep $S s" > $L
for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
for r in $(seq 1 $N); do
	echo "deep-zyklen: Runde $r" > /dev/kmsg
	rtcwake -m no -s $S >/dev/null 2>&1; systemctl suspend; sleep 15
	k=$(dmesg | sed -n "/deep-zyklen: Runde $r\$/,\$p")
	echo "Runde $r $(date +%T): $(echo "$k" | grep -o 'PM: suspend entry ([a-z0-9]*)' | tail -1), $(echo "$k" | grep -o 'WAKEUP_STAT 0x[0-9a-f]*' | tail -1), UFS $(cat /sys/bus/platform/devices/14700000.ufs/power_info/link_state), UFS-Fehler $(echo "$k" | grep -ciE 'ufs.*(err|fail|timeout|reset)')" >> $L
done
echo "=== fertig $(date +%T)" >> $L; sync
