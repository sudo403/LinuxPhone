#!/bin/sh
# thermal-last.sh <s>: alle Kerne <s> Sekunden auslasten, Temperaturen und Drosselstufen mitschreiben
S=${1:-60}; T=/sys/class/thermal
z() { printf "%3ds" $1; for n in 1 2 3 4; do printf " %s %2d" $(cut -d- -f1 $T/thermal_zone$n/type) $(( $(cat $T/thermal_zone$n/temp) / 1000 )); done
  printf " | Stufen"; for c in $T/cooling_device*; do printf " %s" $(cat $c/cur_state); done
  printf " | MHz %s %s %s\n" $(( $(cat /sys/devices/system/cpu/cpufreq/policy0/scaling_cur_freq)/1000 )) $(( $(cat /sys/devices/system/cpu/cpufreq/policy4/scaling_cur_freq)/1000 )) $(( $(cat /sys/devices/system/cpu/cpufreq/policy6/scaling_cur_freq)/1000 )); }
z 0
for i in 1 2 3 4 5 6 7 8; do (timeout $S sh -c 'while :; do :; done' &) ; done
t=0; while [ $t -lt $S ]; do sleep 5; t=$((t+5)); z $t; done
sleep 10; z $((S+10)); sleep 20; z $((S+30))
