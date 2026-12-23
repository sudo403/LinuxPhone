#!/bin/sh
# l2m-mif.sh [Sekunden] [Runden] [Satz]: DRAM-Schienen (L2M_ALIVE u. a.) im wachen Leerlauf, Display aus,
# Speichertakt frei (Leerlauf 421 MHz) gegen fest auf der höchsten Stufe (gs101_mif hoch=0 ⇒ jede Last ≥ 0 %).
# Frage (S.2.3, 2026-12-02): L2M liegt unter Linux ≈ 15 mW über dem Bootloader-Wert, der Bootloader läuft mit
# höherem Speichertakt. USB wird nachgestellt abgezogen (wie sicd-strom.sh), am Ende wieder an, Schwelle zurück.
# Als root per systemd-run. Protokoll /var/tmp/l2m-mif.log
L=/var/tmp/l2m-mif.log; O=/home/user/kt/odpm.py; S=${1:-60}; RUNDEN=${2:-2}
SATZ=${3:-"m:L2,B1,B5,L15 s:B4,B5,B10,B7"}
P=/sys/module/gs101_mif/parameters; T=/sys/class/thermal/thermal_zone1/temp
U=/sys/kernel/config/usb_gadget/g1/UDC; R=$(ls -d /sys/class/usb_role/*/ | head -1)role; N=$(cat $U)
usb_an() {
	[ "$(cat /sys/class/udc/*/state)" = configured ] && return 0
	echo device > $R; sleep 1; echo "$N" > $U
	for w in $(seq 1 30); do [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; sleep 1; done
	echo on > /sys/bus/platform/devices/11110000.usb/power/control
	echo on > "/sys/bus/platform/devices/soc@0:usb@11110000/power/control"; sleep 10
	[ "$(cat /sys/class/udc/*/state)" = configured ] || { echo "kein USB -> Neustart" >> $L; sync; echo b > /proc/sysrq-trigger; }
}
HOCH0=$(cat $P/hoch)
ende() { echo $HOCH0 > $P/hoch; usb_an; echo "=== fertig $(date +%T), hoch zurück auf $(cat $P/hoch)" >> $L; sync; }
trap ende EXIT
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1) je $S s, $RUNDEN Runden, Satz $SATZ, Display $(cat /sys/class/drm/card*-DSI-1/dpms)" >> $L
python3 $O setze $SATZ >> $L 2>&1
echo "" > $U; echo none > $R; sleep 10
for r in $(seq 1 $RUNDEN); do
	for m in frei hoch; do
		if [ $m = hoch ]; then echo 0 > $P/hoch; else echo $HOCH0 > $P/hoch; fi
		# kurzer Anstoß, damit die Regelschleife neu abtastet (cpufreq-Wechsel)
		dd if=/dev/zero of=/dev/null bs=1M count=200 2>/dev/null
		sleep 5; python3 $O start > /dev/null 2>&1; z0=$(cat $P/zahl_setzen); sleep $S
		echo "--- Runde $r, $m ($(date +%T), $(cat $P/stand), Wechsel $(($(cat $P/zahl_setzen) - z0)), BIG $(($(cat $T) / 1000)) °C)" >> $L
		python3 $O lies >> $L 2>&1
	done
done
