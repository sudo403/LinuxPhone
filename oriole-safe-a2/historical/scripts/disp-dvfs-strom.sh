#!/bin/sh
# disp-dvfs-strom.sh ["khz-liste"] [s]: Nutzen der DISP-DVFS-Stufe bei eingeschaltetem, ruhendem Display (Hibernation
# aus). Android fordert die Stufe per BTS aus der Pixelrate an (exynos_drm_bts.c: 1080×2400×60×1,16/ppc ≈ 90 MHz),
# der Port lässt die Bootloader-Stufe 400 MHz stehen. Als root per systemd-run; USB nachgestellt ab, Lader aus.
# Je Stufe (Vorgabe "400000 200000", zwei Runden im Wechsel) s Sekunden (Vorgabe 35): current_now 1×/s und ODPM
# (INT, MIF …). Stufe über das Diagnosemodul ~/kt/dvfsrate.ko (Weg über die ACPM-Firmware). Am Ende 400 MHz zurück.
# Protokoll /var/tmp/disp-dvfs-strom.log.
L=/var/tmp/disp-dvfs-strom.log; O=/home/user/kt/odpm.py; K=/home/user/kt/dvfsrate.ko
D=$(ls /sys/class/drm/card*-DSI-1/dpms | head -1); C=/sys/class/power_supply/max170xx_battery/current_now
PM=/sys/module/gs101_drm/parameters; STUFEN=${1:-"400000 200000"}; S=${2:-35}
U=/sys/kernel/config/usb_gadget/g1/UDC; R=$(ls -d /sys/class/usb_role/*/ | head -1)role; N=$(cat $U)
usb_an() { [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; echo device > $R; sleep 1; echo "$N" > $U
	for w in $(seq 1 30); do [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; sleep 1; done
	echo "kein USB -> Neustart" >> $L; sync; echo b > /proc/sysrq-trigger; }
disp() { insmod $K id=12 khz=$1 2>/dev/null; dmesg | grep "dvfsrate: disp" | tail -1 | sed 's/^\[[^]]*\] //'; }
ende() { disp 400000 >> $L; python3 /var/tmp/lader.py an >/dev/null 2>&1; usb_an; echo "=== fertig $(date +%T)" >> $L; sync; }
trap ende EXIT
taste() { python3 /home/user/kt/power-taste.py >/dev/null 2>&1; }
strom() { python3 -c "
import time, statistics
w = []
for i in range($S):
	if i >= 5: w.append(-int(open('$C').read()) / 1000)
	time.sleep(1)
print(f'{statistics.mean(w):6.1f} mA (±{statistics.pstdev(w):4.1f}, n={len(w)})')"; }
echo "=== $(date +%T) $(uname -v | cut -d" " -f1) Stufen $STUFEN, je ${S} s, hibernation $(cat $PM/hibernation)" > $L
python3 $O setze m:B5,B7,B1,B9,L3,L4 s:B7,B6 >> $L 2>&1
python3 /var/tmp/lader.py aus >/dev/null 2>&1
for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
echo "" > $U; echo none > $R; sleep 5
for runde in 1 2; do for k in $STUFEN; do
	grep -q On $D && { taste; sleep 3; }; taste; sleep 3	# aus/an: Leerlaufzeit des Sperrbildschirms neu
	echo "Runde $runde: $(disp $k)" >> $L; sleep 2
	t0=$(awk '/^timeouts/{print $2}' /sys/kernel/debug/gs101-drm/decon)
	python3 $O start >/dev/null 2>&1; w=$(strom)
	echo "  $w, dpms $(cat $D), DECON-timeouts +$(( $(awk '/^timeouts/{print $2}' /sys/kernel/debug/gs101-drm/decon) - t0 ))" >> $L
	python3 $O lies 2>&1 | grep -E "mW" | sed 's/(Summe 0x[0-9a-f]*)//; s/^/    /' >> $L
done; done
