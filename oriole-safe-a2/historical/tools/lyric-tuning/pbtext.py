#!/usr/bin/env python3
"""Textausgabe von pbdec.py (protobuf-Textformat) in verschachtelte Python-Daten lesen.

Knoten werden zu dict mit Listen je Feldname, weil protobuf-Felder wiederholt sein können:
  {"bv_value": [{"bv_up": [1299], ...}], "region_list": [...]}
Zahlenfelder wie `ccm[9]: 1.0 0.0 …` werden zu einer Liste von Zahlen (Schlüssel ohne `[9]`).

Aufruf als Programm: Feldpfade mit Anzahl ausgeben (Überblick über eine Datei).
  python3 -I pbtext.py <datei.txt>
"""
import re
import sys

_FELD = re.compile(r'^([A-Za-z_][A-Za-z0-9_]*)(?:\[\d+\])?\s*:\s*(.*)$')


def _wert(text):
    teile = text.split()
    if len(teile) > 1:
        return [_zahl(t) for t in teile]
    return _zahl(text)


def _zahl(t):
    if t.startswith('"') and t.endswith('"'):
        return t[1:-1]
    try:
        return int(t)
    except ValueError:
        pass
    try:
        return float(t)
    except ValueError:
        return t


def lies(pfad):
    wurzel = {}
    stapel = [wurzel]
    with open(pfad, encoding='utf-8', errors='replace') as f:
        for zeile in f:
            z = zeile.strip()
            if not z:
                continue
            if z == '}':
                stapel.pop()
                continue
            if z.endswith('{'):
                name = z[:-1].strip()
                knoten = {}
                stapel[-1].setdefault(name, []).append(knoten)
                stapel.append(knoten)
                continue
            m = _FELD.match(z)
            if m:
                stapel[-1].setdefault(m.group(1), []).append(_wert(m.group(2)))
    return wurzel


def pfade(knoten, praefix='', zaehler=None):
    if zaehler is None:
        zaehler = {}
    for name, werte in knoten.items():
        p = f'{praefix}/{name}'
        zaehler[p] = zaehler.get(p, 0) + len(werte)
        for w in werte:
            if isinstance(w, dict):
                pfade(w, p, zaehler)
    return zaehler


if __name__ == '__main__':
    for p, n in pfade(lies(sys.argv[1])).items():
        print(f'{n:6d}  {p}')
