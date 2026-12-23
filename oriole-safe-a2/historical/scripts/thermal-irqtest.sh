#!/bin/sh
# thermal-irqtest.sh: Kommt der TMU-Interrupt von selbst (ohne dass Linux die Temperatur liest)?
# Zonen kurz abschalten (kein Polling), 0,3 s Volllast, Zeit des Interrupts gegen den Lastbeginn. als root
T=/sys/kernel/tracing; I=$(grep "tmu" /proc/interrupts | head -1 | cut -d: -f1 | tr -d ' ')
until [ $(cat /sys/class/thermal/thermal_zone1/temp) -lt 56000 ]; do sleep 2; done
echo 0 > $T/tracing_on; echo > $T/trace; echo 1 > $T/events/irq/irq_handler_entry/enable
echo "irq==$I" > $T/events/irq/irq_handler_entry/filter; echo 1 > $T/tracing_on
for z in 1 2 3 4; do echo disabled > /sys/class/thermal/thermal_zone$z/mode; done
sleep 1; echo lastbeginn > $T/trace_marker
for i in 1 2 3 4 5 6 7 8; do (timeout 0.3 sh -c 'while :; do :; done' &) ; done
sleep 0.3; echo lastende > $T/trace_marker; sleep 1
for z in 1 2 3 4; do echo enabled > /sys/class/thermal/thermal_zone$z/mode; done
echo 0 > $T/tracing_on; echo 0 > $T/events/irq/irq_handler_entry/enable
grep -E "irq=$I |tracing_mark" $T/trace | sed -E 's/^.{34}//' | head -20; echo "BIG jetzt $(cat /sys/class/thermal/thermal_zone1/temp)"
