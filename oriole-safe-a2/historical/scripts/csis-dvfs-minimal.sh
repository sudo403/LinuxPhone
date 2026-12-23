#!/bin/sh
# Display aus; CAM-DVFS hoch -> Minimalfall; CAM-DVFS niedrig -> Minimalfall (root)
G=/sys/kernel/debug/pm_genpd/pm_genpd_summary; D=/sys/kernel/debug/gs101-csis; K=/home/user/kt
dv() { insmod $K/dvfsrate.ko "$@" 2>/dev/null; dmesg | grep dvfsrate | tail -${N:-1}; }
top() { python3 $K/cmutop.py | grep -E "CSIS_BUS|DISP_BUS" | awk '{printf "%s=%s ", $1, $4}'; echo; }
mini() { echo "-- Minimalfall ($1)"; sync; echo 1 > $D/power; grep -E "^link[014]|CMU_CSIS" $D/status | cut -c1-110; echo 0 > $D/power; echo "-- überlebt ($1)"; }
N=14 dv; top
grep -qE '^dpu +on' $G && python3 $K/power-taste.py 1
for i in $(seq 1 20); do grep -qE '^dpu +off' $G && break; sleep 1; done; sleep 2
echo "== $(grep -E '^(dpu|disp) ' $G | tr -s ' ' | tr '\n' ' ')"; top
dv id=10 khz=664000; top
mini "cam 664 MHz"; sleep 1
dv id=10 khz=67000; top; sleep 1
mini "cam 67 MHz"
echo fertig
