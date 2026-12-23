#!/bin/sh
# hiber-odpm.sh: Display an, stehendes Bild; ODPM-Sätze 0 und 1 je 20 s mit hibernation=0 und =1 (pd_keep=0)
L=/var/tmp/hiber-odpm.log; O=/home/user/kt/odpm.py; PM=/sys/module/gs101_drm/parameters
D=$(ls /sys/class/drm/card*-DSI-1/dpms | head -1); H=/sys/kernel/debug/gs101-drm/hibernation
taste() { python3 /home/user/kt/power-taste.py >/dev/null 2>&1; }
echo "=== $(date +%T) $(uname -v | cut -d" " -f1) pd_keep $(cat $PM/pd_keep)" > $L
for satz in 0 1; do
 python3 $O satz $satz >/dev/null 2>&1
 for h in 0 1; do
  echo 0 > $PM/hibernation; grep -q On $D && { taste; sleep 3; }; taste; sleep 2; echo $h > $PM/hibernation; sleep 4
  e0=$(awk "/^Eintritte/{print \$2}" $H)
  python3 $O start >/dev/null 2>&1; sleep 20; echo "--- Satz $satz, hibernation $h, dpms $(cat $D), Eintritte +$(( $(awk "/^Eintritte/{print \$2}" $H) - e0 )), $(awk "/^Zustand/{print \$2,\$3}" $H), $(awk "\$1==\"dpu\"||\$1==\"disp\"{printf \"%s=%s \",\$1,\$2}" /sys/kernel/debug/pm_genpd/pm_genpd_summary)" >> $L
  python3 $O lies 2>&1 | grep -E "mW|Summe" | grep -vE " 0\.000 mW" >> $L
 done
done
echo 0 > $PM/hibernation; echo "=== fertig $(date +%T)" >> $L
