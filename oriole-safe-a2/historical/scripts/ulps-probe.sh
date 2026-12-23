#!/bin/sh
# ulps-probe.sh [n_kurz] [n_lang]: Abnahme Hibernation Schritt 2 (gs101-drm debugfs ulps-probe, Kernel mit
# Commit „debugfs ulps-probe“). Als root, Display muss AN sein (sonst -ENODEV). n_kurz Zyklen mit 50 ms
# (Vorgabe 100), n_lang Zyklen mit 60 s (Vorgabe 0; phoc steht während jeder Probe). Danach Zeile
# „ULPS-Probe“ aus debugfs gs101-drm/dsim und die Kernelmeldungen. Bild bitte ansehen: es muss stehen
# bleiben, danach muss Touch normal zeichnen. Protokoll /var/tmp/ulps-probe.log
L=/var/tmp/ulps-probe.log; D=/sys/kernel/debug/gs101-drm
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1), Display $(cat /sys/class/drm/card*-DSI-1/dpms)" >> $L
f=0
for i in $(seq 1 ${1:-100}); do echo 50 > $D/ulps-probe || f=$((f+1)); sleep 0.2; done
for i in $(seq 1 ${2:-0}); do echo 60000 > $D/ulps-probe || f=$((f+1)); sleep 1; done
echo "fehlgeschlagene Schreibvorgänge: $f" >> $L
grep -E "Zustand|ULPS-Probe" $D/dsim >> $L
dmesg | grep -E "ULPS-Probe|ULPS-(Ein|Aus)tritt: Schritt|DSI-Senden hängt|keine DSI-Antwort|Rettung" | tail -8 >> $L
echo "Bildzähler $(cat /sys/bus/platform/devices/1c300000.display-controller/frame_count)" >> $L
