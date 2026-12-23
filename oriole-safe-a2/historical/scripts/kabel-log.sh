#!/bin/sh
# Kabeltest HSI0: jede Sekunde Zustand, nur bei Änderung eine Zeile nach /var/tmp/kabel-log.txt
# rpm = Runtime-Status von dwc3-Kern/Glue/PHY/CMU_HSI0 (a = active, s = suspended)
L=/var/tmp/kabel-log.txt; alt=; P=/sys/bus/platform/devices
r() { cat "$P/$1/power/runtime_status" 2>/dev/null | cut -c1; }
echo "== start $(date +%T) $(uname -v | cut -d' ' -f1)" >> $L
while :; do
  z="udc=$(cat /sys/class/udc/*/state) ori=$(cat /sys/class/typec/port0/orientation) rolle=$(cat /sys/class/usb_role/*/role) rpm=$(r 11110000.usb)$(r soc@0:usb@11110000)$(r 11100000.phy)$(r 11000000.clock-controller) vbus=$(cat /sys/class/power_supply/tcpm-source-psy-5-0025/online) schlaf=$(cat /sys/power/suspend_stats/success)"
  [ "$z" = "$alt" ] || { echo "$(date +%T) $z" >> $L; alt=$z; }
  sleep 1
done
