#!/bin/sh
# s2-mess.sh – Pixel 6 (S.2): Schlafstrom je Variante am Kabel messen (als root)
# Der Lader wird abgeschaltet (/var/tmp/lader.py aus), das Handy läuft aus dem Akku,
# USB/SSH bleiben. Verbrauch aus dem Coulomb-Zähler (charge_counter, 1 mAh Auflösung).
# Aufruf: s2-mess.sh "<varianten>" [schlaf-s]   Varianten: wach A B C (Reihenfolge frei)
#   wach = 60 s wach, Display aus (wach5 = 300 s)      A = Schlaf wie im Alltag
#   B = Schlaf mit WIFI_IN_SLEEP=off  C = Schlaf mit Bluetooth per rfkill aus
#   D = Schlaf mit C2_IN_SLEEP=on (CPU-Leerlauf C2 im Schlaf; selten Hänger, S.1)
#   E = Schlaf mit allen CPU-Clustern auf dem kleinsten Takt (scaling_max_freq = min)
#   D1/D2 = wie D, dazu exynos_pmu.gs101_tief=1 (CPD Cluster 1/2) bzw. 2 (+ SICD) (S.2.2)
# Schläft per systemctl suspend (Hook läuft) mit RTC-Wecker; Ende = Marke des post-Hooks.
L=/var/tmp/s2-mess.log
B=/sys/class/power_supply/max170xx_battery
S=${2:-360}
K=/etc/oriole-suspend.conf

takt_klein() {	# $1 = an|aus
	for p in /sys/devices/system/cpu/cpufreq/policy*; do
		if [ "$1" = an ]; then
			cat $p/scaling_max_freq > /run/s2-max-$(basename $p)
			cat $p/scaling_min_freq > $p/scaling_max_freq
		elif [ -e /run/s2-max-$(basename $p) ]; then
			cat /run/s2-max-$(basename $p) > $p/scaling_max_freq
			rm -f /run/s2-max-$(basename $p)
		fi
	done
}

T=/sys/module/exynos_pmu/parameters
tief() {	# $1 = 0/1/2
	[ -w $T/gs101_tief ] && echo "$1" > $T/gs101_tief
}
zaehler() {
	[ -r $T/gs101_cpd_zahl ] && echo "CPD $(cat $T/gs101_cpd_zahl) SICD $(cat $T/gs101_sicd_zahl)"
}

# Konfiguration sichern und nach jeder Variante unverändert zurückschreiben (früher
# setzte das Skript C2_IN_SLEEP fest auf „aus“ zurück und hob so den Standard ab r21 auf)
cp $K /run/s2-mess-konf
konf_zurueck() {
	cp /run/s2-mess-konf $K
}

zurueck() {
	tief 0
	takt_klein aus
	konf_zurueck
	rfkill unblock bluetooth
	python3 /var/tmp/lader.py an >> $L
}
trap zurueck EXIT

mA() {	# $1 µAh verbraucht, $2 s
	awk -v q="$1" -v t="$2" 'BEGIN { if (t > 0) printf "%.0f", q * 3.6 / t; else print "-" }'
}

messen_wach() {	# $1 = Sekunden (Standard 60)
	c0=$(cat $B/charge_counter); t0=$(date +%s)
	sleep "${1:-60}"
	c1=$(cat $B/charge_counter); t1=$(date +%s)
	echo "$(date +%T) wach (Display $(cat /sys/class/drm/card*-DSI-1/dpms)): $((t1 - t0)) s, $(((c0 - c1) / 1000)) mAh, $(mA $((c0 - c1)) $((t1 - t0))) mA" >> $L
}

messen_schlaf() {	# $1 = Name
	z0=$(zaehler)
	m0=$(stat -c %Y /run/oriole-woke 2>/dev/null)
	n0=$(cat /sys/power/suspend_stats/success)
	c0=$(cat $B/charge_counter); t0=$(date +%s)
	rtcwake -m no -s "$S" >/dev/null 2>&1
	# Eine kurze SSH-Sitzung hält eine logind-Sperre („Active PAM session“) – dann
	# lehnt logind ab; alle 10 s erneut versuchen, bis der Hook läuft
	v=0
	while [ "$(stat -c %Y /run/oriole-woke 2>/dev/null)" = "$m0" ] && [ $(($(date +%s) - t0)) -lt $((S + 120)) ]; do
		if [ ! -e /run/oriole-suspending ] && [ $(( ($(date +%s) - t0) % 10 )) -eq 0 ]; then
			systemctl suspend 2>/dev/null; v=$((v + 1))
		fi
		sleep 1
	done
	c1=$(cat $B/charge_counter); t1=$(date +%s)
	echo "$(date +%T) $1: $((t1 - t0)) s, $(((c0 - c1) / 1000)) mAh, $(mA $((c0 - c1)) $((t1 - t0))) mA, Schlaf +$(($(cat /sys/power/suspend_stats/success) - n0)) ($v Anläufe), WLAN $(nmcli -t -f DEVICE,STATE dev | grep ^wlan0: | cut -d: -f2)${z0:+, Zähler vorher $z0 nachher $(zaehler)}" >> $L
	sleep 20
}

echo "--- $(date '+%F %T') S.2-Messung: $1, Schlaf $S s, Akku $(cat $B/capacity) %" >> $L
python3 /var/tmp/lader.py aus >> $L
sleep 20
for v in $1; do
	case $v in
	wach) messen_wach ;;
	wach5) messen_wach 300 ;;
	A) messen_schlaf "A Alltag" ;;
	B)	sed -i 's/^WIFI_IN_SLEEP=on/WIFI_IN_SLEEP=off/' $K
		messen_schlaf "B WLAN aus"
		konf_zurueck
		sleep 20 ;;
	D|D1|D2)
		sed -i 's/^C2_IN_SLEEP=off/C2_IN_SLEEP=on/' $K
		case $v in D1) tief 1 ;; D2) tief 2 ;; esac
		messen_schlaf "$v C2 im Schlaf, gs101_tief=$(cat $T/gs101_tief 2>/dev/null)"
		tief 0
		konf_zurueck ;;
	E)	takt_klein an; sleep 2
		echo "  Takte: $(cat /sys/devices/system/cpu/cpufreq/policy*/scaling_cur_freq | tr '\n' ' ')" >> $L
		messen_schlaf "E CPU-Takt minimal"
		takt_klein aus ;;
	C)	rfkill block bluetooth; sleep 5
		messen_schlaf "C BT aus"
		rfkill unblock bluetooth ;;
	esac
done
echo "$(date +%T) Ende, Akku $(cat $B/capacity) %" >> $L
