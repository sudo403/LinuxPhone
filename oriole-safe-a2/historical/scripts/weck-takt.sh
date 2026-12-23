#!/bin/sh
# weck-takt.sh "<Läufe>" [Sekunden] [Takt]: Alltagsweg (Dienst oriole-suspend, Display aus, deep) mit Hintergrund-
# Wecken im festen Takt (RTC-Zeitgeber mit WakeSystem, Vorgabe alle 60 s), USB nachgestellt ab, Lader aus.
# Je Lauf [Sekunden] (Vorgabe 600). Läufe: "neu" = Einstellungen des Gerätepakets (ab r38: schlafen, sobald nichts
# mehr aktiv ist), "alt" = wie bis r37 (SUSPEND_AFTER_WAKEUP=20, SUSPEND_AFTER_SCREEN_OFF=60, ACTIVITY_THRESHOLD=0).
# Für die Dauer gilt SUSPEND_ON_CABLE=yes (angehängt an /etc/oriole-suspend.conf, am Ende zurück).
# Misst Ladung (Coulomb-Zähler), Schlafphasen, Wachzeit je Wecken aus dem Journal des Dienstes.
# Als root per systemd-run, danach abmelden. Protokoll /var/tmp/weck-takt.log
L=/var/tmp/weck-takt.log; K=/etc/oriole-suspend.conf; B=/sys/class/power_supply/max170xx_battery
LAEUFE=${1:-neu alt}; S=${2:-600}; T=${3:-60}
U=/sys/kernel/config/usb_gadget/g1/UDC; R=$(ls -d /sys/class/usb_role/*/ | head -1)role; N=$(cat $U)
usb_an() { [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; echo device > $R; sleep 1; echo "$N" > $U
	for w in $(seq 1 30); do [ "$(cat /sys/class/udc/*/state)" = configured ] && return 0; sleep 1; done
	echo "kein USB -> Neustart" >> $L; sync; echo b > /proc/sysrq-trigger; }
ende() { systemctl stop weck-takt-neu.timer weck-takt-alt.timer 2>/dev/null; cp /run/weck-takt.konf $K
	python3 /var/tmp/lader.py an >> $L 2>&1; usb_an; echo "=== fertig $(date +%T), Akku $(cat $B/capacity) %" >> $L; sync; }
cp $K /run/weck-takt.konf
trap ende EXIT
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1) Läufe $LAEUFE je $S s, Wecken alle $T s, Akku $(cat $B/capacity) %" >> $L
python3 /var/tmp/lader.py aus >> $L 2>&1
for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
echo "" > $U; echo none > $R; sleep 5
for lauf in $LAEUFE; do
	cp /run/weck-takt.konf $K; echo "SUSPEND_ON_CABLE=yes" >> $K
	[ $lauf = alt ] && printf 'SUSPEND_AFTER_WAKEUP=20\nSUSPEND_AFTER_SCREEN_OFF=60\nACTIVITY_THRESHOLD=0\n' >> $K
	j=$(date '+%F %T'); c0=$(cat $B/charge_counter); s0=$(cat /sys/power/suspend_stats/success)
	f0=$(cat /sys/power/suspend_stats/fail); t0=$(date +%s)
	systemd-run --unit=weck-takt-$lauf --on-active=$T --on-unit-active=$T --timer-property=WakeSystem=true \
		--timer-property=AccuracySec=1s /bin/true > /dev/null 2>&1
	while [ $(( $(date +%s) - t0 )) -lt $S ]; do sleep 5; done
	systemctl stop weck-takt-$lauf.timer
	# zurück auf die Paketeinstellungen und kurz am Kabel wach halten, bis der Dienst es merkt
	cp /run/weck-takt.konf $K; sleep 3
	t1=$(date +%s); c1=$(cat $B/charge_counter)
	echo "--- Lauf $lauf: $((t1 - t0)) s, Ladung $(( (c0 - c1) / 1000 )) mAh = $(( (c0 - c1) * 36 / 10 / (t1 - t0) )) mA, Schlaf +$(( $(cat /sys/power/suspend_stats/success) - s0 )), gescheitert +$(( $(cat /sys/power/suspend_stats/fail) - f0 ))" >> $L
	journalctl -u oriole-suspend --since "$j" --no-pager -o short-monotonic | grep -E "woke up|going to sleep|staying awake" | \
		awk '{match($0,/[0-9]+\.[0-9]+/); t=substr($0,RSTART,RLENGTH)+0} /woke up/{a=t} /going to sleep/{if(a){w=t-a; n++; s+=w; if(w>m)m=w}; a=0}
		END{if(n) printf "  Wachzeit je Wecken (Dienst sieht Aufwachen bis Schlafbefehl): %d mal, Mittel %.1f s, höchstens %.1f s\n", n, s/n, m}' >> $L
	journalctl -u oriole-suspend --since "$j" --no-pager | grep "going to sleep" | tail -3 | sed 's/^/  /' >> $L
	sync
done
