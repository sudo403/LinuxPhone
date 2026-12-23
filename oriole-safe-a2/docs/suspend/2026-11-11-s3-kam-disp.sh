#!/bin/sh
# S.3: Kamera (CSIS-Domäne) und Display-Domänen (DPU/DISP) ohne Schlaf gegeneinander schalten.
L=/var/tmp/kam-disp.log; N=${1:-6}
sea() { dmesg | grep -ac gs101-diag-sea; }
dp() { cat /sys/class/drm/card*-DSI-1/dpms; }
z() { echo "$1 $(date +%T) dpms=$(dp) sea=$(sea) $2" >> $L; }
echo "== start $(uname -v | cut -d' ' -f1)" > $L
echo 0 > /sys/module/gs101_drm/parameters/pd_keep
[ "$(dp)" = Off ] && { python3 /var/tmp/power-taste.py; sleep 5; }
python3 /var/tmp/power-taste.py; sleep 6; python3 /var/tmp/power-taste.py; sleep 5   # Domäne abgeben, Display wieder an
for i in $(seq 1 $N); do
  z "A$i-start"
  su user -c "cam -c 1 --capture=240 >/dev/null 2>&1; echo \$? > /tmp/cam.rc" &
  sleep 3; python3 /var/tmp/power-taste.py; sleep 4; z "A$i-display-aus"
  python3 /var/tmp/power-taste.py; sleep 3; wait; z "A$i-ende" "cam=$(cat /tmp/cam.rc)"
  sleep 3
  [ "$(dp)" = On ] && { python3 /var/tmp/power-taste.py; sleep 6; }
  z "B$i-display-aus"
  su user -c "cam -c 1 --capture=60 >/dev/null 2>&1; echo \$? > /tmp/cam.rc"; z "B$i-kamera-fertig" "cam=$(cat /tmp/cam.rc)"
  sleep 2; python3 /var/tmp/power-taste.py; sleep 5; z "B$i-display-an"
done
echo fertig >> $L
