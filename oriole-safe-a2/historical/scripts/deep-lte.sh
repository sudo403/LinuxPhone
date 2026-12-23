#!/bin/sh
# deep-lte.sh: Tiefschlaf bei bestehender LTE-Datenverbindung, danach Ping. Protokoll /var/tmp/deep-lte.log
L=/var/tmp/deep-lte.log; cd /home/user/kt
for w in $(seq 1 60); do systemd-inhibit --list --no-pager | grep -q 'sshd.*block' || break; sleep 1; done
python3 odpm.py setze m:VC2,L16,L18,L2,L3,B1 >/dev/null; : > $L
for i in 1 2; do
 a=$(cat /sys/power/suspend_stats/success); t=$(date +%s); python3 odpm.py start; rtcwake -m no -s 60 >/dev/null 2>&1; systemctl suspend -i; sleep 4
 echo "Runde $i: $(( $(date +%s) - t )) s, Schlaf +$(( $(cat /sys/power/suspend_stats/success) - a )), Fehler $(cat /sys/power/suspend_stats/fail), geweckt durch IRQ $(cat /sys/power/pm_wakeup_irq 2>/dev/null), Modem $(cat /sys/devices/platform/cpif/modem_state)" >> $L
 python3 odpm.py lies | grep -E 'VC2|Fenster' >> $L; python3 /usr/lib/oriole-modem/sit.py ask data | cut -c1-60 >> $L; ping -4 -I rmnet0 -c 4 -W 3 1.1.1.1 | tail -2 >> $L; sleep 3
done; echo fertig >> $L; sync
