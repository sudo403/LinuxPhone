#!/bin/sh
P0=$(cat /sys/module/exynos_pmu/parameters/gs101_deep)	# am Ende wie vorgefunden (ab Gerät r34 ist deep Vorgabe, 0 ließe jeden Schlaf scheitern)
# Reststrom-Probe deep (r188): ACPM-Zähler vor/nach einem deep-Schlaf, Strom per s2-mess
# deep-probe.sh <s> <text>
L=/var/tmp/s2-mess.log
z() { echo "  $(date +%T) ACPM: $(python3 /var/tmp/acpm-flexpmu.py kurz)" >> $L
      python3 /var/tmp/acpm-flexpmu.py stats | grep -E "lpm SLEEP |mif SLEEP |mif_req|slc SLEEP " | sed "s/^/    /" >> $L; sync; }
echo 1 > /sys/module/exynos_pmu/parameters/gs101_deep
mkdir -p /run/systemd/sleep.conf.d
printf "[Sleep]\nMemorySleepMode=deep\n" > /run/systemd/sleep.conf.d/99-deep-test.conf
echo "=== $(date +%T) deep-Probe $2 ($(uname -v | cut -d' ' -f1)), $1 s ===" >> $L; z
/var/tmp/s2-mess.sh A $1; z
rm -f /run/systemd/sleep.conf.d/99-deep-test.conf
echo $P0 > /sys/module/exynos_pmu/parameters/gs101_deep
dmesg | grep -iE "gs101-sleep|WAKEUP_STAT|Timekeeping suspended" | tail -4 >> $L
echo "=== deep-Probe fertig $(date +%T) ===" >> $L; sync
