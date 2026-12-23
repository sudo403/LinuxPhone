#!/bin/sh
# l3m-csis-an.sh [s]: L3M/L4M mit CSIS-Domäne aus (Ruhe) gegen an (Runtime-PM des CSIS-Geräts auf "on", kein Stream).
# Hypothese: Bei abgeschalteter CSIS-Domäne liegen die Steuersignale der CSI-PHYs (aus SYSREG_CSIS) auf
# Klemmwerten, ihr Analogteil an L3M/L4M bleibt versorgt. Im Fastboot-Modus zieht L3M ≈ 30 statt 123 mW.
# Als root, Display aus. Am Ende wieder "auto". Protokoll /var/tmp/l3m-csis-an.log.
O=/home/user/kt/odpm.py; L=/var/tmp/l3m-csis-an.log; T=${1:-20}; C=/sys/bus/platform/devices/1a440000.csis/power/control
messen() { python3 $O start >/dev/null; sleep $T
	echo "--- $1 (csis $(grep -E '^csis ' /sys/kernel/debug/pm_genpd/pm_genpd_summary | awk '{print $2}'))" >> $L
	python3 $O lies 2>&1 | grep -E "L3M|L4M|S9M|S7S|INT|S1S" | sed 's/(Summe 0x[0-9a-f]*)//; s/^/    /' >> $L; }
trap 'echo auto > $C' EXIT
echo "=== $(date '+%F %T') je $T s" > $L
python3 $O setze m:L3,L4,B9,L6,B1,B5,B4,B8 s:B7,B6,B3,B9,L2,BA,B1,B10 > /dev/null
messen "CSIS aus"
echo on > $C; sleep 2; messen "CSIS an (ohne Stream)"
echo auto > $C; sleep 3; messen "CSIS wieder aus"
cat $L
