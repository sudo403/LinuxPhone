#!/bin/sh
# sicd-echt.sh <teil> [Sekunden]: Abnahme SICD im Betrieb (Vorarbeitszweig vorarbeit-sicd, nur im RAM mit
# Rettungsmarke). Als root per systemd-run. Protokoll /var/tmp/sicd-echt.log
#   notify  – Schritt 7: 100 × debugfs sicd_notify 1/0 im Abstand 50 ms (Bluetooth sollte verbunden sein);
#             danach btmon/dmesg auf Fehler prüfen. Ohne SICD, ohne USB-Trennung.
#   nscode  – Schritt 4: Abbruch-Merker prüfen (gs101_nscode_probe=1), Kernzustände im Log.
#   echt    – Schritt 9: CPD beide Cluster + SICD wirklich, Display aus, Kabel ab nachgestellt, [Sekunden]
#             (Vorgabe 60) lang; daneben Timer-Probe (sleep 0.5 mit Zeitstempeln, Abweichung > 50 ms
#             wird gezählt). Bluetooth vorher aus, falls Schritt 7 nicht abgenommen ist. Am Ende alles aus.
L=/var/tmp/sicd-echt.log; P=/sys/module/exynos_pmu/parameters; D=/sys/kernel/debug/gs101-cpupm
U=/sys/kernel/config/usb_gadget/g1/UDC; R=$(ls -d /sys/class/usb_role/*/ | head -1)role; N=$(cat $U)
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1) Teil $1" >> $L
usb_an() {
	[ "$(cat /sys/class/udc/*/state)" = configured ] && return 0
	echo device > $R; sleep 1; echo "$N" > $U
	for w in $(seq 1 30); do [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; sleep 1; done
	echo on > /sys/bus/platform/devices/11110000.usb/power/control
	echo on > "/sys/bus/platform/devices/soc@0:usb@11110000/power/control"; sleep 10
	[ "$(cat /sys/class/udc/*/state)" = configured ] || { echo "kein USB -> Neustart" >> $L; sync; echo b > /proc/sysrq-trigger; }
}
case "$1" in
notify)
	f=0
	for i in $(seq 1 100); do
		echo 1 > $D/sicd_notify || f=$((f+1)); sleep 0.05
		echo 0 > $D/sicd_notify || f=$((f+1)); sleep 0.05
	done
	echo "Fehler beim Schreiben: $f" >> $L
	dmesg | grep -iE "RTS-Steuerung|hci|bluetooth|uart|scheduling while atomic|BUG" | tail -10 >> $L
	;;
nscode)
	echo 1 > $P/gs101_nscode_probe 2>> $L; echo "nscode genutzt: $(cat $P/gs101_nscode_probe)" >> $L
	dmesg | grep -E "nscode|Abbruch-Merker" | tail -10 >> $L
	;;
echt)
	S=${2:-60}
	aus() { echo 0 > $P/gs101_sicd_betrieb; echo 0 > $P/gs101_cpd_betrieb; usb_an
		cat $D/time_in_state >> $L; echo "=== fertig $(date +%T)" >> $L; sync; }
	trap aus EXIT
	echo 6 > $P/gs101_cpd_betrieb && echo 1 > $P/gs101_sicd_betrieb || { echo "Schalter abgelehnt" >> $L; exit 1; }
	sleep 3; echo "" > $U; echo none > $R
	n=0; z=0; t0=$(date +%s%N)
	while [ $n -lt $((S * 2)) ]; do
		sleep 0.5; t1=$(date +%s%N); d=$(( (t1 - t0) / 1000000 - 500 )); t0=$t1
		[ $d -gt 50 ] && z=$((z+1)); n=$((n+1))
	done
	echo "Timer-Probe: $n × 0,5 s, davon $z mehr als 50 ms zu spät" >> $L
	;;
*) echo "Teil fehlt (notify|nscode|echt)" >> $L; exit 1 ;;
esac
