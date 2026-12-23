#!/bin/sh
# thermal-pi.sh an|aus|zeig: CPU-Zonen auf power_allocator mit Androids PI-Parametern (gs101.dtsi) bzw. zurück auf step_wise. als root
T=/sys/class/thermal
setz() { z=$T/thermal_zone$1; echo power_allocator > $z/policy; echo $2 > $z/sustainable_power; echo $3 > $z/k_po; echo $4 > $z/k_pu; echo $5 > $z/k_i; echo $6 > $z/integral_cutoff; }
if [ "$1" = an ]; then setz 1 2000 61 61 51 10000; setz 2 1000 61 61 20 20000; setz 3 200 20 20 20 20000
elif [ "$1" = aus ]; then for i in 1 2 3; do echo step_wise > $T/thermal_zone$i/policy; done; fi
for i in 1 2 3; do z=$T/thermal_zone$i; echo "$(cat $z/type) $(cat $z/policy) sp=$(cat $z/sustainable_power) k_po=$(cat $z/k_po) k_pu=$(cat $z/k_pu) k_i=$(cat $z/k_i) cutoff=$(cat $z/integral_cutoff)"; done
