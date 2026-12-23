#!/bin/sh
# lampe-led-test.sh: Taschenlampe über /sys/class/leds/white:torch schalten, Bildhelligkeit der Ultraweitkamera als Nachweis; als root
B=/sys/class/leds/white:torch/brightness
bild() { c=$(su user -c "cam -l 2>/dev/null" | grep -i 109200c0 | cut -d: -f1)
  rm -f /tmp/lt*.bin; su user -c "timeout 40 cam -c $c -s width=640,height=480 --capture=12 --file=/tmp/lt#.bin >/dev/null 2>&1"
  f=$(ls /tmp/lt*.bin | sort | tail -1); python3 -c "
d=open('$f','rb').read(); n=len(d)//4
print('Stufe $1: Mittel R/G/B', sum(d[0::4])//n, sum(d[1::4])//n, sum(d[2::4])//n)"; rm -f /tmp/lt*.bin; }
for s in 0 1 21 45 0; do echo $s > $B; bild $s; done
echo "HWEN nach Aus: $(gpioinfo -c gpiochip23 | sed -n 8p | tr -s ' \t' ' ')"
dmesg | grep -i "lm3644" | tail -2
