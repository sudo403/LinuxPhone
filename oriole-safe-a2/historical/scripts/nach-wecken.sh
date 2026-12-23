#!/bin/sh
# nach-wecken.sh [Zyklen] [Schlaf-s] [Nachlauf-s]: Was arbeitet nach dem Aufwachen, und wie lange?
# (S.2.3, Wachzeit des Einschlafdienstes gegen Androids Wakelock-Takt.) Je Zyklus: RTC-Wecker, systemctl suspend
# (Vorgabe deep), danach [Nachlauf-s] lang alle 0,5 s die CPU-Auslastung aller Kerne (aus /proc/stat) und die gerade
# aktiven Kernel-Weckquellen. Am Ende das Journal der Nachlaufzeiten (ohne Kernel). USB nachgestellt ab, Lader aus.
# Als root per systemd-run. Protokoll /var/tmp/nach-wecken.log; am Ende Lader an, USB an.
L=/var/tmp/nach-wecken.log; Z=${1:-5}; S=${2:-30}; N=${3:-20}
U=/sys/kernel/config/usb_gadget/g1/UDC; R=$(ls -d /sys/class/usb_role/*/ | head -1)role; UDC=$(cat $U)
W=/sys/kernel/debug/wakeup_sources
usb_an() { [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; echo device > $R; sleep 1; echo "$UDC" > $U
	for w in $(seq 1 30); do [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; sleep 1; done
	echo "kein USB -> Neustart" >> $L; sync; echo b > /proc/sysrq-trigger; }
ende() { python3 /var/tmp/lader.py an >> $L 2>&1; usb_an; echo "=== fertig $(date +%T)" >> $L; sync; }
trap ende EXIT
busy() { awk '/^cpu /{print $2+$3+$4+$7+$8, $5+$6}' /proc/stat; }
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1) $Z Zyklen, Schlaf $S s, Nachlauf $N s, Display $(cat /sys/class/drm/card*-DSI-1/dpms)" >> $L
python3 /var/tmp/lader.py aus >> $L 2>&1
for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
echo "" > $U; echo none > $R; sleep 15
for z in $(seq 1 $Z); do
	rtcwake -m no -s $S > /dev/null 2>&1; systemctl suspend
	# warten, bis der Schlaf wirklich begann und vorbei ist (Marke des Sleep-Hooks)
	for w in $(seq 1 $((S + 30))); do [ -e /run/oriole-schlaeft ] && break; sleep 0.5; done
	while [ -e /run/oriole-schlaeft ]; do sleep 0.2; done
	t0=$(date +%s.%N); jt=$(date '+%F %T'); echo "--- Zyklus $z, wach ab $(date +%T.%N | cut -c1-12)" >> $L
	set -- $(busy); b0=$1; i0=$2; zeile=""
	for i in $(seq 1 $((N * 2))); do
		sleep 0.5; set -- $(busy); db=$(($1 - b0)); di=$(($2 - i0)); b0=$1; i0=$2
		p=0; [ $((db + di)) -gt 0 ] && p=$((100 * db / (db + di)))
		a=$(awk 'NR>1 && $6 > 0 {printf "%s ", $1}' $W 2>/dev/null)
		zeile="$zeile $p"; [ -n "$a" ] && echo "  +$(awk -v a="$(date +%s.%N)" -v b="$t0" 'BEGIN{printf "%.1f", a-b}') s aktiv: $a" >> $L
	done
	echo "  Last je 0,5 s (%):$zeile" >> $L
	journalctl --since "$jt" --no-pager -o short-monotonic | grep -v " kernel: " | grep -vE "nach-wecken|sudo|systemd-sleep|oriole-s2idle" | head -25 | sed 's/^/  j /' >> $L
	sync
done
