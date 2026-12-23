#!/bin/sh
# aoc-strom.sh [runden] [schlaf-s]: Bleibt der AoC nach einem Systemschlaf in einem teureren Zustand?
# Wach, Display aus, USB nachgestellt ab, Lader aus. Misst 30 s die AoC-Schienen (S9S_VDD_AOC, L2S_VDD_AOC_RET,
# L1M_ALIVE mit AoC-PLL) und Vergleichsschienen, dann je Runde ein deep-Schlaf von schlaf-s Sekunden (Vorgabe 60,
# RTC-Wecker über den Alltagsweg) und danach wieder 30 s wach messen. Anlass: S9S 15–16 mW nach 12 h Betrieb,
# ~3 mW nach frischem Start (2026-11-30). Als root per systemd-run. Protokoll /var/tmp/aoc-strom.log.
L=/var/tmp/aoc-strom.log; O=/home/user/kt/odpm.py; RUNDEN=${1:-2}; SCHLAF=${2:-60}
D=$(ls /sys/class/drm/card*-DSI-1/dpms | head -1)
U=/sys/kernel/config/usb_gadget/g1/UDC; R=$(ls -d /sys/class/usb_role/*/ | head -1)role; N=$(cat $U)
usb_an() { [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; echo device > $R; sleep 1; echo "$N" > $U
	for w in $(seq 1 30); do [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; sleep 1; done
	echo "kein USB -> Neustart" >> $L; sync; echo b > /proc/sysrq-trigger; }
ende() { python3 /var/tmp/lader.py an >/dev/null 2>&1; usb_an; echo "=== fertig $(date +%T)" >> $L; sync; }
trap ende EXIT
messen() {
	python3 $O start >/dev/null 2>&1; sleep 30
	echo "--- $1 ($(date +%T), seit Start $(cut -d' ' -f1 /proc/uptime) s, Display $(cat $D))" >> $L
	python3 $O lies 2>&1 | grep mW | sed 's/(Summe 0x[0-9a-f]*)//; s/^/    /' >> $L
}
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1) $RUNDEN Runden, Schlaf $SCHLAF s" >> $L
python3 /var/tmp/lader.py aus >/dev/null 2>&1
python3 $O setze m:L1,L2,L3,B9,L20 s:B9,L2,B6,B7,B3,L7,VC5 >> $L 2>&1
for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
echo "" > $U; echo none > $R; sleep 10
messen "wach vorher"
for r in $(seq 1 $RUNDEN); do
	rtcwake -m no -s $SCHLAF >/dev/null 2>&1; systemctl suspend; sleep 15
	echo "Runde $r: zuletzt $(journalctl -k -n 400 --no-pager 2>/dev/null | grep -o 'PM: suspend entry ([a-z0-9]*)' | tail -1)" >> $L
	messen "wach nach Schlaf $r"
done
