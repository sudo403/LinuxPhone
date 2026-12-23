#!/bin/sh
# sicd-strom.sh [Sekunden] [Runden] [Satz]: Leistung im Wachzustand mit Display aus, SICD+CPD im Betrieb an gegen aus
# (Kernel mit exynos_pmu.gs101_sicd_betrieb, ab r271), gemessen mit den PMIC-Leistungsmessern (tools/odpm/odpm.py,
# Vorgabe Satz 0 = Bucks: CPU-Cluster, INT, MIF …; oder eigene Belegung "m:… s:…"). Je Runde erst „an“, dann „aus“, je [Sekunden] (Vorgabe 120).
# USB wird nachgestellt abgezogen (HSI0 aus, wie Kabel ab), am Ende wieder an, Schalter aus. Als root per systemd-run.
# Protokoll /var/tmp/sicd-strom.log
L=/var/tmp/sicd-strom.log; O=/home/user/kt/odpm.py; S=${1:-120}; RUNDEN=${2:-2}; SATZ=${3:-0}
P=/sys/module/exynos_pmu/parameters; D=/sys/kernel/debug/gs101-cpupm/time_in_state
U=/sys/kernel/config/usb_gadget/g1/UDC; R=$(ls -d /sys/class/usb_role/*/ | head -1)role; N=$(cat $U)
usb_an() {
	[ "$(cat /sys/class/udc/*/state)" = configured ] && return 0
	echo device > $R; sleep 1; echo "$N" > $U
	for w in $(seq 1 30); do [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; sleep 1; done
	echo on > /sys/bus/platform/devices/11110000.usb/power/control
	echo on > "/sys/bus/platform/devices/soc@0:usb@11110000/power/control"; sleep 10
	[ "$(cat /sys/class/udc/*/state)" = configured ] || { echo "kein USB -> Neustart" >> $L; sync; echo b > /proc/sysrq-trigger; }
}
schalter() {	# an: CPD zuerst (SICD verlangt cpd_betrieb=6), aus: SICD zuerst
	if [ "$1" = an ]; then echo 6 > $P/gs101_cpd_betrieb && echo 1 > $P/gs101_sicd_betrieb
	else echo 0 > $P/gs101_sicd_betrieb; echo 0 > $P/gs101_cpd_betrieb; fi
}
# Ausgangsstand merken (ab Gerät r36 sind SICD/CPD im Betrieb Vorgabe) und am Ende wiederherstellen
SICD0=$(cat $P/gs101_sicd_betrieb); CPD0=$(cat $P/gs101_cpd_betrieb)
ende() { schalter aus; echo $CPD0 > $P/gs101_cpd_betrieb; echo $SICD0 > $P/gs101_sicd_betrieb; usb_an
	echo "=== fertig $(date +%T), SICD/CPD zurück auf $(cat $P/gs101_sicd_betrieb)/$(cat $P/gs101_cpd_betrieb)" >> $L; sync; }
trap ende EXIT
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1) je $S s, $RUNDEN Runden, Satz $SATZ, Display $(cat /sys/class/drm/card*-DSI-1/dpms)" >> $L
# Satz: Nummer aus odpm.py saetze oder eigene Belegung "m:B4,L12,… s:B3,…" (Leerzeichen trennt die PMICs)
case "$SATZ" in *:*) python3 $O setze $SATZ >> $L 2>&1 ;; *) python3 $O satz $SATZ >> $L 2>&1 ;; esac
echo "" > $U; echo none > $R; sleep 10
for r in $(seq 1 $RUNDEN); do
	for m in an aus; do
		schalter $m || { echo "Schalter $m abgelehnt" >> $L; exit 1; }
		sleep 5; python3 $O start > /dev/null 2>&1; sleep $S
		echo "--- Runde $r, $m ($(date +%T), WLAN-Bus $(grep Zustand /sys/kernel/debug/pcie-gs101/wlan | tr -s ' ' | cut -d' ' -f2))" >> $L
		python3 $O lies >> $L 2>&1
		grep -E "^(cpd_cl|sicd) " $D >> $L
	done
done
