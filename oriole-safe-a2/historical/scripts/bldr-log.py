#!/usr/bin/env python3
"""bldr-log.py: Protokoll des Bootloaders vom laufenden Start lesen (reservierter Bereich
bldr-log-reserved@fd800000, 1 MiB + Historie) – enthält nach einem Absturz den Bericht des Bootloaders:
RST_STAT (z. B. 0x4 = APM_CPU_WDTRESET), ACPM-Register, FlexPMU-Zustände, Reboot-Grund.
  sudo python3 bldr-log.py            Abschnitt "DSS LOGS" und Reboot-Info
  sudo python3 bldr-log.py alles      ganzes Protokoll
Der Bereich ist no-map: lesen nur per mmap, nicht per read().
"""
import mmap, os, re, sys
fd = os.open("/dev/mem", os.O_RDONLY)
m = mmap.mmap(fd, 0x102000, mmap.MAP_SHARED, mmap.PROT_READ, offset=0xfd800000)
t = "\n".join(s.decode() for s in re.findall(rb"[\x09\x20-\x7e]{2,}", m[:]))
if len(sys.argv) > 1 and sys.argv[1] == "alles":
    print(t)
else:
    for a in re.findall(r"DSS LOGS START.*?Reboot mode[^\n]*", t, re.S)[:1]:
        print(a)
    for a in re.findall(r"Reboot Info:.*?Reboot mode[^\n]*", t, re.S)[:1]:
        print(a)
