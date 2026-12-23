#!/bin/sh
# deep-push-lte.sh <ntfy-Thema> [Runden] [s]: Weckt eine Push-Nachricht das Handy aus dem Tiefschlaf, wenn nur Mobilfunk da ist?
# Als root per systemd-run. Schaltet WLAN für die Dauer aus, hält ein ntfy-Abo offen und schläft je Runde höchstens <s>
# Sekunden (RTC-Wecker). Während des Schlafs vom Rechner senden: curl -d Text https://ntfy.sh/<Thema>. Bleibt die Verbindung
# bestehen (networkmanager r100, keep-on-suspend), kommt die Nachricht sofort an. Protokoll /var/tmp/deep-push-lte.log
T=$1; N=${2:-3}; S=${3:-90}; L=/var/tmp/deep-push-lte.log; A=/var/tmp/ntfy-abo.log
aufraeumen() { pkill -u user -f '[n]tfy-abo.py'; nmcli radio wifi on; echo "ende $(date +%T)" >> $L; sync; }
trap aufraeumen EXIT; trap 'exit 1' TERM INT
echo "== $(date '+%F %T') $(uname -v | cut -d' ' -f1), $N Runden, RTC nach $S s" > $L
nmcli radio wifi off; sleep 6; rm -f $A
su user -c "python3 /var/tmp/ntfy-abo.py $T" & 
for w in $(seq 1 30); do grep -q open $A 2>/dev/null && break; sleep 1; done
echo "Abo: $(tail -1 $A), Weg: $(ip -4 route get 1.1.1.1 | head -1 | cut -d' ' -f3-5)" >> $L
for i in $(seq 1 $N); do
	z=$(grep -c 'verbinde' $A); m=$(grep -c NACHRICHT $A); a=$(cat /sys/power/suspend_stats/success); f=$(cat /sys/power/suspend_stats/fail); t=$(date +%s)
	echo "Runde $i: schlafe $(date +%T)" >> $L; sync
	rtcwake -m no -s $S >/dev/null 2>&1; systemctl suspend -i; sleep 1
	# systemctl kehrt vor dem Schlaf zurück: warten, bis der Versuch vorbei ist
	for w in $(seq 1 30); do [ "$(systemctl show -p ActiveState --value systemd-suspend.service)" = activating ] || [ "$(cat /sys/power/suspend_stats/success)" != "$a" ] || { sleep 1; continue; }; break; done
	while [ "$(systemctl show -p ActiveState --value systemd-suspend.service)" = activating ]; do sleep 0.5; done
	d=$(( $(date +%s) - t )); sleep 8
	echo "Runde $i: wach nach $d s, Schlaf +$(( $(cat /sys/power/suspend_stats/success) - a )), Fehler +$(( $(cat /sys/power/suspend_stats/fail) - f )), geweckt durch $(cat /sys/kernel/irq/$(cat /sys/power/pm_wakeup_irq 2>/dev/null)/actions 2>/dev/null), neue Nachrichten $(( $(grep -c NACHRICHT $A) - m )), Abo neu verbunden $(( $(grep -c verbinde $A) - z ))" >> $L
	nmcli -t -f DEVICE,STATE dev | grep umts >> $L
done
tail -8 $A >> $L
journalctl -u NetworkManager --since "-$(( N * S + 120 ))s" --no-pager -o cat | grep -E 'umts|sleep|rmnet' | tail -30 >> $L
