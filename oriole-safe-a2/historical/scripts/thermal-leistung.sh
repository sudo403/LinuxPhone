#!/bin/sh
# thermal-leistung.sh <s>: 8 Zählschleifen <s> s lang; BIG-Temperatur (Mittel/Höchstwert), mittlerer Takt cpu6
# und geleistete Arbeit (Summe der Zählerstände, in Tausend) – Vergleich von Drossel-Einstellungen. als root
S=${1:-30}; Z=/sys/class/thermal/thermal_zone1/temp; D=/tmp/tl.$$; mkdir -p $D
until [ $(cat $Z) -lt 56000 ]; do sleep 2; done
for i in 1 2 3 4 5 6 7 8; do (e=$(( $(date +%s) + S )); n=0; while [ $(date +%s) -lt $e ]; do k=0; while [ $k -lt 2000 ]; do k=$((k+1)); done; n=$((n+2)); done; echo $n > $D/$i) & done
e=$(( $(date +%s) + S )); n=0; max=0; sum=0; fs=0
while [ $(date +%s) -lt $e ]; do t=$(( $(cat $Z) / 1000 )); f=$(( $(cat /sys/devices/system/cpu/cpufreq/policy6/scaling_cur_freq) / 1000 )); n=$((n+1)); sum=$((sum+t)); fs=$((fs+f)); [ $t -gt $max ] && max=$t; sleep 0.2; done
wait; a=0; for i in 1 2 3 4 5 6 7 8; do a=$((a + $(cat $D/$i))); done; rm -rf $D
echo "$(cat /sys/class/thermal/thermal_zone1/policy): Mittel $((sum/n)) °C, Höchstwert $max °C, cpu6 im Mittel $((fs/n)) MHz, Arbeit $a"
