#!/bin/sh
# Suspend-Schleife 3: wie susp-loop2, zusätzlich pm_test-Stufe ($3: none/platform/devices/freezer/core/processors)
N=${1:-20}; T=${3:-none}; TIEF=${4:-2}; L=/var/tmp/susp-loop3.log
for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
u() { awk 'NR==2{print $3}' /sys/kernel/debug/pm_genpd/$1/idle_states 2>/dev/null; }
z() { echo "$1 $(date +%T) up=$(cut -d. -f1 /proc/uptime) dpms=$(cat /sys/class/drm/card*-DSI-1/dpms) dpu=$(awk '$1=="dpu"{print $2}' /sys/kernel/debug/pm_genpd/pm_genpd_summary) aus_dpu=$(u dpu) $(grep -E '^Domäne' /sys/kernel/debug/gs101-drm/decon | tr -s ' ') fehler=$(dmesg | grep -ciE 'Power domain .* failed|hibern8|rcu.*stall')" >> $L; sync; }
echo "== start $(uname -v | cut -d' ' -f1) tief=$TIEF pm_test=$T pd_keep=${2:-0}" > $L
sleep 5
echo ${2:-0} > /sys/module/gs101_drm/parameters/pd_keep
echo $T > /sys/power/pm_test
sed -i "s/^TIEF_IM_SCHLAF=.*/TIEF_IM_SCHLAF=$TIEF/" /etc/oriole-s2idle.conf
if [ "$(cat /sys/class/drm/card*-DSI-1/dpms)" = Off ]; then python3 /var/tmp/power-taste.py; sleep 6; fi
python3 /var/tmp/power-taste.py; sleep 9
for i in $(seq 1 $N); do
  if [ "$(cat /sys/class/drm/card*-DSI-1/dpms)" = On ]; then python3 /var/tmp/power-taste.py; sleep 9; fi
  z "vor$i"
  echo "susp-loop: Zyklus $i" > /dev/kmsg
  [ "$T" = none ] && rtcwake -m no -s 25 >/dev/null 2>&1
  for w in 1 2 3 4 5 6; do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
  systemctl suspend
  sleep 12; z "nach$i"
done
echo none > /sys/power/pm_test
sed -i "s/^TIEF_IM_SCHLAF=.*/TIEF_IM_SCHLAF=2/" /etc/oriole-s2idle.conf
echo fertig >> $L; sync
