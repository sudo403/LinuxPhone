#!/bin/sh
# Leerlaufstrom mit MIF-Regler an (gs101_mif.cpu=1) gegen aus (=0), Display aus, Lader aus,
# abwechselnd je 40 s, Mittel aus current_now. Ergebnis in /var/tmp/mif-strom.log
L=/var/tmp/mif-strom.log; B=/sys/class/power_supply/max170xx_battery; P=/sys/module/gs101_mif/parameters
echo "=== $(date +%T) MIF-Regler an/aus im Leerlauf, Display $(cat /sys/class/drm/card*-DSI-1/dpms) ===" >> $L
python3 /var/tmp/lader.py aus >> $L; sleep 25
trap 'echo 1 > $P/cpu; python3 /var/tmp/lader.py an >> $L' EXIT
for r in 1 2 3 4; do
  for c in 0 1; do
    echo $c > $P/cpu; sleep 5; h0=$(cat $P/zahl_hoch); m0=$(cat $P/zahl_mittel); n0=$(cat $P/zahl_niedrig); z0=$(cat $P/zahl_setzen)
    s=0; n=0; while [ $n -lt 40 ]; do s=$((s + $(cat $B/current_now))); n=$((n + 1)); sleep 1; done
    echo "$(date +%T) Regler $c: $((s / n / 1000)) mA, Fenster hoch +$(($(cat $P/zahl_hoch) - h0)) mittel +$(($(cat $P/zahl_mittel) - m0)) niedrig +$(($(cat $P/zahl_niedrig) - n0)), gesetzt +$(($(cat $P/zahl_setzen) - z0)), $(cat $P/stand)" >> $L; sync
  done
done
echo "=== fertig $(date +%T) ===" >> $L; sync
