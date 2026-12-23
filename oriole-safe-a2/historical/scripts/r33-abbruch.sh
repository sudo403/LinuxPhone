#!/bin/sh
# r33-abbruch.sh: Abbruchfall des Gerätepakets r33 prüfen (SuspendState=mem): deep wird angefordert,
# der Kernel lehnt ab (exynos_pmu.gs101_deep=0 → -EPERM). Erwartet: kein „PM: suspend entry (s2idle)“
# als stilles Ausweichen, systemctl suspend meldet einen Fehler. Als root per systemd-run (ohne
# SSH-Sitzung, sonst blockiert der sshd-Inhibitor). Protokoll /var/tmp/r33-abbruch.log
L=/var/tmp/r33-abbruch.log; D=/run/systemd/sleep.conf.d; T=/sys/module/exynos_pmu/parameters/gs101_deep
P0=$(cat $T)	# am Ende wie vorgefunden (ab Gerät r34 ist deep Vorgabe)
aufraeumen() { rm -f $D/99-deep-test.conf; echo $P0 > $T; echo "=== fertig $(date +%T)" >> $L; }
trap aufraeumen EXIT
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1), gs101_deep $(cat $T)" >> $L
mkdir -p $D; printf '[Sleep]\nMemorySleepMode=deep\n' > $D/99-deep-test.conf
echo 0 > $T
for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
rtcwake -m no -s 40 >> $L 2>&1
vor=$(journalctl -k --no-pager | grep -c "PM: suspend entry")
t0=$(date '+%F %T')
systemctl suspend >> $L 2>&1; echo "systemctl suspend rc=$?" >> $L
sleep 25
nach=$(journalctl -k --no-pager | grep -c "PM: suspend entry")
echo "suspend entry vorher $vor, nachher $nach" >> $L
journalctl --since "$t0" --no-pager | grep -iE "suspend|sleep|PM:|EPERM|Operation not permitted" | cut -c1-200 >> $L
