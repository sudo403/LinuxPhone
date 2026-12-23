#!/usr/bin/env python3
"""PCIe-Fehlerregister von Root-Port und Modem mitschreiben: pcie-fehler.py <Sekunden> (als root)"""
import os
import struct
import sys
import time

G = {"RP": "0001:00:00.0", "EP": "0001:01:00.0"}


def lies(g):
    try:
        with open("/sys/bus/pci/devices/%s/config" % g, "rb", buffering=0) as f:
            return f.read(4096)
    except OSError:
        return b""


def w32(d, o):
    return struct.unpack_from("<I", d, o)[0]


def w16(d, o):
    return struct.unpack_from("<H", d, o)[0]


def stand(d):
    if len(d) < 4096 or w32(d, 0) in (0, 0xffffffff):
        return None
    r = {"CMD/STS": "%08x" % w32(d, 4)}
    p = d[0x34]
    while p:
        if d[p] == 0x10:
            r["DEVCTL/STA"] = "%08x" % w32(d, p + 8)
            r["LNKCTL/STA"] = "%08x" % w32(d, p + 16)
        if d[p] == 0x05:
            r["MSI"] = "%08x %08x %08x %08x" % tuple(w32(d, p + i) for i in (0, 4, 8, 12))
        p = d[p + 1]
    o = 0x100
    while o:
        h = w32(d, o)
        if h & 0xffff == 1:
            r["UESTA"], r["CESTA"] = "%08x" % w32(d, o + 4), "%08x" % w32(d, o + 0x10)
            r["HDR"] = " ".join("%08x" % w32(d, o + 0x1c + i) for i in (0, 4, 8, 12))
        if h & 0xffff == 0x1e:
            r["L1SS"] = "%08x %08x" % (w32(d, o + 8), w32(d, o + 12))
        o = h >> 20
        if h in (0, 0xffffffff):
            break
    return r


ende = time.monotonic() + float(sys.argv[1])
alt = {}
while time.monotonic() < ende:
    for n, g in G.items():
        s = stand(lies(g))
        v = alt.get(n)
        if s != v:
            t = time.clock_gettime(time.CLOCK_MONOTONIC)
            if s is None:
                print("%10.3f %s nicht erreichbar" % (t, n), flush=True)
            else:
                print("%10.3f %s" % (t, n), "  ".join("%s %s" % (k, x) for k, x in s.items()
                                                      if not v or v.get(k) != x), flush=True)
            alt[n] = s
    time.sleep(0.02)
