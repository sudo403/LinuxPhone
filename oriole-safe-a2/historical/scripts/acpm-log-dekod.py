#!/usr/bin/env python3
# Entschlüsselt einen Rohabzug der ACPM-Protokollringe (scripts/acpm-logroh.py auf
# dem Handy) offline mit den Texten aus dem Firmware-Abbild (quellen/acpm-fw/acpm-sram.bin,
# aus bl2 des Bootloader-Abbilds ab Dateioffset 0x2f800 geschnitten).
# Aufruf: acpm-log-dekod.py <rohabzug> <acpm-sram.bin>
# Ausgabe in zeitlicher Reihenfolge je Ring (älteste zuerst): Ring Index Zeit[s] id Text Wert
import sys
TICK = 49.152e6   # Hz, aus dem Vergleich mit der Laufzeit


def main():
    fw = open(sys.argv[2], "rb").read()
    ringe = {}
    front = {}
    for z in open(sys.argv[1]):
        t = z.split()
        if z.startswith("#"):
            if "front" in t:
                front[t[1].rstrip(":")] = int(t[t.index("front") + 1])
            continue
        ringe.setdefault(t[0], []).append([int(x, 16) for x in t[2:6]])
    for name, eintr in ringe.items():
        n = len(eintr)
        f = front.get(name, 0)
        for k in range(n):
            i = (f + k) % n
            kopf, a0, a1, a2 = eintr[i]
            if not (kopf or a0 or a1 or a2):
                continue
            pid, roh, fehler = kopf >> 28, (kopf >> 27) & 1, (kopf >> 26) & 1
            if roh:
                print(f"{name} {i:4} roh id {pid} {a0:08x} {a1:08x} {a2:08x}{' FEHLER' if fehler else ''}")
                continue
            zeit = ((a0 << 24) | (kopf & 0xFFFFFF)) / TICK
            off = a1 & 0xFFFFFF
            txt = fw[off:off + 40].split(b"\0")[0].decode("ascii", "replace") if 0x5000 < off < len(fw) else f"?{off:x}"
            print(f"{name} {i:4} {zeit:12.6f} id {pid} {txt:14} {a2:8x}{' FEHLER' if fehler else ''}")


if __name__ == "__main__":
    main()
