#!/usr/bin/env python3
# gnss-zaehl.py – Pixel 6 (lokal, G.3): liest NMEA am GPS-Socket mit und zählt
# Fix-Qualität (GGA) und Satelliten-Signalstärken (GSV). Hält die Kette dabei am Laufen.
# Aufruf als root: python3 gnss-zaehl.py [sekunden]   (Standard 180)
import collections, socket, sys, time

DAUER = float(sys.argv[1]) if len(sys.argv) > 1 else 180.0
c = socket.socket(socket.AF_UNIX)
c.connect('/run/gnss-share.sock')
c.settimeout(5)
puffer, t0 = b'', time.time()
qualitaet, erster_fix, beste = collections.Counter(), None, {}
while time.time() - t0 < DAUER:
    try:
        puffer += c.recv(65536)
    except socket.timeout:
        continue
    *zeilen, puffer = puffer.split(b'\n')
    for z in zeilen:
        f = z.decode(errors='replace').strip().split(',')
        if f[0].endswith('GGA') and len(f) > 7:
            qualitaet[f[6]] += 1
            if f[6] not in ('', '0') and erster_fix is None:
                erster_fix = time.time() - t0
        elif f[0].endswith('GSV'):
            s = f[4:]
            for i in range(0, len(s) - 3, 4):
                try:
                    schluessel = (f[0][1:3], s[i])
                    beste[schluessel] = max(beste.get(schluessel, 0), int(s[i + 3].split('*')[0]))
                except ValueError:
                    pass
print('GGA-Qualität:', dict(qualitaet), 'erster Fix nach',
      '%.0f s' % erster_fix if erster_fix is not None else '–')
print(len(beste), 'Satelliten mit Signal, beste:', sorted(beste.values(), reverse=True)[:12])
