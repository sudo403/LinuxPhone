#!/bin/sh
# cpd-ab.sh [Sekunden]: Wachstrom im Leerlauf (Display aus, Lader aus) mit CPD im Betrieb aus / Cluster 2 /
# Cluster 1+2 (exynos_pmu.gs101_cpd_betrieb 0, 4, 6), je Stufe zweimal im Wechsel. Als root, in einer
# SSH-Sitzung (sshd hält den Schlaf-Inhibitor) oder per systemd-run mit systemd-inhibit. Braucht Kernel ab r265.
# Messung auf CPU 0 gebunden (strom-mittel.py tastet mit 4 Hz ab), damit sie die Cluster 1/2 nicht weckt.
# Am Ende: Schalter 0, Lader an. Protokoll /var/tmp/cpd-ab.log
S=${1:-120}; P=/sys/module/exynos_pmu/parameters; L=/var/tmp/cpd-ab.log; D=/sys/kernel/debug/gs101-cpupm/time_in_state
ende() { echo 0 > $P/gs101_cpd_betrieb; echo 0 > $P/gs101_cpd_zaehlen; python3 /var/tmp/lader.py an >> $L 2>&1; echo "=== fertig $(date +%T)" >> $L; }
trap ende EXIT
echo "=== $(date '+%F %T') $(uname -v | cut -d' ' -f1) je $S s, dpms $(cat /sys/class/drm/card*-DSI-1/dpms)" >> $L
grep -q Off /sys/class/drm/card*-DSI-1/dpms || python3 /home/user/kt/power-taste.py >> $L 2>&1
python3 /var/tmp/lader.py aus >> $L 2>&1; sleep 10
echo 1 > $P/gs101_cpd_zaehlen
for runde in 1 2; do
  for m in 0 4 6; do
    echo $m > $P/gs101_cpd_betrieb; sleep 5
    r=$(taskset -c 0 python3 /home/user/kt/strom-mittel.py $S 30 | tail -1)
    echo "Runde $runde Maske $m: $r" >> $L
    grep -E "^cpd_cl[12]:" $D | sed -E 's/, noncpu_status.*//' >> $L
  done
done
