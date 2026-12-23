#!/bin/sh
# lampe-test.sh: LM3644 von Hand (Torch LED1+LED2, Code $1) und Helligkeit im Bild der Ultraweitkamera; als root
C=${1:-0x8a}
bild() { c=$(su user -c "cam -l 2>/dev/null" | grep -i 109200c0 | cut -d: -f1)
  rm -f /tmp/lt*.bin; su user -c "timeout 40 cam -c $c -s width=640,height=480 --capture=12 --file=/tmp/lt#.bin >/dev/null 2>&1"
  f=$(ls /tmp/lt*.bin | sort | tail -1); python3 -c "
import sys
d=open('$f','rb').read(); n=len(d)//4
print('$1', 'Bytes', len(d), 'Mittel R/G/B', sum(d[0::4])//n, sum(d[1::4])//n, sum(d[2::4])//n)"; rm -f /tmp/lt*.bin; }
gpioset -c gpiochip23 6=1 & G=$!; sleep 0.3
i2cset -y 3 0x63 0x05 0x3f; i2cset -y 3 0x63 0x06 0x3f
for e in 0x89 0x8a 0x8b; do i2cset -y 3 0x63 0x01 $e; bild "Enable $e"; echo "  Flags $(i2cget -y 3 0x63 0x0a) $(i2cget -y 3 0x63 0x0b)"; i2cset -y 3 0x63 0x01 0x80; done
for c in 0x00 0x10 0x7f; do i2cset -y 3 0x63 0x05 $c; i2cset -y 3 0x63 0x06 $c; i2cset -y 3 0x63 0x01 0x8b; bild "Code $c"; i2cset -y 3 0x63 0x01 0x80; done
kill $G
