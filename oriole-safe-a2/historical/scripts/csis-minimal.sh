#!/bin/sh
# CSIS-Domäne per debugfs an, Register lesen: erst Display an, dann aus (root)
G=/sys/kernel/debug/pm_genpd/pm_genpd_summary; D=/sys/kernel/debug/gs101-csis
zeig() { echo "== $1: $(grep -E '^(dpu|disp|csis) ' $G | tr -s ' ' | tr '\n' ' ')"; }
grep -qE '^dpu +off' $G && { python3 /home/user/kt/power-taste.py 1; sleep 3; }
echo 1 > $D/power; zeig "Display an, CSIS an"; cat $D/status; echo 0 > $D/power
python3 /home/user/kt/power-taste.py 1
for i in $(seq 1 20); do grep -qE '^dpu +off' $G && break; sleep 1; done; sleep 2
echo 1 > $D/power; zeig "Display aus, CSIS an"; sync; sleep 0.5; cat $D/status; echo 0 > $D/power
echo fertig
