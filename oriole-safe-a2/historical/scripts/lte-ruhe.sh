#!/bin/sh
# lte-ruhe.sh [Minuten] [ntfy-Thema]: Wie oft weckt der Mobilfunk das schlafende Handy ohne Nachrichten? Als root per systemd-run.
# WLAN für die Dauer aus, schläft immer wieder ein (3 s nach jedem Aufwachen), RTC-Wecker am Ende. Mit Thema hält ein ntfy-Abo
# eine Verbindung offen. Pakete auf rmnet* schreibt weckpakete.py mit. Protokoll /var/tmp/lte-ruhe.log
M=${1:-12}; T=$2; L=/var/tmp/lte-ruhe.log; K=/home/user/kt
aufraeumen() { pkill -u user -f '[n]tfy-abo.py'; pkill -f '[w]eckpakete.py'; nmcli radio wifi on; echo "ende $(date +%T)" >> $L; sync; }
trap aufraeumen EXIT; trap 'exit 1' TERM INT
echo "== $(date '+%F %T') $M min, Thema ${T:+ja}" > $L; rm -f /var/tmp/weckpakete.log
nmcli radio wifi off; sleep 6
python3 $K/weckpakete.py 1 rmnet & [ -n "$T" ] && su user -c "python3 /var/tmp/ntfy-abo.py $T" &
sleep 10; E=$(( $(date +%s) + M * 60 )); C=$(cat /sys/class/power_supply/max170xx_battery/charge_counter)
while [ $(date +%s) -lt $E ]; do
	a=$(cat /sys/power/suspend_stats/success); t=$(date +%s)
	rtcwake -m no -s $(( E - t + 2 )) >/dev/null 2>&1; systemctl suspend -i
	for w in $(seq 1 40); do [ "$(cat /sys/power/suspend_stats/success)" != "$a" ] && break; sleep 0.25; done
	echo "$(date +%T) schlief $(( $(date +%s) - t )) s, $(cat /sys/kernel/irq/$(cat /sys/power/pm_wakeup_irq 2>/dev/null)/actions 2>/dev/null)" >> $L
	sleep 3
done
cat /var/tmp/weckpakete.log >> $L
