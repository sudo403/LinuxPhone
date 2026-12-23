#!/bin/sh
# Kamerafolge 1,2,3 N-mal ohne Pause; jede Zeile sofort auf die Platte des Rechners (über ssh-Ausgabe)
N=${1:-5}
for n in $(seq 1 $N); do for c in 1 2 3; do
  echo "runde $n cam $c start $(cut -d' ' -f1 /proc/uptime) $(cat /sys/module/gs101_mif/parameters/stand)"
  timeout 40 cam -c $c --capture=3 2>&1 | grep -E "fps|rror|fail" | tail -1
done; done; echo fertig
