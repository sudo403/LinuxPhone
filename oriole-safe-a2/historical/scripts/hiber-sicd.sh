#!/bin/sh
# hiber-sicd.sh: Hibernation Schritt 6 – SICD bei Display an. USB nachgestellt ab (Rolle none, HSI0 aus), Lader aus,
# je 40 s Display an mit hibernation=1 und =0 (pd_keep 0): SICD-Eintritte, idle-ip-Sperren, ODPM-Satz 0.
L=/var/tmp/hiber-sicd.log; O=/home/user/kt/odpm.py; PM=/sys/module/gs101_drm/parameters; T=/sys/kernel/debug/gs101-cpupm/time_in_state
D=$(ls /sys/class/drm/card*-DSI-1/dpms | head -1)
U=/sys/kernel/config/usb_gadget/g1/UDC; R=$(ls -d /sys/class/usb_role/*/ | head -1)role; N=$(cat $U)
usb_an() { [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; echo device > $R; sleep 1; echo "$N" > $U
	for w in $(seq 1 30); do [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; sleep 1; done
	echo "kein USB -> Neustart" >> $L; sync; echo b > /proc/sysrq-trigger; }
ende() { echo 0 > $PM/hibernation; python3 /var/tmp/lader.py an >/dev/null 2>&1; usb_an; echo "=== fertig $(date +%T)" >> $L; sync; }
trap ende EXIT
taste() { python3 /home/user/kt/power-taste.py >/dev/null 2>&1; }
sicd() { awk "/^sicd \\(/{for(i=1;i<=NF;i++) if(\$i ~ /^(eintritte|idle_ip|kern_wach|versuche)/) printf \"%s%s \", \$i, \$(i+1)}" $T; }
echo "=== $(date +%T) $(uname -v | cut -d" " -f1)" > $L
python3 /var/tmp/lader.py aus >/dev/null 2>&1; python3 $O satz 0 >/dev/null 2>&1
for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
echo "" > $U; echo none > $R; sleep 5
for h in 1 0; do
	echo 0 > $PM/hibernation; grep -q On $D && { taste; sleep 3; }; taste; sleep 2; echo $h > $PM/hibernation; sleep 4
	s0=$(sicd); python3 $O start >/dev/null 2>&1; sleep 40
	echo "--- hibernation $h, dpms $(cat $D), $(grep -E "^Zustand" /sys/kernel/debug/gs101-drm/hibernation | tr -s " ")" >> $L
	echo "  SICD vorher: $s0" >> $L; echo "  SICD nachher: $(sicd)" >> $L
	grep -E "jetzt beschäftigt" $T | sed "s/^/  /" >> $L
	python3 $O lies 2>&1 | grep -E "Summe der" >> $L
done
