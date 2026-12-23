#!/bin/sh
# deep-gpu.sh: echter deep-Schlaf, danach Kameraläufe mit Zählung der GPU-Seitenfehler; Stufenwunsch bei ruhender GPU
L=/var/tmp/deep-gpu.log; K=/home/user/kt
kam() { c=$(su user -c "cam -l 2>/dev/null" | grep -i 109000c0 | cut -d: -f1); a=$(date +%s%N)
  n=$(su user -c "timeout 40 cam -c $c --capture=3 2>&1" | grep -c fps)
  echo "  $1: $n Bilder, $(( ($(date +%s%N) - a)/1000000 )) ms, Seitenfehler neu $(dmesg -c | grep -c 'Unhandled Page fault')" >> $L; sync; }
dv() { insmod $K/dvfsrate.ko $1 2>/dev/null; dmesg | grep dvfsrate | tail -${2:-1} | sed 's/^/  /' >> $L; sync; }
echo "== $(date +%T) $(uname -v | cut -d' ' -f1)" >> $L
dmesg -c > /dev/null; kam vor-deep; dv "" 14
P0=$(cat /sys/module/exynos_pmu/parameters/gs101_deep)	# am Ende wie vorgefunden (ab Gerät r34 Vorgabe 1)
echo 1 > /sys/module/exynos_pmu/parameters/gs101_deep
mkdir -p /run/systemd/sleep.conf.d; printf "[Sleep]\nMemorySleepMode=deep\n" > /run/systemd/sleep.conf.d/99-deep-test.conf
for w in $(seq 1 20); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
rtcwake -m no -s 25 >/dev/null 2>&1; systemctl suspend; sleep 12
rm -f /run/systemd/sleep.conf.d/99-deep-test.conf; echo $P0 > /sys/module/exynos_pmu/parameters/gs101_deep
dmesg | grep -iE "gs101-sleep" | tail -1 | sed 's/^/  /' >> $L
kam nach-deep-1; kam nach-deep-2; dv "" 14
# r194: Stufenwunsch bei ruhender GPU über devfreq (min_freq) – darf die Firmware erst beim Einschalten erreichen.
# (dvfsrate id=5/6 bei g3d off-0 setzt das Handy zurück: Firmware fasst die PLL der stromlosen CMU_G3D an.)
F=/sys/class/devfreq/1c500000.gpu
echo "  GPU $(cat /sys/bus/platform/devices/1c500000.gpu/power/runtime_status), $(grep -E '^g3d ' /sys/kernel/debug/pm_genpd/pm_genpd_summary | tr -s ' '), cur $(cat $F/cur_freq)" >> $L; sync
echo 302000000 > $F/min_freq; sleep 1; echo "  min_freq 302 MHz gesetzt, cur $(cat $F/cur_freq)" >> $L; sync
kam nach-min-302; echo "  cur $(cat $F/cur_freq)" >> $L
echo 0 > $F/min_freq; sleep 1; kam nach-min-0; echo "  cur $(cat $F/cur_freq)" >> $L
echo fertig >> $L; sync
