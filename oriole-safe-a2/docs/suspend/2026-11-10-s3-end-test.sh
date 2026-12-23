#!/bin/sh
# Endtest r167: erst dpu-test (pd_keep=0, 3 Zyklen), dann Kamera nach s2idle
for w in $(seq 1 30); do systemd-inhibit --list --no-pager | grep -q "sshd.*block" || break; sleep 2; done
sh /var/tmp/dpu-test.sh
L=/var/tmp/end-test.log
pmu() { dd if=/sys/kernel/debug/regmap/17460000.system-controller-pmu_regs/registers bs=15 skip=212 count=434 2>/dev/null | grep -E '^2(40|48|68)[048]: ' | paste - - - - - - - - - ; }
: > $L
for n in 1 3 2; do
  rtcwake -m no -s 40 >/dev/null 2>&1
  systemctl suspend
  sleep 10
  echo "== wach $(date +%T) vor cam $n: $(pmu)" >> $L; sync
  b=$(su user -c "cd /tmp && timeout 35 cam -c $n --capture=3" 2>&1 | grep -c 'seq:')
  sleep 2
  echo "== cam $n bilder=$b: $(pmu)" >> $L; sync
done
dmesg | grep -iE "exynos-pd|Power domain|hibern8|dme-set|ufshc.*(fail|reset)|D3hot|rcu.*stall|PM: suspend (entry|exit)" | tail -40 >> $L
echo fertig >> $L; sync
