#!/bin/sh
# odpm-s2idle.sh [Dauern] [Kanäle]: L3M/L4M und Speicher-/LDO-Schienen wach gegen s2idle (S.2.3, Wachstrom).
# Im s2idle bleibt MIF an wie im Wachzustand (SICD in der s2idle-Schleife), aber alle Treiber sind suspendiert
# (UFS mit spm_lvl 5 = Link und PHY aus, WLAN-Link aus). Fällt eine Schiene dort deutlich, hängt ihre Last an
# einem Treiber-Gerät; bleibt sie, an SoC-Teilen, die erst SLEEP (deep) abschaltet.
# Ablauf: Lader aus, USB nachgestellt ab, 60 s wach messen, dann je Dauer (Vorgabe "60 240") ein s2idle-Lauf
# (RTC-Wecker, systemctl suspend mit Drop-in MemorySleepMode=s2idle). Die Differenz der Energien zweier
# Dauern ergibt die reine Schlafleistung. Als root per systemd-run. Protokoll /var/tmp/odpm-s2idle.log.
# Am Ende Lader an, Drop-in weg, USB an.
L=/var/tmp/odpm-s2idle.log; O=/home/user/kt/odpm.py; DAUERN=${1:-60 240}
K=${2:-"m:B1,B5,B9,L3,L4,L6,L15,B8 s:B4,B5,B10,BA,B7,B3,B6,BD"}
U=/sys/kernel/config/usb_gadget/g1/UDC; R=$(ls -d /sys/class/usb_role/*/ | head -1)role; N=$(cat $U)
D=/run/systemd/sleep.conf.d; B=/sys/class/power_supply/max170xx_battery
usb_an() { [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; echo device > $R; sleep 1; echo "$N" > $U
	for w in $(seq 1 30); do [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; sleep 1; done
	echo "kein USB -> Neustart" >> $L; sync; echo b > /proc/sysrq-trigger; }
ende() { python3 /var/tmp/lader.py an >> $L 2>&1; rm -f $D/99-s2idle-test.conf; usb_an
	echo "=== fertig $(date +%T), Akku $(cat $B/capacity) %" >> $L; sync; }
trap ende EXIT
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1) s2idle, Dauern $DAUERN, Akku $(cat $B/capacity) %, Display $(cat /sys/class/drm/card*-DSI-1/dpms)" >> $L
python3 /var/tmp/lader.py aus >> $L 2>&1
mkdir -p $D; printf '[Sleep]\nMemorySleepMode=s2idle\n' > $D/99-s2idle-test.conf
python3 $O setze $K >> $L 2>&1
for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
echo "" > $U; echo none > $R; sleep 15
python3 $O start > /dev/null 2>&1; sleep 60
echo "--- wach 60 s ($(date +%T), MIF $(cut -d' ' -f2 /sys/module/gs101_mif/parameters/stand) kHz)" >> $L
python3 $O lies >> $L 2>&1
for s in $DAUERN; do
	echo "odpm-s2idle: Dauer $s" > /dev/kmsg
	c0=$(cat $B/charge_counter); python3 $O start > /dev/null 2>&1; t0=$(date +%s)
	rtcwake -m no -s $s > /dev/null 2>&1; systemctl suspend; sleep 12
	t1=$(date +%s); c1=$(cat $B/charge_counter)
	k=$(dmesg | sed -n "/odpm-s2idle: Dauer $s\$/,\$p")
	war=$(echo "$k" | grep -o 'PM: suspend entry ([a-z0-9]*)' | tail -1 | grep -o '([a-z0-9]*)')
	echo "--- s2idle $s s: $(date +%T) Fenster $((t1 - t0)) s, geschlafen als $war, Akku $(( (c0 - c1) / 1000 )) mAh" >> $L
	python3 $O lies >> $L 2>&1; sync
done
