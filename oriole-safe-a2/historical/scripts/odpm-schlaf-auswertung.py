#!/usr/bin/env python3
"""odpm-schlaf-auswertung.py <odpm-schlaf.log>: reine Schlafleistung je PMIC-Schiene aus den Läufen von
scripts/odpm-schlaf.sh. Je Satz zwei Fenster (kurz/lang) mit gleicher Wachzeit davor und danach; die
Differenz der Energien geteilt durch die Differenz der Fensterlängen ist die Leistung im Schlaf.
Fensterlänge = Abtastungen des jeweiligen PMIC / 125 Hz. Schienen, die in mehreren Sätzen stehen, werden gemittelt.
Hinweis: Die Messer sitzen an den PMIC-Ausgängen. LDOs hängen an Bucks (z. B. an S8M/S9M/S3S/S6S/S7S/BB),
ihre Leistung steckt dort noch einmal drin – die Summe aller Kanäle zählt also doppelt; die Bucks allein
(plus LDOs direkt an der Systemschiene) ergeben die Last am Akku, ohne Wandlerverluste.
"""
import re, sys, collections

laeufe = {}   # (satz, dauer) -> {"ok": bool, "kopf": str, "k": {(pmic, kanal): (name, mW)}, "t": {pmic: s}}
akt = None
for z in open(sys.argv[1], encoding="utf-8", errors="replace"):
    m = re.match(r"--- Satz (\d+) Dauer (\d+): (.*)", z)
    if m:
        akt = laeufe[(int(m[1]), int(m[2]))] = {"kopf": m[3], "k": {}, "t": {},
            "ok": "(deep)" in m[3] and "MIF-Aus +1" in m[3] and "hsi0 off-0" in m[3]}
        continue
    if akt is None:
        continue
    m = re.match(r"([ms]):(\S+)\s+(\S.*?)\s+([\d.]+) mW", z)
    if m:
        akt["k"][(m[1], m[2])] = (m[3], float(m[4]))
    m = re.match(r"([ms]): (\d+) Abtastungen", z)
    if m:
        akt["t"][m[1]] = int(m[2]) / 125.0

werte = collections.defaultdict(list); namen = {}
for satz in sorted({s for s, _ in laeufe}):
    d = sorted(x for s, x in laeufe if s == satz)
    if len(d) < 2:
        print(f"Satz {satz}: nur ein Fenster – übersprungen"); continue
    a, b = laeufe[(satz, d[0])], laeufe[(satz, d[-1])]
    for n, l in ((d[0], a), (d[-1], b)):
        print(f"Satz {satz} Dauer {n}: {'gültig' if l['ok'] else 'UNGÜLTIG'} – {l['kopf'].strip()}")
    if not (a["ok"] and b["ok"]):
        continue
    for key, (name, pb) in b["k"].items():
        if key not in a["k"] or key[0] not in a["t"] or key[0] not in b["t"]:
            continue
        ta, tb = a["t"][key[0]], b["t"][key[0]]
        werte[key].append((pb * tb - a["k"][key][1] * ta) / (tb - ta)); namen[key] = name

def ordnung(key):
    art = {"B": 0, "L": 1}.get(key[1][0], 2)       # V…: externe Kanäle (Satz 6), nicht in den Summen
    zahl = re.sub(r"\D", "", key[1])
    return (key[0], art, int(zahl) if zahl else 99, key[1])

print("\nSchlafleistung je Schiene (mW), Mittel über die Sätze:")
summe = {"m": [0.0, 0.0], "s": [0.0, 0.0]}
for key in sorted(werte, key=ordnung):
    v = werte[key]; mw = sum(v) / len(v)
    if key[1][0] in "BL":
        summe[key[0]][0 if key[1][0] == "B" else 1] += mw
    streu = f"  ({', '.join('%.2f' % x for x in v)})" if len(v) > 1 else ""
    print(f"  {key[0]}:{key[1]:4s} {namen[key]:22s} {mw:8.2f}{streu}")
for p, (bu, ld) in summe.items():
    print(f"PMIC {p}: Bucks {bu:.1f} mW, LDOs {ld:.1f} mW")
