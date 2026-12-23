#!/bin/sh
# Satz $1 mit USB nachgestellt ab, 60 s; Protokoll /var/tmp/odpm-ab.log
L=/var/tmp/odpm-ab.log; O=/home/user/kt/odpm.py
U=/sys/kernel/config/usb_gadget/g1/UDC; R=$(ls -d /sys/class/usb_role/*/ | head -1)role; N=$(cat $U)
usb_an() { [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; echo device > $R; sleep 1; echo "$N" > $U
	for w in $(seq 1 30); do [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; sleep 1; done
	echo "kein USB -> Neustart" >> $L; sync; echo b > /proc/sysrq-trigger; }
trap usb_an EXIT
echo "=== $(date +%T) Satz $1 USB ab, Display $(cat /sys/class/drm/card*-DSI-1/dpms)" >> $L
python3 $O satz $1 >/dev/null 2>&1
echo "" > $U; echo none > $R; sleep 10
python3 $O start >/dev/null 2>&1; sleep 60; python3 $O lies >> $L 2>&1
echo "hsi0 $(grep -E '^hsi0 ' /sys/kernel/debug/pm_genpd/pm_genpd_summary | tr -s ' ' | cut -d' ' -f2)" >> $L
