#!/bin/sh
# sicd-trocken.sh [Sekunden] ["Phasen"]: Abnahme des SICD-Trockenlaufs (Kernel ab r267, Schalter
# exynos_pmu.gs101_sicd_zaehlen). Je Phase wird gezählt und danach debugfs gs101-cpupm/time_in_state
# gesichert. Phasen (Vorgabe "usb ab"):
#   usb = USB-Datenverbindung bleibt (dwc3 beschäftigt, SICD muss gesperrt bleiben)
#   ab  = Kabel ab nachgestellt (Gadget gelöst, Rolle none wie kabel-sim.sh) – SICD sollte möglich sein,
#         solange Display aus und der WLAN-Bus ruhend ist
# Nur zählen, kein Hinweis an die Firmware. Als root per systemd-run (SSH über USB ist in Phase „ab“
# weg); am Ende USB wieder an, Schalter wie vorgefunden. Protokoll /var/tmp/sicd-trocken.log
L=/var/tmp/sicd-trocken.log; S=${1:-120}; PH=${2:-usb ab}
P=/sys/module/exynos_pmu/parameters; D=/sys/kernel/debug/gs101-cpupm/time_in_state
U=/sys/kernel/config/usb_gadget/g1/UDC; R=$(ls -d /sys/class/usb_role/*/ | head -1)role; N=$(cat $U)
Z0=$(cat $P/gs101_sicd_zaehlen)
usb_an() {
	[ "$(cat /sys/class/udc/*/state)" = configured ] && return 0
	echo device > $R; sleep 1; echo "$N" > $U
	for w in $(seq 1 30); do [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; sleep 1; done
	echo on > /sys/bus/platform/devices/11110000.usb/power/control
	echo on > "/sys/bus/platform/devices/soc@0:usb@11110000/power/control"; sleep 10
	[ "$(cat /sys/class/udc/*/state)" = configured ] || { echo "kein USB -> Neustart" >> $L; sync; echo b > /proc/sysrq-trigger; }
}
ende() { echo "$Z0" > $P/gs101_sicd_zaehlen; usb_an; echo "=== fertig $(date +%T)" >> $L; sync; }
trap ende EXIT
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1) je $S s: $PH, Display $(cat /sys/class/drm/card*-DSI-1/dpms)" >> $L
sleep 5
for ph in $PH; do
	echo 0 > $P/gs101_sicd_zaehlen; echo 1 > $P/gs101_sicd_zaehlen	# Zählung neu beginnen
	[ $ph = ab ] && { echo "" > $U; echo none > $R; }
	sleep $S
	echo "--- Phase $ph ($(date +%T), WLAN-Bus $(cat /sys/bus/pci/devices/0000:01:00.0/power/runtime_status 2>/dev/null), hsi0 $(grep -E '^hsi0 ' /sys/kernel/debug/pm_genpd/pm_genpd_summary | tr -s ' ' | cut -d' ' -f2))" >> $L
	cat $D >> $L
	[ $ph = ab ] && usb_an
done
