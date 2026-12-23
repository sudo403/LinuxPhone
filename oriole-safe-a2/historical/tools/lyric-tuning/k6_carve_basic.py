#!/usr/bin/env python3
"""K.6a: gHAWB-„basic“-Tabellen (ghawb.tuning.BasicTuningTable) aus libg3a.so herausschneiden.

  python3 -I k6_carve_basic.py <libg3a.so> <ausgabeordner> [namensfilter]

carve.py findet nur die *_color_control-Blöcke. Die basic-Tabellen tragen ihren Namen im Feld 20 (`filename`,
Tag 0xA2 0x01). Gesucht werden rückwärts (bis zum Ende des vorigen ghawb-Namens) alle Starts, ab denen sich die
Felder in aufsteigender Nummer (so serialisiert protobuf C++) mit passendem Drahttyp bis genau zum Namen lesen
lassen; kürzere Ketten innerhalb der Tabelle passen auch, deshalb gilt der **früheste** Start. Danach wird vorwärts
weitergelesen, solange die Feldnummern aufsteigen (Feld 21 `device_label` folgt nach dem Namen).
Gegenprobe: die drei medusa-basic-Tabellen sind byte-gleich zu den früher (ISP-Spike) geschnittenen Dateien.
"""
import re
import sys

# Feldnummer → Drahttyp in BasicTuningTable (ghawb_tuning_schema.txt): sint32 = 0, Nachricht/String/Bytes = 2
DRAHT = {1: 0, 4: 0}
DRAHT.update({n: 2 for n in (2, 3, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25)})


def varint(b, i):
    r = s = 0
    while True:
        c = b[i]
        i += 1
        r |= (c & 0x7f) << s
        s += 7
        if not c & 0x80:
            return r, i


def feld(b, i):
    """Ein Feld ab i lesen → (Feldnummer, Ende) oder None, wenn es nicht zum Schema passt."""
    t, i = varint(b, i)
    fn, wt = t >> 3, t & 7
    if DRAHT.get(fn) != wt:
        return None
    if wt == 0:
        _, i = varint(b, i)
    else:
        n, i = varint(b, i)
        i += n
    return fn, i


def schneiden(b, pos, grenze):
    """pos = Beginn des filename-Feldes, grenze = frühester möglicher Start. Liefert (start, ende) oder None."""
    for s in range(grenze, pos):
        if b[s] not in (0x08, 0x12):  # erstes Feld: core_library_version (1) oder version (2)
            continue
        try:
            i, letzte = s, 0
            while i < pos:
                r = feld(b, i)
                if r is None or r[0] <= letzte or r[0] >= 20:
                    break
                letzte, i = r
            if i != pos:
                continue
            # ab dem Namen weiterlesen
            while i < len(b):
                r = feld(b, i)
                if r is None or r[0] <= letzte:
                    break
                letzte, i = r
            return s, i
        except IndexError:
            continue
    return None


def main(pfad, aus, filt=''):
    b = open(pfad, 'rb').read()
    namen = [m.end() for m in re.finditer(rb'ghawb_tuning_[a-z0-9_]+', b)]
    for m in re.finditer(rb'\xa2\x01([\x10-\x7f])(ghawb_tuning_[a-z0-9_]+?_basic)', b):
        if m.group(1)[0] != len(m.group(2)):
            continue
        name = m.group(2).decode()
        if filt not in name:
            continue
        grenze = max([e for e in namen if e <= m.start()] or [max(0, m.start() - 2_000_000)])
        r = schneiden(b, m.start(), grenze)
        if r is None:
            print('nicht gefunden', name)
            continue
        s, e = r
        with open(f'{aus}/{name}.pb', 'wb') as f:
            f.write(b[s:e])
        print(name, hex(s), e - s)


if __name__ == '__main__':
    main(*sys.argv[1:4])
