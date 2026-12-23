#!/bin/sh
# schlafbilanz.sh [seit] [bis]: Schlaf- und Wachbilanz im Akkubetrieb aus dem Journal des
# Einschlafdienstes (ab Gerät r41: die Zeile „aufgewacht“ trägt „[balance t0 q0 k0 t1 q1 k1]“ =
# Zeit seit Start in s, Coulomb-Zähler in mAh und Kabel 0/1 bei pre und post des Schlaf-Hooks).
# seit/bis wie journalctl --since/--until (Vorgabe: letzte 24 h). Läuft auf dem Rechner, liest
# per SSH (HANDY=… überschreibt das Ziel). Wachzeit = Spanne zwischen zwei Schlafphasen
# (post → nächstes pre) im selben Start, beide Enden ohne Kabel. Auflösung des Zählers 1 mAh
# je Phasengrenze; Phasen unter 10 min zählen mit, tragen aber kaum zur Genauigkeit bei.
HANDY=${HANDY:-user@172.16.42.1}
SEIT=${1:--24h}
ssh -o ConnectTimeout=5 "$HANDY" journalctl -u oriole-suspend --since "\"$SEIT\"" \
	${2:+--until "\"$2\""} -o short-iso --no-pager | python3 -c '
import re, sys
phasen = []
for zeile in sys.stdin:
	m = re.search(r"\[balance (\S+) (\S+) (\S+) (\S+) (\S+) (\S+)\]", zeile)
	if m:
		t0, q0, k0, t1, q1, k1 = m.groups()
		phasen.append((zeile[:19], float(t0), int(q0), k0, float(t1), int(q1), k1))
if not phasen:
	sys.exit("keine Bilanz-Zeilen (Gerät ab r41, Zeitraum?)")
s_t = s_q = w_t = w_q = 0.0
n_s = n_w = 0
lang = []
for i, (wann, t0, q0, k0, t1, q1, k1) in enumerate(phasen):
	if k0 == k1 == "0" and t1 > t0:
		s_t += t1 - t0; s_q += q0 - q1; n_s += 1
		if t1 - t0 >= 1800:
			lang.append((wann, (t1 - t0) / 3600, q0 - q1))
	if i + 1 < len(phasen):
		_, nt0, nq0, nk0 = phasen[i + 1][:4]
		if k1 == nk0 == "0" and nt0 >= t1:	# nt0 < t1: dazwischen neu gestartet
			w_t += nt0 - t1; w_q += q1 - nq0; n_w += 1
def zeile(name, t, q, n):
	strom = f"{q * 3600 / t:5.1f} mA" if t > 0 else "    –   "
	print(f"{name:7} {t / 3600:7.2f} h  {q:6.0f} mAh  {strom}  ({n} Spannen)")
print(f"Zeitraum {phasen[0][0]} … {phasen[-1][0]}, {len(phasen)} Schlafphasen")
zeile("Schlaf", s_t, s_q, n_s)
zeile("wach", w_t, w_q, n_w)
zeile("gesamt", s_t + w_t, s_q + w_q, n_s + n_w)
if lang:
	print("Schlafphasen ab 30 min (Ende, Dauer, mAh, mA):")
	for wann, h, q in lang:
		print(f"  {wann}  {h:5.2f} h  {q:4d} mAh  {q / h:5.1f} mA")
'
