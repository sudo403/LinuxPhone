#!/bin/sh
# Display aus; CAM-DVFS $1 kHz, dann Sensoren $2.. ; (root)
G=/sys/kernel/debug/pm_genpd/pm_genpd_summary; K=/home/user/kt
su user -c "cam -l 2>/dev/null" | grep -E "^[0-9]+:" > /tmp/camliste.txt
grep -qE '^dpu +on' $G && python3 $K/power-taste.py 1
for i in $(seq 1 20); do grep -qE '^dpu +off' $G && break; sleep 1; done; sleep 1
insmod $K/dvfsrate.ko id=10 khz=$1 2>/dev/null; dmesg | grep dvfsrate | tail -1
echo "== $(grep -E '^(dpu|disp) ' $G | tr -s ' ' | tr '\n' ' ') pd_keep=$(cat /sys/module/gs101_drm/parameters/pd_keep)"
shift
for s in "$@"; do c=$(grep -i "$s" /tmp/camliste.txt | head -1 | cut -d: -f1)
  echo "$s = cam $c, start $(cut -d' ' -f1 /proc/uptime)"; sync
  su user -c "timeout 40 cam -c $c --capture=3 2>&1 | grep -E 'fps|rror|fail' | tail -1"
  dmesg | grep -q "Internal error" && { echo OOPS; exit 1; }
  python3 $K/cmutop.py | grep -E "CSIS_BUS" | awk '{printf "%s=%s ", $1, $4}'; echo
  sleep 1
done; echo fertig
