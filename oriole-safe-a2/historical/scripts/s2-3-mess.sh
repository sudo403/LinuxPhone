#!/bin/sh
# S.2.3: Schlafstrom deep (SYS_SLEEP) gegen s2idle, je 600 s, Lader aus
echo 1 > /sys/module/exynos_pmu/parameters/gs101_deep
mkdir -p /run/systemd/sleep.conf.d
printf "[Sleep]\nMemorySleepMode=deep\n" > /run/systemd/sleep.conf.d/99-deep-test.conf
echo "=== deep ===" >> /var/tmp/s2-mess.log
/var/tmp/s2-mess.sh "A" 600
rm -f /run/systemd/sleep.conf.d/99-deep-test.conf
echo "=== s2idle ===" >> /var/tmp/s2-mess.log
/var/tmp/s2-mess.sh "A" 600
echo "=== s2-3 fertig $(date +%T) ===" >> /var/tmp/s2-mess.log
