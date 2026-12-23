#!/bin/sh
# odpm-wach-alle.sh ["sätze"] [s]: vollständige Schienenbilanz im wachen Leerlauf (Display aus) gegen den Akkustrom.
# USB nachgestellt ab (Gadget gelöst, Rolle none → HSI0 aus), Lader aus; je vordefiniertem odpm-Satz (Vorgabe
# "0 1 2 3 4 5", alle Bucks und LDOs beider PMICs) s Sekunden (Vorgabe 40), daneben current_now 1×/s.
# Als root per systemd-run. Am Ende Lader und USB zurück. Protokoll /var/tmp/odpm-wach-alle.log.
L=/var/tmp/odpm-wach-alle.log; O=/home/user/kt/odpm.py; SAETZE=${1:-"0 1 2 3 4 5"}; S=${2:-40}
C=/sys/class/power_supply/max170xx_battery/current_now; D=$(ls /sys/class/drm/card*-DSI-1/dpms | head -1)
U=/sys/kernel/config/usb_gadget/g1/UDC; R=$(ls -d /sys/class/usb_role/*/ | head -1)role; N=$(cat $U)
usb_an() { [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; echo device > $R; sleep 1; echo "$N" > $U
	for w in $(seq 1 30); do [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; sleep 1; done
	echo "kein USB -> Neustart" >> $L; sync; echo b > /proc/sysrq-trigger; }
ende() { python3 /var/tmp/lader.py an >/dev/null 2>&1; usb_an; echo "=== fertig $(date +%T)" >> $L; sync; }
trap ende EXIT
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1) Sätze $SAETZE, je $S s, Display $(cat $D)" > $L
grep -q On $D && { echo "Display an – Abbruch" >> $L; exit 1; }
python3 /var/tmp/lader.py aus >/dev/null 2>&1
for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
echo "" > $U; echo none > $R; sleep 10
for s in $SAETZE; do
	python3 $O satz $s 2>&1 | head -1 >> $L
	python3 $O start >/dev/null 2>&1
	strom=$(python3 -c "
import time, statistics
w = []
for i in range($S):
	w.append(-int(open('$C').read()) / 1000); time.sleep(1)
print(f'{statistics.mean(w):6.1f} mA (±{statistics.pstdev(w):4.1f})')")
	echo "--- Satz $s ($(date +%T)), Akku $strom, Display $(cat $D)" >> $L
	python3 $O lies 2>&1 | grep mW | sed 's/(Summe 0x[0-9a-f]*)//; s/^/    /' >> $L
done
