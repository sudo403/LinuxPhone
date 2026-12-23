#!/bin/sh
# l3m-s2idle-ufs.sh [s]: Prüft den früheren Befund „L3M bleibt im s2idle“ mit Blick auf UFS: 30 s wach messen, dann
# ein s2idle von s Sekunden (Drop-in MemorySleepMode=s2idle, RTC-Wecker), danach Kernelmeldungen zu UFS (wurde die
# Verbindung neu aufgebaut = war sie aus?) und die Schienen über das Schlaffenster. USB bleibt verbunden.
# Als root per systemd-run. Protokoll /var/tmp/l3m-s2idle-ufs.log.
L=/var/tmp/l3m-s2idle-ufs.log; O=/home/user/kt/odpm.py; S=${1:-60}; D=/run/systemd/sleep.conf.d
trap 'rm -f $D/99-s2idle-test.conf; sync' EXIT
echo "=== $(date '+%F %T') s2idle $S s, Display $(cat /sys/class/drm/card*-DSI-1/dpms)" > $L
mkdir -p $D; printf '[Sleep]\nMemorySleepMode=s2idle\n' > $D/99-s2idle-test.conf
python3 $O setze m:L3,L4,B9,L6,B1,B5,B4,B8 s:B7,B6,B3,B9,L2,BA,BD,B10 > /dev/null
for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
python3 $O start > /dev/null; sleep 30; echo "--- wach 30 s" >> $L
python3 $O lies | grep -E "L3M|L4M|SD |S9M|S7S|Abtast" | sed 's/(Summe 0x[0-9a-f]*)//' >> $L
echo "l3m-s2idle-ufs: Beginn" > /dev/kmsg
python3 $O start > /dev/null; rtcwake -m no -s $S > /dev/null 2>&1; systemctl suspend; sleep 10
echo "--- s2idle-Fenster ($(dmesg | sed -n '/l3m-s2idle-ufs: Beginn/,$p' | grep -o 'PM: suspend entry ([a-z0-9]*)' | tail -1))" >> $L
python3 $O lies | grep -E "L3M|L4M|SD |S9M|S7S|Abtast" | sed 's/(Summe 0x[0-9a-f]*)//' >> $L
echo "--- Kernelmeldungen UFS/Regler seit Beginn:" >> $L
dmesg | sed -n '/l3m-s2idle-ufs: Beginn/,$p' | grep -iE "ufs|vcc|PM: suspend|s2idle|Freezing" | cut -c1-160 >> $L
echo "UFS jetzt: $(cat /sys/bus/platform/devices/14700000.ufs/power_info/link_state)" >> $L
