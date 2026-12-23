#!/bin/sh
# zwei Kameras im Wechsel: $1 $2 Kameras, $3 Runden
for n in $(seq 1 $3); do for c in $1 $2; do echo "runde $n cam $c $(cut -d' ' -f1 /proc/uptime)"; timeout 40 cam -c $c --capture=3 2>&1 | grep -E "fps|rror|fail" | tail -1; done; done; echo fertig
