#!/bin/sh
P0=$(cat /sys/module/exynos_pmu/parameters/gs101_deep)	# am Ende wie vorgefunden (ab Gerät r34 ist deep Vorgabe, 0 ließe jeden Schlaf scheitern)
# deep-kamera.sh <0|1> : ein deep-Versuch (gs101_deep=$1), danach Kamerafolge bei Display aus
L=/var/tmp/deep-kamera.log; K=/home/user/kt
echo "== $(date +%T) $(uname -v | cut -d' ' -f1) gs101_deep=$1" >> $L; sync
echo $1 > /sys/module/exynos_pmu/parameters/gs101_deep
mkdir -p /run/systemd/sleep.conf.d
printf "[Sleep]\nMemorySleepMode=deep\n" > /run/systemd/sleep.conf.d/99-deep-test.conf
for w in $(seq 1 20); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
s0=$(cat /sys/power/suspend_stats/success); f0=$(cat /sys/power/suspend_stats/fail); m0=$(cut -d. -f1 /proc/uptime); w0=$(date +%s)
rtcwake -m no -s 25 >/dev/null 2>&1
systemctl suspend
sleep 12
rm -f /run/systemd/sleep.conf.d/99-deep-test.conf
echo $P0 > /sys/module/exynos_pmu/parameters/gs101_deep
echo "  ok=+$(( $(cat /sys/power/suspend_stats/success) - s0 )) fehl=+$(( $(cat /sys/power/suspend_stats/fail) - f0 )) wand=$(( $(date +%s) - w0 ))s lauf=$(( $(cut -d. -f1 /proc/uptime) - m0 ))s" >> $L
dmesg | grep -iE "gs101-sleep|PM: suspend (entry|exit)|Timekeeping suspended" | tail -5 | sed 's/^/  /' >> $L; sync
echo "  Kamera:" >> $L; sync
sh $K/abnahme.sh 3 2>&1 | tail -3 | sed 's/^/  /' >> $L
echo "fertig $1" >> $L; sync
