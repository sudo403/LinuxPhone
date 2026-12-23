#!/bin/sh
# display-strom.sh ["helligkeiten"] [s]: Akkustrom bei eingeschaltetem, ruhendem Display (Wachstrom mit Display an)
# gegen Androids Modell (power_profile: cpu.idle 28,6 mA + screen.on 98 mA bei kleinster Helligkeit, screen.full
# +470 mA bei größter). Als root per systemd-run nach dem Abmelden (sshd-Sperre egal, aber USB wird gelöst).
# USB nachgestellt ab (Gadget gelöst, Rolle none → HSI0 aus), Lader aus; je Helligkeit (Vorgabe "10 400 2047") und
# hibernation 1/0 (pd_keep 0) s Sekunden (Vorgabe 35) Display an, current_now 1×/s (die ersten 5 s verworfen).
# Danach Helligkeit, Schalter, Lader und USB zurück. Protokoll /var/tmp/display-strom.log.
L=/var/tmp/display-strom.log; PM=/sys/module/gs101_drm/parameters; B=/sys/class/backlight/s6e3fc3/brightness
D=$(ls /sys/class/drm/card*-DSI-1/dpms | head -1); C=/sys/class/power_supply/max170xx_battery/current_now
HELL=${1:-"10 400 2047"}; S=${2:-35}; B0=$(cat $B)
U=/sys/kernel/config/usb_gadget/g1/UDC; R=$(ls -d /sys/class/usb_role/*/ | head -1)role; N=$(cat $U)
usb_an() { [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; echo device > $R; sleep 1; echo "$N" > $U
	for w in $(seq 1 30); do [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; sleep 1; done
	echo "kein USB -> Neustart" >> $L; sync; echo b > /proc/sysrq-trigger; }
ende() { echo 0 > $PM/hibernation; echo $B0 > $B; python3 /var/tmp/lader.py an >/dev/null 2>&1; usb_an
	echo "=== fertig $(date +%T)" >> $L; sync; }
trap ende EXIT
taste() { python3 /home/user/kt/power-taste.py >/dev/null 2>&1; }
strom() { python3 -c "
import time, statistics
w = []
for i in range($S):
	if i >= 5: w.append(-int(open('$C').read()) / 1000)
	time.sleep(1)
print(f'{statistics.mean(w):6.1f} mA (±{statistics.pstdev(w):4.1f}, n={len(w)})')"; }
echo "=== $(date +%T) $(uname -v | cut -d" " -f1) Helligkeiten $HELL, je ${S} s, Helligkeit vorher $B0" > $L
python3 /var/tmp/lader.py aus >/dev/null 2>&1
for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
echo "" > $U; echo none > $R; sleep 5
# Der Sperrbildschirm schaltet das Display ~85 s nach dem Einschalten ab: vor jedem Abschnitt aus und wieder an
# (setzt die Leerlaufzeit zurück), Abschnitte unter 60 s; zwei Runden, Schalter im Wechsel.
for runde in 1 2; do for b in $HELL; do
	for h in 0 1; do
		echo 0 > $PM/hibernation; grep -q On $D && { taste; sleep 3; }; taste; sleep 3
		echo $b > $B; echo $h > $PM/hibernation; sleep 3
		e0=$(awk '/^Eintritte/{print $2}' /sys/kernel/debug/gs101-drm/hibernation)
		w=$(strom)
		e1=$(awk '/^Eintritte/{print $2}' /sys/kernel/debug/gs101-drm/hibernation)
		echo "Runde $runde, Helligkeit $b, hibernation $h: $w, dpms $(cat $D), Hibernation-Eintritte +$((e1 - e0))" >> $L
	done
done; done
