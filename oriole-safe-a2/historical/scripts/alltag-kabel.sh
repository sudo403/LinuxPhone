#!/bin/sh
# alltag-kabel.sh "<modi>" [s] [ab]: Alltagsweg (Dienst oriole-suspend, Display aus, WLAN an) am Kabel mit
# abgeschaltetem Lader, je Modus (deep|s2idle) <s> Sekunden. Misst Strom (Coulomb-Zähler), Zahl und Dauer der
# Schlafphasen, gescheiterte Versuche, Weckgründe. Start als root per systemd-run, danach abmelden (SSH sperrt
# den Schlaf). Das Ende jeder Phase kommt über einen Zeitgeber mit WakeSystem (RTC). Ergebnis: /var/tmp/alltag-kabel.log
# "ab" = Kabel abgezogen nachgestellt wie kabel-sim.sh/hsi0-strom.sh (Gadget gelöst, Rolle none -> HSI0 und die
# USB-Schienen aus) für die ganze Laufzeit; SSH über USB ist dann weg, erst am Ende wird USB wieder verbunden.
# Ein Notfall-Zeitgeber (Laufzeit + 10 min) verbindet USB wieder, falls das Ende ausbleibt.
# Jeder Aufruf (Einrichtung, Ende je Modus, Notfall) läuft unter einer logind-Schlafsperre: der Einschlafdienst
# schläft sonst schon während der sleep-Schritte ein, und sleep steht im Schlaf (CLOCK_MONOTONIC) – am 30.11.
# rutschte der Messbeginn so um fast 3 h, und der Notfall-Zeitgeber verband USB mitten in der Messung wieder.
# Ein WakeSystem-Zeitgeber startet seinen Dienst, während logind den Schlafvorgang noch abschließt; eine Sperre
# lehnt logind dann ab („operation … is already running“). Bis 2026-12-02 brach das Skript daran ab: kein Ende,
# kein Notfall, USB blieb 11 Tage aus. Deshalb bis zu 60 s warten, bis logind eine Sperre annimmt.
if [ -z "$ALLTAG_SPERRE" ]; then
	for w in $(seq 1 60); do systemd-inhibit --what=sleep --mode=block --who=alltag-kabel --why=Probe true 2>/dev/null && break; sleep 1; done
fi
[ -z "$ALLTAG_SPERRE" ] && ALLTAG_SPERRE=1 exec systemd-inhibit --what=sleep --mode=block --who=alltag-kabel \
	--why="Einrichtung/Auswertung" sh "$0" "$@"
L=/var/tmp/alltag-kabel.log; K=/etc/oriole-suspend.conf; B=/sys/class/power_supply/max170xx_battery
Z=/run/alltag-kabel; D=/run/systemd/sleep.conf.d/99-deep-test.conf; P=/sys/module/exynos_pmu/parameters/gs101_deep
U=/sys/kernel/config/usb_gadget/g1/UDC; R=$(ls -d /sys/class/usb_role/*/ | head -1)role
usb_an() {	# Rolle device, Gadget binden, bis zu 30 s auf "configured" warten; sonst Notschalter, notfalls Neustart
	echo device > $R; sleep 1; echo "$(cat /run/alltag-udc)" > $U
	for w in $(seq 1 30); do [ "$(cat /sys/class/udc/*/state)" = configured ] && { echo "USB wieder an nach ${w} s" >> $L; return 0; }; sleep 1; done
	echo on > /sys/bus/platform/devices/11110000.usb/power/control; echo on > "/sys/bus/platform/devices/soc@0:usb@11110000/power/control"; sleep 10
	[ "$(cat /sys/class/udc/*/state)" = configured ] && { echo "USB erst mit Notschalter wieder an" >> $L; return 0; }
	echo "kein USB -> Neustart $(date +%T)" >> $L; sync; echo b > /proc/sysrq-trigger
}
[ "$1" = usb-notfall ] && { L=/var/tmp/alltag-kabel.log; [ "$(cat /sys/class/udc/*/state)" = configured ] || { echo "Notfall-Zeitgeber $(date +%T)" >> $L; usb_an; }; exit 0; }
ws() { awk -v n="$1" '$1==n{print $2}' /sys/kernel/debug/wakeup_sources; }
stand() { echo "$(date +%s) $(cat $B/charge_counter) $(cat /sys/power/suspend_stats/success) $(cat /sys/power/suspend_stats/fail) $(ws wlan_oob_irq_wake) $(ws s2mpg10-rtc)"; }
beginn() {	# $1 = Modus, $2 = Rest der Modi, $3 = Sekunden
	if [ "$1" = deep ]; then echo 1 > $P; mkdir -p /run/systemd/sleep.conf.d; printf "[Sleep]\nMemorySleepMode=deep\n" > $D
	else mkdir -p /run/systemd/sleep.conf.d; printf "[Sleep]\nMemorySleepMode=s2idle\n" > $D; fi
	echo "$1|$2|$3|$(stand)" > $Z; date +%s > $Z.zeit
	systemd-run --quiet --on-active=$3 --timer-property=WakeSystem=yes --timer-property=AccuracySec=1s --unit=alltag-ende-$(date +%s) sh /home/user/kt/alltag-kabel.sh ende
}
if [ "$1" = ende ]; then
	IFS='|' read m rest s st0 < $Z; set -- $st0; t0=$1; c0=$2; ok0=$3; f0=$4; w0=$5; r0=$6
	set -- $(stand); t1=$1; c1=$2
	schlaf=$(journalctl -k -o short-unix --since @$t0 --no-pager 2>/dev/null | awk '/PM: suspend entry/{e=$1} /PM: suspend exit/{if(e){s+=$1-e; n++; e=0}} END{printf "%d s in %d Phasen", s, n}')
	{ echo "$(date +%T) $m: $((t1-t0)) s, $(( (c0-c1)/1000 )) mAh, $(awk -v q=$((c0-c1)) -v t=$((t1-t0)) 'BEGIN{printf "%.0f", q*3.6/t}') mA, Schlaf ok +$(($3-ok0)) gescheitert +$(($4-f0)), geschlafen $schlaf, Wecken WLAN +$(($5-w0)) RTC +$(($6-r0)), Akku $(cat $B/capacity) %"
	  journalctl -k --since @$t0 --no-pager 2>/dev/null | grep -oE "WAKEUP_STAT 0x[0-9a-f]+" | sort | uniq -c | tr '\n' ' '; echo
	  journalctl -u oriole-suspend --since @$t0 --no-pager -o cat 2>/dev/null | sort | uniq -c | sort -rn | head -5; } >> $L
	if [ -n "$rest" ]; then beginn ${rest%% *} "$(echo $rest | cut -s -d' ' -f2-)" $s; exit 0; fi
	if [ -f /run/alltag-ab ]; then usb_an; systemctl stop alltag-usb-notfall.timer 2>/dev/null; rm -f /run/alltag-ab; fi
	cp /run/alltag-konf $K; rm -f $D $Z; cat /run/alltag-p > $P; python3 /var/tmp/lader.py an >> $L; echo "ende $(date +%T)" >> $L; sync; exit 0
fi
S=${2:-900}; cp $K /run/alltag-konf; cat $P > /run/alltag-p; sed -i 's/^SUSPEND_ON_CABLE=.*/SUSPEND_ON_CABLE=yes/' $K
echo "== $(date '+%F %T') $(uname -v | cut -d' ' -f1) Alltag am Kabel: $1, je $S s${3:+, Kabel ab nachgestellt}" >> $L
python3 /var/tmp/lader.py aus >> $L
grep -q Off /sys/class/drm/card*-DSI-1/dpms || python3 /home/user/kt/power-taste.py >> $L 2>&1
if [ "$3" = ab ]; then
	cat $U > /run/alltag-udc; touch /run/alltag-ab
	systemd-run --quiet --on-active=$(( S * $(echo $1 | wc -w) + 600 )) --timer-property=WakeSystem=yes --unit=alltag-usb-notfall sh /home/user/kt/alltag-kabel.sh usb-notfall
	sleep 5; echo "" > $U; echo none > $R; sleep 15
	echo "USB getrennt: udc $(cat /sys/class/udc/*/state), $(grep -E '^hsi0 ' /sys/kernel/debug/pm_genpd/pm_genpd_summary | tr -s ' ')" >> $L
fi
beginn ${1%% *} "$(echo $1 | cut -s -d' ' -f2-)" $S
