#!/bin/sh
# S.2.3: pm_test-Stufen für mem_sleep=deep, über systemctl suspend (mit Hook). $@ = Stufen
L=/var/tmp/deep-leiter.log
echo "== start $(date +%T) $(uname -v | cut -d" " -f1) stufen: $*" >> $L; sync
sleep 40

echo 1 > /sys/power/pm_debug_messages 2>/dev/null
for s in "$@"; do
  for w in 1 2 3 4 5 6 7 8; do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
  echo deep > /sys/power/mem_sleep
  echo $s > /sys/power/pm_test
  s0=$(cat /sys/power/suspend_stats/success); f0=$(cat /sys/power/suspend_stats/fail)
  echo "stufe $s start $(date +%T)" >> $L; sync
  echo "deep-leiter: Stufe $s" > /dev/kmsg
  [ $s = none ] && rtcwake -m no -s 25 >/dev/null 2>&1
  systemctl suspend
  sleep 35
  echo "stufe $s ende $(date +%T) ok=+$(( $(cat /sys/power/suspend_stats/success) - s0 )) fehl=+$(( $(cat /sys/power/suspend_stats/fail) - f0 )) letzter_fehler=$(cat /sys/power/suspend_stats/last_failed_dev):$(cat /sys/power/suspend_stats/last_failed_step) wlan=$(nmcli -t -f DEVICE,STATE dev | grep ^wlan0)" >> $L; sync
done
echo none > /sys/power/pm_test; echo s2idle > /sys/power/mem_sleep
echo "fertig $(date +%T)" >> $L; sync
