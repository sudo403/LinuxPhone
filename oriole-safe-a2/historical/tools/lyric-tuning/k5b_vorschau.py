#!/usr/bin/env python3
# Aufruf: python3 -I k5b_vorschau.py look.json bild-xrgb8888.bin ausgabe.png "<Bereichsanfang der CLUT-Tabelle>"
# Vorschau: r8-Ausgabe (Gamma 2,2) linearisieren, Androids Tonkurve und CLUT anwenden
import json, sys
import numpy as np
from PIL import Image
d = json.load(open(sys.argv[1]))
w, h = 1920, 1080
raw = np.fromfile(sys.argv[2], dtype=np.uint8).reshape(h, w, 4)[:, :, [2, 1, 0]].astype(np.float32) / 255
lin = raw ** 2.2
gx = np.array(d['gamma']['static']['gamma_x'][0]); gy = np.array(d['gamma']['dynamic'][0]['param']['gamma_r'][0])
tone = np.interp(lin, gx, gy)
tab = [e for e in d['clut']['dynamic'] if e['bereich'].startswith(sys.argv[4])][0]
N = 17
lu = np.array(tab['param']['lut_u'][0]).reshape(N, N, N)   # [R][G][B], B schnell
lv = np.array(tab['param']['lut_v'][0]).reshape(N, N, N)
def tri(lut, p):
    f = np.clip(p, 0, 1) * (N - 1); i = np.minimum(f.astype(int), N - 2); t = f - i
    r, g, b = i[..., 0], i[..., 1], i[..., 2]; tr, tg, tb = t[..., 0], t[..., 1], t[..., 2]
    c = lambda dr, dg, db: lut[r + dr, g + dg, b + db]
    c00 = c(0,0,0)*(1-tb) + c(0,0,1)*tb; c01 = c(0,1,0)*(1-tb) + c(0,1,1)*tb
    c10 = c(1,0,0)*(1-tb) + c(1,0,1)*tb; c11 = c(1,1,0)*(1-tb) + c(1,1,1)*tb
    return (c00*(1-tg) + c01*tg)*(1-tr) + (c10*(1-tg) + c11*tg)*tr
u = tri(lu, tone); v = tri(lv, tone)
y = tone @ np.array([0.299, 0.587, 0.114])
out = np.stack([y + 1.402*v, y - 0.344136*u - 0.714136*v, y + 1.772*u], -1)
Image.fromarray((np.clip(out, 0, 1)*255 + 0.5).astype(np.uint8)).save(sys.argv[3])
# nur Tonkurve (ohne CLUT) zum Vergleich
Image.fromarray((np.clip(tone, 0, 1)*255 + 0.5).astype(np.uint8)).save(sys.argv[3].replace('.png', '-nurkurve.png'))
print('ok', sys.argv[3])
