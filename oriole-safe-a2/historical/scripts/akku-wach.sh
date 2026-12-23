#!/bin/sh
# akku-wach.sh [s]: Akkustrom wach bei Display aus, Lader aus, USB nachgestellt ab (Gadget gelöst, Rolle none ->
# HSI0 aus), s Sekunden je 1 Probe current_now, dazu L3M/L4M über dasselbe Fenster. Vergleichbar mit
# odpm-wach-alle.sh (r281: 109–119 mA). Am Ende USB und Lader wieder an. Als root per systemd-run.
# Protokoll /var/tmp/akku-wach.log.
L=/var/tmp/akku-wach.log; O=/home/user/kt/odpm.py; S=${1:-60}; B=/sys/class/power_supply/max170xx_battery
U=/sys/kernel/config/usb_gadget/g1/UDC; R=$(ls -d /sys/class/usb_role/*/ | head -1)role; N=$(cat $U)
usb_an() { [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; echo device > $R; sleep 1; echo "$N" > $U
	for w in $(seq 1 30); do [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; sleep 1; done
	echo "kein USB -> Neustart" >> $L; sync; echo b > /proc/sysrq-trigger; }
ende() { python3 /var/tmp/lader.py an >/dev/null 2>&1; usb_an; echo "=== fertig $(date +%T)" >> $L; sync; }
trap ende EXIT
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1), $S s, Display $(cat /sys/class/drm/card*-DSI-1/dpms), Akku $(cat $B/capacity) %" > $L
python3 /var/tmp/lader.py aus >/dev/null 2>&1
# Kanäle über die Umgebung KANAELE wählbar (Vorgabe wie bisher)
python3 $O setze ${KANAELE:-m:L3,L4,B9,L6,B1,B5,B4,B8 s:B7,B6,B3,B9,L2,BA,BD,B10} >/dev/null
for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
echo "" > $U; echo none > $R; sleep 10
# Aktivität im Messfenster (Auswertung: scripts/wach-aktivitaet.py /var/tmp/aw-vor /var/tmp/aw-nach)
abzug() { rm -rf $1; mkdir -p $1; cat /proc/interrupts > $1/irq; cat /proc/stat > $1/stat
	cat /sys/kernel/debug/wakeup_sources > $1/ws 2>/dev/null; cat /proc/uptime > $1/uptime
	for c in /sys/devices/system/cpu/cpu[0-9]*; do for z in $c/cpuidle/state*; do
		echo "${c##*/} ${z##*/} $(cat $z/name) $(cat $z/usage) $(cat $z/time)"; done; done > $1/idle
	for d in /sys/kernel/debug/gs101-cpupm/*; do [ -f $d ] && { echo "## $d"; cat $d; }; done > $1/cpupm 2>/dev/null
	for c in /sys/devices/system/cpu/cpufreq/policy*; do echo "${c##*/} $(cat $c/stats/time_in_state | tr '\n' ' ')"; done > $1/freq 2>/dev/null; }
python3 $O start >/dev/null; summe=0; abzug /var/tmp/aw-vor
for i in $(seq 1 $S); do summe=$((summe + $(cat $B/current_now))); sleep 1; done
abzug /var/tmp/aw-nach
echo "Akku Ø $(( -summe / S / 1000 )) mA (current_now, $S Proben), Spannung $(( $(cat $B/voltage_now) / 1000 )) mV" >> $L
python3 $O lies | grep -E "mW" | sed 's/(Summe 0x[0-9a-f]*)//; s/^/    /' >> $L
