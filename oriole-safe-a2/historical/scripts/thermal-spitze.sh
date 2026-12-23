#!/bin/sh
# thermal-spitze.sh <s>: alle Kerne <s> s auslasten; BIG-Temperatur alle ~0,2 s lesen, Höchstwert und Zeitanteile ausgeben
S=${1:-60}; Z=/sys/class/thermal/thermal_zone1/temp
for i in 1 2 3 4 5 6 7 8; do (timeout $S sh -c 'while :; do :; done' &) ; done
e=$(( $(date +%s) + S )); n=0; max=0; u103=0; u110=0; sum=0
while [ $(date +%s) -lt $e ]; do t=$(( $(cat $Z) / 1000 )); n=$((n+1)); sum=$((sum+t)); [ $t -gt $max ] && max=$t; [ $t -ge 103 ] && u103=$((u103+1)); [ $t -ge 110 ] && u110=$((u110+1)); sleep 0.2; done
echo "$(cat /sys/class/thermal/thermal_zone1/type): $n Messungen, Mittel $((sum/n)) °C, Höchstwert $max °C, >=103 °C: $u103, >=110 °C: $u110"
