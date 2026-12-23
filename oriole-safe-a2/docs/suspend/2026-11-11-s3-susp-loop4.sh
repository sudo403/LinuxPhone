#!/bin/sh
# Suspend-Schleife 4 (S.3-Abnahme): wechselt je Zyklus den Zustand vor dem Schlaf:
# 1 = Display aus (Domänen stromlos), 2 = Display an, 3 = Display aus + Kamera kurz vorher, 4 = Display an + Kamera nach dem Aufwachen
N=${1:-20}; L=/var/tmp/susp-loop4.log
for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
dp() { cat /sys/class/drm/card*-DSI-1/dpms; }
taste() { python3 /var/tmp/power-taste.py; sleep ${1:-6}; }
z() { echo "$1 $(date +%T) mono=$(cut -d. -f1 /proc/uptime) dpms=$(dp) dpu=$(awk '$1=="dpu"{print $2}' /sys/kernel/debug/pm_genpd/pm_genpd_summary) csis=$(awk '$1=="csis"{print $2}' /sys/kernel/debug/pm_genpd/pm_genpd_summary) $(grep -E '^Domäne' /sys/kernel/debug/gs101-drm/decon | tr -s ' ') fehler=$(dmesg | grep -ciE 'Power domain .* failed|hibern8|rcu.*stall|gs101-diag-sea|Internal error') $2" >> $L; sync; }
echo "== start $(uname -v | cut -d' ' -f1)" > $L
sleep 5; echo 0 > /sys/module/gs101_drm/parameters/pd_keep
[ "$(dp)" = Off ] && taste 6
taste 9; taste 6
for i in $(seq 1 $N); do
  m=$(( (i - 1) % 4 + 1 )); k=""
  case $m in
    1|3) [ "$(dp)" = On ] && taste 9;;
    2|4) [ "$(dp)" = Off ] && taste 6;;
  esac
  [ $m = 3 ] && k="cam=$(su user -c 'cam -c 1 --capture=20 >/dev/null 2>&1; echo $?')"
  z "vor$i-m$m" "$k"
  echo "susp-loop4: Zyklus $i Modus $m" > /dev/kmsg
  rtcwake -m no -s 20 >/dev/null 2>&1
  for w in 1 2 3 4 5 6; do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
  systemctl suspend
  sleep 8; k=""
  [ $m = 4 ] && k="cam=$(su user -c 'cam -c 2 --capture=20 >/dev/null 2>&1; echo $?')"
  z "nach$i-m$m" "$k"
done
echo fertig >> $L; sync
