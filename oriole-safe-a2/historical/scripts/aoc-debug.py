#!/usr/bin/env python3
"""aoc-debug.py: einen Befehl an die Debug-Shell der AoC-Firmware schicken (Dienst "debug",
/dev/acd-debug aus Androids aoc_char_dev.ko, linux-gs101 (drivers/soc/google/aoc/aoc_char_dev.c, früher tools/aocchar)) und die Antwort ausgeben.
  sudo python3 aoc-debug.py help
  sudo python3 aoc-debug.py -t 3 "<befehl>"      (-t Sekunden auf Antwort warten, Vorgabe 1.5)
"""
import os, select, sys, time
a = sys.argv[1:]; t = 1.5
if a and a[0] == "-t": t = float(a[1]); a = a[2:]
fd = os.open("/dev/acd-debug", os.O_RDWR | os.O_NONBLOCK)
os.write(fd, (" ".join(a) + "\n").encode())
ende = time.time() + t; out = b""
while time.time() < ende:
    r, _, _ = select.select([fd], [], [], 0.2)
    if r:
        try:
            d = os.read(fd, 4096)
        except BlockingIOError:
            continue
        if d: out += d; ende = max(ende, time.time() + 0.4)
sys.stdout.write(out.decode(errors="replace"))
