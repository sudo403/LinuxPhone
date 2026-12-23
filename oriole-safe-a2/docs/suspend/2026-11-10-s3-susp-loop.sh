#!/bin/sh
# Suspend-Schleife: $1 Zyklen, Display aus, RTC-Wecken nach 25 s; Zustand vor/nach jedem Suspend mit sync
N=${1:-12}; L=/var/tmp/susp-loop.log
for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
z() { echo "$1 $(date +%T) up=$(cut -d. -f1 /proc/uptime) pd_keep=$(cat /sys/module/gs101_drm/parameters/pd_keep) dpms=$(cat /sys/class/drm/card*-DSI-1/dpms) dpu=$(awk '$1=="dpu"{print $2}' /sys/kernel/debug/pm_genpd/pm_genpd_summary) wlan=$(cat /sys/class/net/wlan0/operstate 2>/dev/null) fehler=$(dmesg | grep -ciE 'Power domain .* failed|hibern8|rcu.*stall|TRAP')" >> $L; sync; }
echo "== start $(uname -v | cut -d' ' -f1) $(tr ' ' '\n' < /proc/cmdline | grep -c pd_keep)" > $L
sleep 5
[ -n "$2" ] && echo $2 > /sys/module/gs101_drm/parameters/pd_keep
if [ "$(cat /sys/class/drm/card*-DSI-1/dpms)" = On ]; then python3 /var/tmp/power-taste.py; sleep 8; fi
for i in $(seq 1 $N); do
  if [ "$(cat /sys/class/drm/card*-DSI-1/dpms)" = On ]; then python3 /var/tmp/power-taste.py; sleep 9; fi
  z "vor$i"
  rtcwake -m no -s 25 >/dev/null 2>&1
  systemctl suspend
  sleep 9
  z "nach$i"
done
dmesg | grep -iE "Power domain .* failed|hibern8|rcu.*stall|TRAP|Call trace" | tail -10 >> $L
echo fertig >> $L; sync
