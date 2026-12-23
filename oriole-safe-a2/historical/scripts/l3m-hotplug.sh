#!/bin/sh
# l3m-hotplug.sh [s]: L3M/L4M und Speiser mit allen Kernen, ohne Mid/Big (CPU 4–7) und nur mit CPU 0 – wie im
# Bootloader, wo nur Cluster 0 läuft. Anlass: im Fastboot-Modus L3M ≈ 30 statt 123 mW, L4M ≈ 12 statt 65 mW
# (2026-12-02, odpm-fastboot.sh). CPU-Hotplug ist derselbe Weg wie vor jedem deep. Als root, Display aus.
# Am Ende alle Kerne wieder online. Protokoll /var/tmp/l3m-hotplug.log.
O=/home/user/kt/odpm.py; L=/var/tmp/l3m-hotplug.log; T=${1:-20}; C=/sys/devices/system/cpu
messen() { python3 $O start >/dev/null; sleep $T; echo "--- $1 (online: $(cat $C/online))" >> $L
	python3 $O lies 2>&1 | grep -E "mW|Abtast" | sed 's/(Summe 0x[0-9a-f]*)//; s/^/    /' >> $L; }
alle_an() { for n in 1 2 3 4 5 6 7; do echo 1 > $C/cpu$n/online 2>/dev/null; done; }
trap alle_an EXIT
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1), je $T s, Display $(cat $(ls /sys/class/drm/card*-DSI-1/dpms | head -1))" > $L
python3 $O setze m:L3,L4,B9,L6,B1,B5,B4,B8 s:B7,B6,B3,B9,L2,BA,B4,B10 >> $L 2>&1
messen "alle Kerne"
for n in 4 5 6 7; do echo 0 > $C/cpu$n/online; done; messen "ohne CPU 4–7"
for n in 1 2 3; do echo 0 > $C/cpu$n/online; done; messen "nur CPU 0"
alle_an; sleep 2; messen "wieder alle"
echo "=== fertig $(date +%T)" >> $L; sync
