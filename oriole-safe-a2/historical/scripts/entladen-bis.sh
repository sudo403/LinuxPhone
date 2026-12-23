#!/bin/sh
# entladen-bis.sh [ziel_%] [lastprozesse]: Akku gezielt entladen (Vorbedingung z. B. für das Laden des Akkumodells).
# Lader aus (lader.py), Schlaf gesperrt, n CPU-Lastprozesse; endet bei Ladestand ≤ ziel_% oder nach 4 h.
# Lader bleibt danach AUS (Tests brauchen das); wieder an: python3 /var/tmp/lader.py an. Als root per systemd-run.
Z=${1:-78}; N=${2:-4}; L=/var/tmp/entladen.log; B=/sys/class/power_supply/max170xx_battery
[ -z "$ENTLADEN_SPERRE" ] && ENTLADEN_SPERRE=1 exec systemd-inhibit --what=sleep --mode=block --who=entladen --why=Entladen sh "$0" "$@"
echo "=== $(date +%T) Start $(cat $B/capacity) %, Ziel $Z %, $N Lastprozesse" > $L
python3 /var/tmp/lader.py aus >> $L 2>&1
for i in $(seq 1 $N); do yes > /dev/null & done
t0=$(date +%s)
while [ "$(cat $B/capacity)" -gt "$Z" ] && [ $(( $(date +%s) - t0 )) -lt 14400 ]; do
	echo "$(date +%T) $(cat $B/capacity) % $(( $(cat $B/current_now) / 1000 )) mA $(cat /sys/class/thermal/thermal_zone1/temp)" >> $L; sleep 60
done
kill $(jobs -p) 2>/dev/null; pkill -x yes
echo "=== $(date +%T) Ende $(cat $B/capacity) % (Lader bleibt aus)" >> $L
