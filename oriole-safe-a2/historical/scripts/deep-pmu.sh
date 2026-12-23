#!/bin/sh
P0=$(cat /sys/module/exynos_pmu/parameters/gs101_deep)	# am Ende wie vorgefunden (ab Gerät r34 ist deep Vorgabe, 0 ließe jeden Schlaf scheitern)
# deep-pmu.sh: PMU-Register G3D/EMBEDDED_G3D (0x1e00–0x207c) vor und nach echtem deep, GPU jeweils aus und an
L=/var/tmp/deep-pmu.log; R=/sys/kernel/debug/regmap/17460000.system-controller-pmu_regs/registers
pmu() { echo "-- $1 ($(grep -E '^embedded_g3d' /sys/kernel/debug/pm_genpd/pm_genpd_summary | tr -s ' '))" >> $L
  grep -E '^(1e|1f|20)[0-9a-f][0-9a-f]: ' $R | tr '\n' ' ' >> $L; echo >> $L; sync; }
an() { echo on > /sys/bus/platform/devices/1c500000.gpu/power/control; sleep 1; pmu "$1 GPU an"; echo auto > /sys/bus/platform/devices/1c500000.gpu/power/control; sleep 2; }
echo "== $(date +%T) $(uname -v | cut -d' ' -f1)" >> $L
pmu "frisch GPU aus"; an frisch
echo 1 > /sys/module/exynos_pmu/parameters/gs101_deep
mkdir -p /run/systemd/sleep.conf.d; printf "[Sleep]\nMemorySleepMode=deep\n" > /run/systemd/sleep.conf.d/99-deep-test.conf
for w in $(seq 1 20); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
rtcwake -m no -s 25 >/dev/null 2>&1; systemctl suspend; sleep 12
rm -f /run/systemd/sleep.conf.d/99-deep-test.conf; echo $P0 > /sys/module/exynos_pmu/parameters/gs101_deep
dmesg | grep -iE "gs101-sleep" | tail -1 | sed 's/^/  /' >> $L
pmu "nach deep GPU aus"; an "nach deep"
echo fertig >> $L; sync
