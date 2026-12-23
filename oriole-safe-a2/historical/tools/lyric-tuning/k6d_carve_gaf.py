#!/usr/bin/env python3
"""K.6d: gAF- und Aktor-Abstimmung (gaf_proto.GAfTuning, actuator.ActuatorTuning) aus libg3a.so herausschneiden.

  python3 -I k6d_carve_gaf.py <libg3a.so> <ausgabeordner>

Vorbild k6_carve_basic.py: Die Blobs tragen ihren Namen im Feld `filename` (GAfTuning Feld 7, ActuatorTuning
Feld 12). Rückwärts vom Namen wird der früheste Start gesucht, ab dem sich die Felder in nicht fallender Nummer mit
passendem Drahttyp lückenlos bis genau zum Namen lesen lassen. Danach wird vorwärts gelesen, solange die
Feldnummern nicht fallen (wiederholte Felder). Drahttypen aus dem Schema (gAF/tuning/gaf_tuning.proto, actuator_tuning.proto).
"""
import re
import sys

ARTEN = {
    # Name-Präfix: (Drahttypen je Feld, filename-Feld)
    'gaf_': ({1: 2, 2: 2, 3: 2, 4: 2, 5: 2, 7: 2, 8: 2, 9: 2}, 7),
    'actuator_tuning_': ({1: 0, 2: 2, 3: 2, 4: 5, 5: 0, 6: 0, 7: 0, 8: 0, 9: 2, 10: 2, 11: 2, 12: 2, 13: 2,
                          14: 2, 15: 0, 16: 0}, 12),
}


def varint(b, i):
    r = s = 0
    while True:
        c = b[i]
        i += 1
        r |= (c & 0x7f) << s
        s += 7
        if not c & 0x80:
            return r, i


def feld(b, i, draht):
    t, i = varint(b, i)
    fn, wt = t >> 3, t & 7
    if draht.get(fn) != wt:
        return None
    if wt == 0:
        _, i = varint(b, i)
    elif wt == 5:
        i += 4
    elif wt == 1:
        i += 8
    else:
        n, i = varint(b, i)
        i += n
    return fn, i


def schneiden(b, pos, grenze, draht, fname):
    for s in range(grenze, pos):
        try:
            i, letzte = s, 0
            while i < pos:
                r = feld(b, i, draht)
                if r is None or r[0] < letzte or r[0] >= fname:
                    break
                letzte, i = r
            if i != pos or s == pos:
                continue
            while i < len(b):
                r = feld(b, i, draht)
                if r is None or r[0] < letzte:
                    break
                letzte, i = r
            return s, i
        except IndexError:
            continue
    return None


def main(pfad, aus):
    b = open(pfad, 'rb').read()
    for praefix, (draht, fname) in ARTEN.items():
        tag = bytes([(fname << 3) | 2])
        for m in re.finditer(re.escape(tag) + rb'([\x05-\x7f])' + praefix.encode(), b):
            n = m.group(1)[0]
            name_b = b[m.start() + 2:m.start() + 2 + n]
            if not re.fullmatch(rb'[a-z0-9_]+', name_b):
                continue
            name = name_b.decode()
            r = schneiden(b, m.start(), max(0, m.start() - 400_000), draht, fname)
            if r is None:
                print('nicht gefunden', name)
                continue
            s, e = r
            with open(f'{aus}/{name}.pb', 'wb') as f:
                f.write(b[s:e])
            print(name, hex(s), e - s)


if __name__ == '__main__':
    main(*sys.argv[1:3])
