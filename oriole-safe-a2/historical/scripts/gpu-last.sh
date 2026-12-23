#!/bin/sh
# gpu-last.sh <bilder>: GPU-Last über einen Kamerastream der GN1 (GPU-Debayer, volle Auflösung); G3D-Takt, L2, Temperatur und Fehler mitschreiben; als root
N=${1:-300}; F=/sys/class/devfreq/1c500000.gpu
c=$(su user -c "cam -l 2>/dev/null" | grep -i 109000c0 | cut -d: -f1)
dmesg -c > /dev/null
(su user -c "timeout 60 cam -c $c --capture=$N 2>&1" | grep -E "fps" | tail -1 > /tmp/gpulast.txt) &
for i in 1 2 3 4 5 6 7 8; do sleep 1.2; echo "$(cat /sys/bus/platform/devices/1c500000.gpu/power/runtime_status) cur $(( $(cat $F/cur_freq)/1000000 )) g3d $(( $(cat /sys/kernel/debug/clk/g3d/clk_rate)/1000000 )) l2 $(( $(cat /sys/kernel/debug/clk/g3dl2/clk_rate)/1000000 )) MHz, G3D $(( $(cat /sys/class/thermal/thermal_zone4/temp)/1000 )) °C BIG $(( $(cat /sys/class/thermal/thermal_zone1/temp)/1000 )) °C"; done
wait; cut -c1-60 /tmp/gpulast.txt
echo "verfügbar: $(cat $F/available_frequencies | tr ' ' '\n' | sed 's/000000$//' | tr '\n' ' ')"
echo "GPU-Fehler: $(dmesg | grep -ciE 'Unhandled Page fault|sched timeout|js fault'), Abbrüche: $(dmesg | grep -ciE 'external abort|Internal error')"
