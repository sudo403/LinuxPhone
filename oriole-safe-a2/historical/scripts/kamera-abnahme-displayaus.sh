#!/bin/sh
# r191: Display aus, Sensoren im Wechsel, $1 Runden; CAM-Stufe während und nach dem Stream (root)
G=/sys/kernel/debug/pm_genpd/pm_genpd_summary; K=/home/user/kt; C=/sys/kernel/debug/clk
su user -c "cam -l 2>/dev/null" | grep -E "^[0-9]+:" > /tmp/camliste.txt
grep -qE '^dpu +on' $G && python3 $K/power-taste.py 1
for i in $(seq 1 20); do grep -qE '^dpu +off' $G && break; sleep 1; done; sleep 2
echo "== $(grep -E '^(dpu|disp) ' $G | tr -s ' ' | tr '\n' ' ') pd_keep=$(cat /sys/module/gs101_drm/parameters/pd_keep) cam=$(cat $C/cam/clk_rate)"
gut=0; n=0
for r in $(seq 1 $1); do for s in 109000c0 109200c0 109100c0 109000c0; do
  c=$(grep -i "$s" /tmp/camliste.txt | head -1 | cut -d: -f1); n=$((n+1))
  su user -c "timeout 40 cam -c $c --capture=3 2>&1 | grep -E 'fps' | tail -1" > /tmp/erg.txt &
  sleep 0.9; mitte=$(cat $C/cam/clk_rate); wait
  grep -q fps /tmp/erg.txt && gut=$((gut+1))
  [ $r -le 2 ] && echo "$s cam=$mitte danach=$(cat $C/cam/clk_rate) $(python3 $K/cmutop.py | grep -E 'MUX_CSIS|DIV_CSIS' | awk '{printf "%s=%s ", $1, $4}') $(cut -c1-40 /tmp/erg.txt)"
  dmesg | grep -q "Internal error" && { echo OOPS; exit 1; }
done; done
echo "gut $gut von $n, uptime $(cut -d' ' -f1 /proc/uptime), $(grep -E '^(dpu) ' $G | tr -s ' ')"
dmesg | grep -iE "csis.*(Bustakt|Ruhestufe|fehl|error)|dvfs" | tail -5
