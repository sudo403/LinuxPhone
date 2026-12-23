#!/bin/sh
# ldo-pcie0.sh: S2MPG10 L16M/L18M (PCIe0) frisch, nach s2idle, nach echtem deep; als root
L=/var/tmp/ldo-pcie0.log; K=/home/user/kt; R="/sys/kernel/debug/regmap/firmware:power-management:pmic-1-pmic/registers"
z() { echo "$1: $(grep -E '^(53|54|55|56): ' "$R" | tr '\n' ' ') uptime $(cut -d' ' -f1 /proc/uptime)" >> $L; sync; }
echo "== $(date +%T) $(uname -v | cut -d' ' -f1)" >> $L
sleep 45; z frisch
sh $K/aufwach-loop.sh 2; z "nach 2x s2idle ($(grep -c 'ok=+1' /var/tmp/aufwach-loop.log) ok)"
n0=$(dmesg | grep -c 'gs101-sleep: aufgewacht')
sh $K/deep-loop.sh 1 >/dev/null 2>&1; z "nach deep ($(( $(dmesg | grep -c 'gs101-sleep: aufgewacht') - n0 )) Eintritte)"
echo ende >> $L; sync
