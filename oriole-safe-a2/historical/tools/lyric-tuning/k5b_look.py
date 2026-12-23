#!/usr/bin/env python3
"""Kamera-„Look“ der Front-Abstimmung (nach der CCM): gamma, clut, ltm, rgb_yuv kompakt ausgeben.

  python3 -I k5b_look.py <front_tuning_full.txt> [ausgabe.json]
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pbtext  # noqa: E402


def eins(knoten, name, vorgabe=None):
    w = knoten.get(name)
    return w[0] if w else vorgabe


def param(knoten, art):
    """dynamic_param/static_param enthalten genau ein [apcamera.whitechapel.<art>]."""
    return eins(knoten, f'[apcamera.whitechapel.{art}]')


def kurz(werte, n=12):
    if not isinstance(werte, list):
        return repr(werte)
    s = ' '.join(f'{w:g}' if isinstance(w, (int, float)) else str(w) for w in werte[:n])
    return f'[{len(werte)}] {s}{" …" if len(werte) > n else ""}'


def blaetter(dyn, art, pfad=''):
    """Alle Blätter (dynamic_param) eines dynamic_top_level mit ihren Knotenbereichen."""
    aus = []
    for n in dyn.get('nodes', []):
        bereich = f'{pfad}{eins(dyn, "type")} {eins(n, "lower")}..{eins(n, "upper")}'
        kind = eins(n, 'child_level')
        if kind:
            aus += blaetter(kind, art, bereich + ' / ')
        else:
            aus.append((bereich, param(eins(n, 'dynamic_param'), art)))
    return aus


def main(pfad, ausgabe=None):
    tts = eins(eins(pbtext.lies(pfad), 'tuning_tree_set'), '[apcamera.whitechapel.TuningTreeSet]')
    ergebnis = {}
    for block, art in (('gamma', 'Gamma'), ('clut', 'Clut'), ('ltm', 'Ltm'), ('rgb_yuv', 'RgbYuv'),
                       ('prc', 'Prc'), ('skind', 'Skind')):
        b = eins(tts, block)
        if not b:
            print(f'== {block}: fehlt')
            continue
        print(f'== {block}: enable={eins(b, "enable")}')
        sp = param(eins(b, 'static_param', {}), f'{art}StaticParam') or {}
        for k, v in sp.items():
            for i, w in enumerate(v):
                if isinstance(w, dict):
                    print(f'   static {k}[{i}]: ' + ', '.join(f'{kk}={kurz(vv[0])}' for kk, vv in w.items()))
                else:
                    print(f'   static {k}: {kurz(w)}')
        dyn = eins(b, 'dynamic_top_level')
        ergebnis[block] = {'static': sp, 'dynamic': []}
        if dyn:
            for bereich, dp in blaetter(dyn, f'{art}DynamicParam'):
                ergebnis[block]['dynamic'].append({'bereich': bereich, 'param': dp})
                felder = ', '.join(f'{k}={kurz(v[0], 8)}' for k, v in (dp or {}).items())
                print(f'   {bereich}: {felder[:400]}')
    if ausgabe:
        with open(ausgabe, 'w') as f:
            json.dump(ergebnis, f)
        print('→', ausgabe)


if __name__ == '__main__':
    main(*sys.argv[1:3])
