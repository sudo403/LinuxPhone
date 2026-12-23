#!/bin/sh
# touch-dpms.sh: Display per virtueller Power-Taste aus und wieder an, dabei
# Touch-Schlafablauf (r260/r261) beobachten. Als root starten.
S=/sys/bus/platform/devices/10d40000.spi/power/runtime_status
D=$(ls /sys/class/drm/card*-DSI-1/dpms | head -1)
irq() { grep -i fts /proc/interrupts | awk '{s=0; for(i=2;i<=9;i++) s+=$i; print s}'; }
zeige() { echo "$1: dpms=$(cat $D) spi=$(cat $S) fts-irq=$(irq) $(date +%T)"; }
T0=$(date '+%F %T')
zeige vorher
grep -q On $D || { python3 /home/user/kt/power-taste.py; sleep 4; zeige "an (erst eingeschaltet)"; T0=$(date '+%F %T'); }
python3 /home/user/kt/power-taste.py; sleep 5
zeige "aus +5s"
sleep 15
zeige "aus +20s"
python3 /home/user/kt/power-taste.py; sleep 4
zeige "an +4s"
sleep 6
zeige "an +10s"
echo "--- Journal seit $T0"
journalctl -k --since "$T0" --no-pager | grep -iE "fts|spi|usi|touch" | cut -c1-200 | tail -30
