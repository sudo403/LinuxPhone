#!/usr/bin/env python3
"""K.5a: Vignettierungstabellen (LSC) der Front-Abstimmung herausziehen.

  python3 -I k5a_lsc.py <front_tuning_full.txt> <ausgabe.json>

Schreibt alle Tabellen mit ihren Knotenbereichen (obere Ebene, untere Ebene) als JSON und gibt eine Übersicht aus
(Mitte, Ecken, Verhältnis R/G und B/G in den Ecken).

K.6c: Bei der Hauptkamera (nagual) liegen über BV/CCT noch die Ebenen EXPOSURE_TIME_MSECS und LED. Dort wird der
Zweig gewählt, der für uns gilt (WAHL: Belichtung ≤ 66,7 ms wie unsere längste Bilddauer, LED/Taschenlampe aus);
ab der BV-Ebene geht es wie bei Front und Ultraweit weiter. Steht BV schon oben, ändert sich nichts.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pbtext  # noqa: E402

# Ebenen oberhalb von BV und der Wert, dessen Knoten genommen wird
WAHL = {'EXPOSURE_TIME_MSECS': 66.667, 'LED': 0.0}


def eins(knoten, name, vorgabe=None):
    w = knoten.get(name)
    return w[0] if w else vorgabe


def bv_ebene(ebene):
    """Von oben bis zur BV-Ebene absteigen (WAHL je Ebene); fehlende untere Grenze = −∞."""
    while eins(ebene, 'type') != 'BV':
        typ = eins(ebene, 'type')
        wert = WAHL[typ]
        for n in ebene.get('nodes', []):
            unten = eins(n, 'lower')
            if (unten is None or unten <= wert) and wert <= eins(n, 'upper'):
                print(f'{typ}: Knoten {unten}..{eins(n, "upper")} (Wahl {wert})')
                ebene = eins(n, 'child_level')
                break
        else:
            raise SystemExit(f'{typ}: kein Knoten für {wert}')
    return ebene


def main(eingabe, ausgabe):
    wurzel = pbtext.lies(eingabe)
    tts = eins(eins(wurzel, 'tuning_tree_set'), '[apcamera.whitechapel.TuningTreeSet]')
    lsc = eins(tts, 'lsc')
    top = bv_ebene(eins(lsc, 'dynamic_top_level'))
    print('obere Ebene:', eins(top, 'type'))
    tabellen = []
    for n in top.get('nodes', []):
        kind = eins(n, 'child_level')
        print(f'  Knoten {eins(n, "lower")}..{eins(n, "upper")}  untere Ebene: {eins(kind, "type")}')
        for k in kind.get('nodes', []):
            dp = eins(eins(k, 'dynamic_param'), '[apcamera.whitechapel.LscDynamicParam]')
            t = eins(dp, 'lsc_tables')
            b, h = eins(t, 'width'), eins(t, 'height')
            kan = {c: eins(t, f'lsc_grid_gain_{c}') for c in ('r', 'gr', 'gb', 'b')}
            tabellen.append({'oben': [eins(n, 'lower'), eins(n, 'upper')],
                             'unten': [eins(k, 'lower'), eins(k, 'upper')],
                             'breite': b, 'hoehe': h, **kan})

            def wert(c, x, y):
                return kan[c][y * b + x]
            mx, my = b // 2, h // 2
            g = (wert('gr', mx, my) + wert('gb', mx, my)) / 2
            ecke = [(0, 0), (b - 1, 0), (0, h - 1), (b - 1, h - 1)]
            eg = [(wert('gr', x, y) + wert('gb', x, y)) / 2 for x, y in ecke]
            print(f'    {eins(k, "lower")}..{eins(k, "upper")}: Mitte R {wert("r", mx, my):.3f} G {g:.3f} '
                  f'B {wert("b", mx, my):.3f} | Ecken G '
                  + ' '.join(f'{v:.2f}' for v in eg)
                  + ' | Ecke R/G ' + ' '.join(f'{wert("r", x, y) / v:.3f}' for (x, y), v in zip(ecke, eg))
                  + ' B/G ' + ' '.join(f'{wert("b", x, y) / v:.3f}' for (x, y), v in zip(ecke, eg)))
    sp = eins(eins(lsc, 'static_param'), '[apcamera.whitechapel.LscStaticParam]')
    print('static: enable_alsc', eins(sp, 'enable_alsc'), 'enable_dysco', eins(sp, 'enable_dysco'))
    with open(ausgabe, 'w') as f:
        json.dump(tabellen, f)
    print(len(tabellen), 'Tabellen →', ausgabe)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
