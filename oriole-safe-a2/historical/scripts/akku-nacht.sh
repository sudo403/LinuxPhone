#!/bin/sh
# Nachttest (S.1c/S.2.2): alle 30 s (Wachzeit) Akku, Kabel, Display, WLAN, Schlafzähler, Gesamtschlaf, CPD/SICD
# Auf dem Handy als root starten (überlebt das Abmelden, nicht den Neustart):
#   systemd-run --unit=akku-nacht /var/tmp/akku-nacht.sh
# Stoppen: systemctl stop akku-nacht
B=/sys/class/power_supply/max170xx_battery
P=/sys/module/exynos_pmu/parameters
L=/var/tmp/akku-nacht.log
echo "--- Start $(date '+%F %T') $(uname -v | cut -d' ' -f1) Zeit kap% charge_uAh strom_uA kabel dpms wlan schlaf_ok schlaf_fail schlaf_s cpd sicd" >> $L
while :; do
	w=$(cat /sys/class/net/wlan0/operstate 2>/dev/null || echo -)
	echo "$(date +%T) $(cat $B/capacity) $(cat $B/charge_counter) $(cat $B/current_now) $(cat /sys/class/power_supply/tcpm-source-psy-1-0025/online) $(cat /sys/class/drm/card*-DSI-1/dpms) $w $(cat /sys/power/suspend_stats/success) $(cat /sys/power/suspend_stats/fail) $(python3 -c 'import time; print(int(time.clock_gettime(time.CLOCK_BOOTTIME) - time.monotonic()))') $(cat $P/gs101_cpd_zahl) $(cat $P/gs101_sicd_zahl)" >> $L
	sleep 30
done
