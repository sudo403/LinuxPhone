#!/bin/sh
P0=$(cat /sys/module/exynos_pmu/parameters/gs101_deep)	# am Ende wie vorgefunden (ab Gerät r34 ist deep Vorgabe, 0 ließe jeden Schlaf scheitern)
# deep-lader.sh [n] [aus] [s2idle]: n deep-Zyklen mit I²C-Mitschnitt (Bus 5), Laderblock des MAX77759 davor/danach; als root
# Frage: Wer setzt nach echtem deep die oberen Bits von CHG_CNFG_00 (0xB9)? Linux (Spur a=069) oder jemand anderes?
L=/var/tmp/deep-lader.log; K=/home/user/kt; T=/sys/kernel/tracing
dump() { python3 $K/lader-dump.py | tr '\n' ' '; echo; }
{ echo "== $(date +%T) $(uname -v | cut -d' ' -f1)"; echo vorher; dump; } > $L
[ "$2" = aus ] && { python3 /var/tmp/lader.py aus; echo "Lader aus:"; dump; } >> $L
echo 0 > $T/tracing_on; echo > $T/trace
echo 'adapter_nr==5' > $T/events/i2c/filter; echo 1 > $T/events/i2c/enable; echo 1 > $T/tracing_on
if [ "$3" != s2idle ]; then echo 1 > /sys/module/exynos_pmu/parameters/gs101_deep
mkdir -p /run/systemd/sleep.conf.d; printf "[Sleep]\nMemorySleepMode=deep\n" > /run/systemd/sleep.conf.d/99-deep-test.conf
else mkdir -p /run/systemd/sleep.conf.d; printf "[Sleep]\nMemorySleepMode=s2idle\n" > /run/systemd/sleep.conf.d/99-deep-test.conf; fi
sh $K/aufwach-loop.sh ${1:-1}
rm -f /run/systemd/sleep.conf.d/99-deep-test.conf; echo $P0 > /sys/module/exynos_pmu/parameters/gs101_deep
echo 0 > $T/events/i2c/enable
grep -E "a=069" $T/trace > /var/tmp/deep-lader.trace
{ echo nachher; dump; [ "$2" = aus ] && { python3 /var/tmp/lader.py an; echo "Lader an:"; dump; }
  cat /var/tmp/aufwach-loop.log
  echo "deep-Eintritte: $(dmesg | grep -c 'gs101-sleep: aufgewacht')"; dmesg | grep -iE "gs101-sleep" | tail -2
  echo "Spur a=069 (Schreibzugriffe mit Daten):"; grep i2c_write /var/tmp/deep-lader.trace | grep -v "l=1 " | tail -40
  echo ende; } >> $L 2>&1; sync
