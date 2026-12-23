#!/bin/sh
# eine Kamera N-mal: $1 Kamera, $2 Anzahl, $3 Pause in s (Vorgabe 0)
for n in $(seq 1 $2); do echo "lauf $n cam $1 $(cut -d' ' -f1 /proc/uptime)"; timeout 40 cam -c $1 --capture=3 2>&1 | grep -E "fps|rror|fail" | tail -1; [ "${3:-0}" != 0 ] && sleep $3; done; echo fertig
