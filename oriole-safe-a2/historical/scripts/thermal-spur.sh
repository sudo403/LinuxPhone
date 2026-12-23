#!/bin/sh
# thermal-spur.sh: Lastbeginn mit Tracing (Thermal-Ereignisse, TMU-Interrupt) – wann greift die Drosselung? als root
T=/sys/kernel/tracing; I=$(grep "tmu" /proc/interrupts | head -1 | cut -d: -f1 | tr -d ' ')
until [ $(cat /sys/class/thermal/thermal_zone1/temp) -lt 56000 ]; do sleep 2; done
echo 0 > $T/tracing_on; echo > $T/trace
for e in thermal/thermal_temperature thermal/thermal_zone_trip thermal/cdev_update irq/irq_handler_entry; do echo 1 > $T/events/$e/enable; done
[ -n "$I" ] && echo "irq==$I" > $T/events/irq/irq_handler_entry/filter
echo 1 > $T/tracing_on; python3 /home/user/kt/thermal-anlauf.py ${1:-1} > /var/tmp/anlauf.txt; echo 0 > $T/tracing_on
echo 0 > $T/events/thermal/enable; echo 0 > $T/events/irq/irq_handler_entry/enable
sed -n 2,3p /var/tmp/anlauf.txt
grep -E "big-thermal|irq=$I |cpu6|cpu7" $T/trace | sed -E 's/^.{34}//' | head -${2:-70}
