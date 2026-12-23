#!/bin/sh
# Schlafschleife über systemctl suspend (mit Hook oriole-sleep), misst die Schlafdauer je Zyklus
N=${1:-8}; L=/var/tmp/aufwach-loop.log
ws() { awk -v n="$1" "\$1==n{print \$2}" /sys/kernel/debug/wakeup_sources; }
echo "== start $(date +%T) $(uname -v | cut -d" " -f1)" > $L
if dmesg | tail -200 | grep -q "FW TRAP"; then rmmod bcmdhd4389; sleep 2; modprobe bcmdhd4389; echo "bcmdhd neu geladen" >> $L; fi
for w in $(seq 1 40); do nmcli -t -f DEVICE,STATE dev | grep -q "^wlan0:connected" && break; sleep 1; done
sleep 30
for i in $(seq 1 $N); do
  for w in 1 2 3 4 5 6 7 8; do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
  echo "aufwach-loop: Zyklus $i" > /dev/kmsg
  w0=$(date +%s); m0=$(cut -d. -f1 /proc/uptime); s0=$(cat /sys/power/suspend_stats/success); f0=$(cat /sys/power/suspend_stats/fail)
  rtcwake -m no -s 15 >/dev/null 2>&1
  systemctl suspend
  sleep 10
  w1=$(date +%s); m1=$(cut -d. -f1 /proc/uptime)
  dd if=/dev/zero of=/var/tmp/aufwach.bin bs=1M count=8 conv=fsync 2>/dev/null && wr=ok || wr=FEHLER
  echo "zyklus $i $(date +%T) ok=+$(( $(cat /sys/power/suspend_stats/success) - s0 )) fehl=+$(( $(cat /sys/power/suspend_stats/fail) - f0 )) schreiben=$wr oob=$(ws wlan_oob_irq_wake) rtc=$(ws s2mpg10-rtc) wlan=$(nmcli -t -f DEVICE,STATE dev | grep ^wlan0) ping=$(ping -c1 -W3 -I wlan0 1.1.1.1 >/dev/null 2>&1 && echo ok || echo FEHLER) meld=$(dmesg | grep -ciE "dme-set|D3hot to D0|hibern8|Power domain .* failed|external abort|TRAP type|rcu.*stall")" >> $L
done
rm -f /var/tmp/aufwach.bin
echo fertig >> $L; sync
