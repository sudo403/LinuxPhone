#!/bin/sh
# odpm-fastboot.sh vorher|nachher: Verbrauch je Schiene im Bootloader (Fastboot-Modus, ohne Linux) messen.
# Die PMIC-Leistungsmesser laufen über einen Warmstart weiter, odpm.py hält nur die Kanalbelegung in /run.
# vorher: Kanäle belegen, 60 s Vergleichsfenster unter Linux (Display aus), Zähler leeren, Belegung nach
#         /var/tmp sichern. Danach: systemctl reboot --reboot-argument=bootloader, am Rechner warten,
#         fastboot reboot.
# nachher: Belegung zurück nach /run, Zähler ablesen. Das Fenster enthält Herunterfahren, Fastboot-Zeit und den
#          Start bis zum Aufruf (~40 s mit L3M 140–200 mW); bei 10 min Fastboot rund 7 % Beimischung.
# Ob der Messer durchlief, zeigt die Zahl der Abtastungen (125 Hz) gegen die Uhrzeit seit dem Leeren.
# Anlass: L3M (0,85 V, ~120 mW) ist unter Linux ab dem ersten Messpunkt da – kommt die Last aus dem Bootloader?
# Kanäle über die Umgebung KANAELE="m:… s:…" wählbar. Als root. Protokoll /var/tmp/odpm-fastboot.log.
O=/home/user/kt/odpm.py; L=/var/tmp/odpm-fastboot.log; J=/run/odpm-belegung.json; S=/var/tmp/odpm-belegung.json
D=$(ls /sys/class/drm/card*-DSI-1/dpms | head -1)
case "$1" in
vorher)
	echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1) vorher, Display $(cat $D)" > $L
	python3 $O setze ${KANAELE:-m:L3,L4,B9,L6,B1,B5,B4,B8 s:B7,B6,B3,B9,L2,BA,B4,B10} >> $L 2>&1
	python3 $O start; sleep 60
	echo "--- Linux, 60 s, Display $(cat $D)" >> $L
	python3 $O lies 2>&1 | sed 's/(Summe 0x[0-9a-f]*)//' >> $L
	python3 $O start; cp $J $S; echo "--- Zähler geleert $(date +%T), Uptime $(cut -d' ' -f1 /proc/uptime)" >> $L; sync ;;
nachher)
	cp $S $J
	echo "--- nachher $(date +%T), seit Start $(cut -d' ' -f1 /proc/uptime) s, Display $(cat $D)" >> $L
	python3 $O lies 2>&1 | sed 's/(Summe 0x[0-9a-f]*)//' >> $L
	sync ;;
*) echo "odpm-fastboot.sh vorher|nachher"; exit 1 ;;
esac
cat $L
