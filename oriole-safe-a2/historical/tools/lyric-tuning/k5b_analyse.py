#!/usr/bin/env python3
# K.5a/b: Androids Tonkurve und CLUT auswerten (look.json aus k5b_look.py). Aufruf: python3 -I k5b_analyse.py look.json
import json, sys, math
d = json.load(open(sys.argv[1]))
# Tonkurve
g = d['gamma']
x = g['static']['gamma_x'][0]
y = g['dynamic'][0]['param']['gamma_r'][0]
def interp(xs, ys, t):
    for i in range(1, len(xs)):
        if t <= xs[i]:
            f = (t - xs[i-1]) / (xs[i] - xs[i-1]); return ys[i-1] + f * (ys[i] - ys[i-1])
    return ys[-1]
srgb = lambda t: 12.92*t if t <= 0.0031308 else 1.055*t**(1/2.4) - 0.055
print('Tonkurve (linear → Android | Gamma 2,2 | sRGB):')
for t in (0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.18, 0.3, 0.5, 0.75, 1.0):
    print(f'  {t:5.3f} → {interp(x, y, t):.3f} | {t**(1/2.2):.3f} | {srgb(t):.3f}')
print('  letzte x:', x[-3:], 'letzte y:', y[-3:])
# CLUT
N = 17
for e in d['clut']['dynamic']:
    lu, lv = e['param']['lut_u'][0], e['param']['lut_v'][0]
    best = None
    for order in ('B schnell', 'R schnell'):
        err = 0; gains = []; hues = []
        for i in range(N**3):
            a, b_, c = i // (N*N), (i // N) % N, i % N
            r, gg, b = (a/16, b_/16, c/16) if order == 'B schnell' else (c/16, b_/16, a/16)
            u0 = -0.168736*r - 0.331264*gg + 0.5*b
            v0 = 0.5*r - 0.418688*gg - 0.081312*b
            u, v = lu[i], lv[i]
            err += (u-u0)**2 + (v-v0)**2
            m0 = math.hypot(u0, v0)
            if m0 > 0.05:
                gains.append(math.hypot(u, v)/m0)
                dh = math.degrees(math.atan2(v, u) - math.atan2(v0, u0)); dh = (dh+180) % 360 - 180
                hues.append(dh)
        rms = math.sqrt(err/(N**3))
        if best is None or rms < best[0]:
            best = (rms, order, gains, hues)
    rms, order, gains, hues = best
    gains.sort(); hues.sort()
    q = lambda a, p: a[int(p*(len(a)-1))]
    print(f"{e['bereich']:32} Reihenfolge {order}, RMS-Abweichung {rms:.4f} | Sättigung Median {q(gains,.5):.3f} (10–90 %: {q(gains,.1):.3f}–{q(gains,.9):.3f}) | Farbton Median {q(hues,.5):+.1f}° (10–90 %: {q(hues,.1):+.1f}…{q(hues,.9):+.1f}°)")
