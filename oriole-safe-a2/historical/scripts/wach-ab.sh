#!/bin/sh
# wach-ab.sh [s] [runden]: A/B-Vergleich Wachstrom bei Display aus (USB nachgestellt ab, Lader aus).
# A = Ist-Zustand; B = ohne Weckquellen: CPU/G3D-Thermalzonen ohne 500-ms-Polling (Zone kurz
# deaktiviert, simuliert polling-delay 0 wie Android), tuned, tuned-ppd und gvfs-afc gestoppt.
# Je Phase s Sekunden current_now 1×/s + ODPM-Summe. Am Ende alles zurück. Als root per systemd-run.
# Protokoll /var/tmp/wach-ab.log.
L=/var/tmp/wach-ab.log; O=/home/user/kt/odpm.py; S=${1:-90}; R0=${2:-2}; B=/sys/class/power_supply/max170xx_battery
U=/sys/kernel/config/usb_gadget/g1/UDC; R=$(ls -d /sys/class/usb_role/*/ | head -1)role; N=$(cat $U)
ZONEN="big-thermal mid-thermal little-thermal g3d-thermal"
zone() { for z in /sys/class/thermal/thermal_zone*; do grep -qx "$1" $z/type && echo $z; done; }
usb_an() { [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; echo device > $R; sleep 1; echo "$N" > $U
	for w in $(seq 1 30); do [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; sleep 1; done
	echo "kein USB -> Neustart" >> $L; sync; echo b > /proc/sysrq-trigger; }
a_zustand() { for n in $ZONEN; do echo enabled > $(zone $n)/mode; done
	systemctl start tuned tuned-ppd; systemctl --user -M user@ start gvfs-afc-volume-monitor 2>/dev/null; }
b_zustand() { for n in $ZONEN; do echo disabled > $(zone $n)/mode; done
	systemctl stop tuned-ppd tuned; systemctl --user -M user@ stop gvfs-afc-volume-monitor 2>/dev/null; }
ende() { a_zustand; python3 /var/tmp/lader.py an >/dev/null 2>&1; usb_an; echo "=== fertig $(date +%T)" >> $L; sync; }
trap ende EXIT
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1), $S s × $R0 Runden, Display $(cat /sys/class/drm/card*-DSI-1/dpms), Akku $(cat $B/capacity) %" > $L
python3 /var/tmp/lader.py aus >/dev/null 2>&1
python3 $O setze m:B9,B1,B5,B4,B8,B2,B3,B6 s:B7,B6,B3,B9,B1,B2,B4,B5 >/dev/null
for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
echo "" > $U; echo none > $R; sleep 10
phase() { sleep 10; t0=$(cut -d' ' -f1 /proc/uptime); i0=$(awk '/^ *[0-9]+:|IPI/{for(i=2;i<=9;i++)s+=$i}END{print s}' /proc/interrupts)
	python3 $O start >/dev/null; summe=0
	for i in $(seq 1 $S); do summe=$((summe + $(cat $B/current_now))); sleep 1; done
	t1=$(cut -d' ' -f1 /proc/uptime); i1=$(awk '/^ *[0-9]+:|IPI/{for(i=2;i<=9;i++)s+=$i}END{print s}' /proc/interrupts)
	echo "$1: Akku Ø $(( -summe / S / 1000 )) mA, IRQ/s $(echo "$i0 $i1 $t0 $t1" | awk '{printf "%.0f", ($2-$1)/($4-$3)}'), $(python3 $O lies | grep Summe | sed 's/,.*//')" >> $L
	python3 $O lies | grep mW | grep -v Summe | awk '{printf " %s=%s", $2, $3}' >> $L; echo >> $L; }
for r in $(seq 1 $R0); do a_zustand; phase "Runde $r A"; b_zustand; phase "Runde $r B"; done
