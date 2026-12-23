#!/bin/sh
# Display aus, dann Sensoren nach Namen: sensor.sh imx386 imx386 s5kgn1 ... (root)
G=/sys/kernel/debug/pm_genpd/pm_genpd_summary
su user -c "cam -l 2>/dev/null" | grep -E "^[0-9]+:" > /tmp/camliste.txt; cat /tmp/camliste.txt
if grep -qE '^dpu +on' $G; then python3 /home/user/kt/power-taste.py 1; fi
for i in $(seq 1 20); do grep -qE '^dpu +off' $G && break; sleep 1; done
echo "$(grep -E '^(dpu|disp|embedded_g3d) ' $G | tr -s ' ' | tr '\n' ' ') pd_keep=$(cat /sys/module/gs101_drm/parameters/pd_keep)"
sleep 2
for s in "$@"; do
  c=$(grep -i "$s" /tmp/camliste.txt | head -1 | cut -d: -f1)
  echo "$s = cam $c, start $(cut -d' ' -f1 /proc/uptime)"; sync
  su user -c "timeout 40 cam -c $c --capture=3 2>&1 | grep -E 'fps|rror|fail' | tail -1"
  dmesg | grep -q "Internal error" && { echo OOPS; exit 1; }
  sleep 2
done; echo fertig
