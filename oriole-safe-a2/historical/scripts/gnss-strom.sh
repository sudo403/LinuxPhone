#!/bin/sh
# gnss-strom.sh – Pixel 6 (lokal, G.3): Strommessung ohne/mit GPS und danach.
# Als root ohne SSH starten (systemd-run), dann Kabel ab und Display aus:
#   systemd-run --unit=gnss-strom --collect /var/tmp/gnss-strom.sh
# Phasen: vorlauf 90 s (Kabel ab, Power-Taste), ohne 10 min, mit 10 min
# (gnss-zaehl.py hält die Kette am Laufen), danach 4 min (Kette aus, Chip im Standby?).
# Log /var/tmp/gnss-strom.log: Zeit Phase Strom[uA] Spannung[uV] Kabel Display Kette nstandby
B=/sys/class/power_supply/max170xx_battery
K=/sys/class/power_supply/tcpm-source-psy-1-0025/online
N=/sys/devices/platform/soc@0/109400c0.usi/10940000.spi/spi_master/spi0/spi0.0/nstandby
L=/var/tmp/gnss-strom.log
messe() {	# messe <phase> <sekunden>
	ende=$(($(date +%s) + $2))
	while [ "$(date +%s)" -lt $ende ]; do
		echo "$(date +%T) $1 $(cat $B/current_now) $(cat $B/voltage_now) $(cat $K)" \
			"$(cat /sys/class/drm/card*-DSI-1/dpms) $(systemctl is-active gnss-oriole.service)" \
			"$(cat $N 2>/dev/null)" >> $L
		sleep 5
	done
}
echo "Start $(date +%T)" > $L
messe vorlauf 90
messe ohne 600
python3 /var/tmp/gnss-zaehl.py 600 > /var/tmp/gnss-strom-zaehl.txt 2>&1 &
messe mit 600
wait
messe danach 240
echo "Ende $(date +%T)" >> $L
