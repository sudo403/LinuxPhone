#!/bin/sh
P0=$(cat /sys/module/exynos_pmu/parameters/gs101_deep)	# am Ende wie vorgefunden (ab Gerät r34 ist deep Vorgabe, 0 ließe jeden Schlaf scheitern)
# deep-loop.sh <n>: n Schlafzyklen mit echtem deep (Schalter + Drop-in), danach GPU-/Kameraprobe; als root
L=/var/tmp/deep-loop.log; K=/home/user/kt
echo 1 > /sys/module/exynos_pmu/parameters/gs101_deep
mkdir -p /run/systemd/sleep.conf.d; printf "[Sleep]\nMemorySleepMode=deep\n" > /run/systemd/sleep.conf.d/99-deep-test.conf
sh $K/aufwach-loop.sh ${1:-6}
rm -f /run/systemd/sleep.conf.d/99-deep-test.conf; echo $P0 > /sys/module/exynos_pmu/parameters/gs101_deep
{ echo "== $(date +%T) $(uname -v | cut -d' ' -f1) deep-Schleife ${1:-6}"; cat /var/tmp/aufwach-loop.log
  echo "deep-Eintritte: $(dmesg | grep -c 'gs101-sleep: aufgewacht'), abgelehnt: $(dmesg | grep -ciE 'gs101-sleep.*(nicht|abgelehnt)')"
  dmesg | grep -iE "gs101-sleep" | tail -2
  sh $K/abnahme.sh 3 2>&1 | grep -E "^gut|OOPS"
  echo "GPU-Seitenfehler $(dmesg | grep -c 'Unhandled Page fault'), sched timeout $(dmesg | grep -c 'gpu sched timeout'), Abbrüche $(dmesg | grep -ciE 'external abort|Internal error|failed: -110')"
  echo "WLAN $(nmcli -t -f DEVICE,STATE dev | grep ^wlan0) BT $(hciconfig 2>/dev/null | grep -c 'UP RUNNING') Ton-Karte $(grep -c aoc /proc/asound/cards)"
  echo ende; } >> $L 2>&1; sync
