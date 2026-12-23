#!/bin/sh
# l2m-deep.sh [Sekunden] [Satz]: DRAM-Schiene L2M_ALIVE (u. a.) im wachen Leerlauf, Display aus, vor und nach
# einem deep-Schlafzyklus (RTC-Wecken nach 30 s). Frage (S.2.3, 2026-12-02): L2M liegt unter Linux bei 37–40 mW,
# im Bootloader bei ≈ 25 und lag am 30.11. unter Linux einmal bei 22,5 mW – richtet der BL2-Warmstart nach deep
# den DRAM-Controller anders ein als der Kaltstart (BL2 + ABL)?
# USB wird nachgestellt abgezogen (wie sicd-strom.sh; der Schlaf entspricht dem Alltagsweg am Kabel), am Ende
# wieder an. Als root per systemd-run (ohne offene SSH-Sitzung, sonst sperrt sshd den Schlaf).
# Protokoll /var/tmp/l2m-deep.log
L=/var/tmp/l2m-deep.log; O=/home/user/kt/odpm.py; S=${1:-60}
SATZ=${2:-"m:L2,B1,L15,L1 s:B4,B5,B10,B7"}
U=/sys/kernel/config/usb_gadget/g1/UDC; R=$(ls -d /sys/class/usb_role/*/ | head -1)role; N=$(cat $U)
usb_an() {
	[ "$(cat /sys/class/udc/*/state)" = configured ] && return 0
	echo device > $R; sleep 1; echo "$N" > $U
	for w in $(seq 1 30); do [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; sleep 1; done
	echo on > /sys/bus/platform/devices/11110000.usb/power/control
	echo on > "/sys/bus/platform/devices/soc@0:usb@11110000/power/control"; sleep 10
	[ "$(cat /sys/class/udc/*/state)" = configured ] || { echo "kein USB -> Neustart" >> $L; sync; echo b > /proc/sysrq-trigger; }
}
ende() { usb_an; echo "=== fertig $(date +%T)" >> $L; sync; }
trap ende EXIT
messen() {
	sleep 5; python3 $O start > /dev/null 2>&1; sleep $S
	echo "--- $1 ($(date +%T), BIG $(($(cat /sys/class/thermal/thermal_zone1/temp) / 1000)) °C)" >> $L
	python3 $O lies >> $L 2>&1
}
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1) je $S s, Satz $SATZ, Display $(cat /sys/class/drm/card*-DSI-1/dpms), Schlaf seit Start: $(cat /sys/power/suspend_stats/success)" >> $L
python3 $O setze $SATZ >> $L 2>&1
echo "" > $U; echo none > $R; sleep 10
messen "vor dem Schlaf"
s0=$(cat /sys/power/suspend_stats/success)
# -i: die Sitzung, die das Skript gestartet hat, bleibt nach dem USB-Abzug als sshd-Sperre hängen
rtcwake -m no -s 30 > /dev/null; systemctl suspend -i
for w in $(seq 1 120); do [ "$(cat /sys/power/suspend_stats/success)" != "$s0" ] && break; sleep 1; done
sleep 10
echo "Schlaf: erfolgreich $s0 -> $(cat /sys/power/suspend_stats/success), $(cat /sys/power/mem_sleep), $(dmesg | grep -c 'PM: suspend exit') Austritte" >> $L
messen "nach dem Schlaf 1"
messen "nach dem Schlaf 2"
