#!/bin/sh
# Stromkosten des Speichertakts im Leerlauf (Display aus, Lader aus): abwechselnd
# MIF 421000 und $1 kHz, je 45 s, Mittel aus current_now (1/s). Ergebnis in /var/tmp/mif-strom.log
L=/var/tmp/mif-strom.log; B=/sys/class/power_supply/max170xx_battery
H=${1:-3172000}; N=${2:-4}
echo "=== $(date +%T) MIF-Strom 421000 gegen $H, Display $(cat /sys/class/drm/card*-DSI-1/dpms) ===" >> $L
python3 /var/tmp/lader.py aus >> $L; sleep 25
trap 'insmod /var/tmp/mifrate.ko mif=421000 2>/dev/null; python3 /var/tmp/lader.py an >> $L' EXIT
for r in $(seq 1 $N); do
  for f in 421000 $H; do
    insmod /var/tmp/mifrate.ko mif=$f 2>/dev/null; sleep 5
    s=0; n=0; while [ $n -lt 40 ]; do s=$((s + $(cat $B/current_now))); n=$((n + 1)); sleep 1; done
    echo "$(date +%T) MIF $f: $((s / n / 1000)) mA (Firmware $(python3 /var/tmp/lese.py 286d0 4 | cut -d" " -f5), Display $(cat /sys/class/drm/card*-DSI-1/dpms))" >> $L; sync
  done
done
echo "=== fertig $(date +%T) ===" >> $L; sync
