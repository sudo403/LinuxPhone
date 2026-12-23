#!/bin/sh
# wdt-schlaf-abnahme.sh [deep-s] [s2idle-s]: Abnahme „Watchdog im Schlaf wie Android“ (Kernel r287, Patch 0166).
# Ab r287 läuft der Watchdog beim Suspend-to-RAM bis in den SYS_SLEEP weiter und wird in syscore_resume neu
# gestellt; bei s2idle schaltet ihn weiter der Geräte-Suspend ab (Mainline). Beide Schlafphasen sind länger als die
# Watchdog-Frist (systemd: 60 s) – ein Neustart hieße: der Zähler steht im SYS_SLEEP nicht bzw. s2idle läuft falsch.
# Als root per systemd-run (SSH sperrt den Schlaf, daher suspend -i). Protokoll /var/tmp/wdt-schlaf.log.
L=/var/tmp/wdt-schlaf.log; T1=${1:-180}; T2=${2:-90}; D=/run/systemd/sleep.conf.d/99-wdt-test.conf
W=/sys/class/watchdog/watchdog0
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1), Start $(cut -d' ' -f1 /proc/uptime) s" > $L
echo "Watchdog: $(cat $W/state 2>/dev/null), Frist $(cat $W/timeout 2>/dev/null) s, Bootstatus $(cat $W/bootstatus 2>/dev/null)" >> $L
echo "panic=$(cat /proc/sys/kernel/panic) softlockup_panic=$(cat /proc/sys/kernel/softlockup_panic) hung_task_timeout_secs=$(cat /proc/sys/kernel/hung_task_timeout_secs 2>/dev/null)" >> $L
for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
mkdir -p /run/systemd/sleep.conf.d
schlaf() {	# $1 = s2idle|deep, $2 = Sekunden
	printf "[Sleep]\nMemorySleepMode=%s\n" "$1" > $D
	echo "wdt-schlaf: $1 $2" > /dev/kmsg
	a=$(cut -d' ' -f1 /proc/uptime); b0=$(date +%s)
	rtcwake -m no -s $2 >/dev/null 2>&1; systemctl suspend -i; sleep 15
	k=$(dmesg | sed -n "/wdt-schlaf: $1 $2\$/,\$p")
	echo "$1 $2 s $(date +%T): $(echo "$k" | grep -o 'PM: suspend entry ([a-z0-9]*)' | tail -1), $(echo "$k" | grep -o 'WAKEUP_STAT 0x[0-9a-f]*' | tail -1), weg $(( $(date +%s) - b0 - 15 )) s, syscore-Neustellung $(echo "$k" | grep -c 'syscore wie Android'), Geräte-Neustellung $(echo "$k" | grep -c 'watchdog enabled$'), uptime $a → $(cut -d' ' -f1 /proc/uptime)" >> $L
}
schlaf deep $T1
schlaf s2idle $T2
rm -f $D
echo "Watchdog danach: $(cat $W/state 2>/dev/null), Frist $(cat $W/timeout 2>/dev/null) s" >> $L
echo "=== fertig $(date +%T)" >> $L; sync
