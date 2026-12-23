#!/usr/bin/env python3
"""Zeitliches Rauschen der GN1 aus RAW-Paaren (SGBRG10 CSI2P 2032x1536), wie K.5d."""
import sys, glob, os
import numpy as np

W, H, STRIDE = 2032, 1536, 2544
BLACK, WHITE = 64.0, 1023.0

def lade(p):
    b = np.fromfile(p, np.uint8).reshape(H, STRIDE)[:, :W * 5 // 4].reshape(H, W // 4, 5).astype(np.uint16)
    out = np.empty((H, W // 4, 4), np.uint16)
    for i in range(4):
        out[:, :, i] = (b[:, :, i] << 2) | ((b[:, :, 4] >> (2 * i)) & 3)
    return out.reshape(H, W).astype(np.float64)

def sigma(a, b, kanal):
    y, x = kanal
    a = a[y::2, x::2]; b = b[y::2, x::2]
    d = a - b
    # Flimmern/Zeilenrauschen je 32-px-Stück abziehen
    h, w = d.shape
    w32 = w // 16 * 16
    seg = d[:, :w32].reshape(h, w32 // 16, 16)
    d = (seg - np.median(seg, axis=2, keepdims=True)).reshape(h, w32)
    m = ((a + b) / 2)[:, :w32]
    v = (m - BLACK) / (WHITE - BLACK)
    erg = []
    kanten = [0, .005, .01, .02, .04, .07, .1, .15, .2, .3, .4, .55, .7, .85]
    for lo, hi in zip(kanten[:-1], kanten[1:]):
        sel = (v >= lo) & (v < hi)
        n = sel.sum()
        if n < 2000:
            continue
        dd = d[sel]
        s = 1.4826 * np.median(np.abs(dd - np.median(dd))) / np.sqrt(2) / (WHITE - BLACK)
        # Korrektur: Median über 16 Werte abgezogen -> Varianz x 15/16
        s /= np.sqrt(15 / 16)
        erg.append((v[sel].mean(), s, n))
    return erg

ordner = sys.argv[1]
for code in (32, 64, 128, 256, 512):
    f = sorted(glob.glob(os.path.join(ordner, f'g{code}-*.bin')))
    a, b = lade(f[0]), lade(f[1])
    G = code / 32
    print(f'G {G:g}: Mittel {((a - BLACK) / (WHITE - BLACK)).mean():.3f}')
    for name, k in (('Gb', (0, 0)), ('B', (0, 1)), ('R', (1, 0)), ('Gr', (1, 1))):
        werte = sigma(a, b, k)
        print(f'  {name:2s} ' + ' '.join(f'{v:.3f}:{s:.4f}' for v, s, n in werte))
