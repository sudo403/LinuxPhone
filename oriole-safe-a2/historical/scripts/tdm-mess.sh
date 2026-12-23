#!/bin/sh
# tdm-mess.sh: Schlafstrom s2idle (je 600 s, Lader aus, /var/tmp/s2-mess.sh) mit dauernd eingeschaltetem
# AoC-TDM-Pfad zum Lautsprecherverstärker (Zustand nach oriole-audio) gegen abgeschalteten Pfad.
# Start als root: systemd-run --on-active=3 /home/user/kt/tdm-mess.sh ; Ergebnis /var/tmp/s2-mess.log
L=/var/tmp/s2-mess.log
echo "=== TDM an ($(amixer -c0 cget name='TDM_0_RX Mixer EP1' | tail -1)) ===" >> $L
/var/tmp/s2-mess.sh "A" 600
amixer -c0 cset name='TDM_0_RX Mixer EP1' 0 >/dev/null
echo "=== TDM aus ($(amixer -c0 cget name='TDM_0_RX Mixer EP1' | tail -1)) ===" >> $L
/var/tmp/s2-mess.sh "A" 600
amixer -c0 cset name='TDM_0_RX Mixer EP1' 1 >/dev/null
echo "=== tdm-mess fertig $(date +%T) ===" >> $L
