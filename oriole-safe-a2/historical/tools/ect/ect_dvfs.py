#!/usr/bin/env python3
"""DVFS-Block der Exynos-ECT (Bootloader-Image) ausgeben, Format nach Googles
soc/gs drivers/soc/google/ect_parser.c. Aufruf: ect_dvfs.py <bootloader.img> [domäne]"""
import struct, sys

d = open(sys.argv[1], 'rb').read()
base = d.find(b'PARA010')
want = sys.argv[2] if len(sys.argv) > 2 else None

def u32(o):
    return struct.unpack_from('<I', d, o)[0]

def string(o):
    n = u32(o) + 1
    s = d[o + 4:o + 4 + n].split(b'\0')[0].decode()
    return s, o + 4 + ((n + 3) & ~3)

nhdr = u32(base + 12)
o = base + 16
for _ in range(nhdr):
    name, o = string(o)
    off = u32(o); o += 4
    if name != 'DVFS':
        continue
    h = base + off
    ver, ndom = u32(h), u32(h + 8)
    p = h + 12
    doms = []
    for _ in range(ndom):
        dn, p = string(p)
        doms.append((dn, u32(p))); p += 4
    for dn, doff in doms:
        if want and dn != want:
            print(dn)
            continue
        q = h + doff
        mx, mn = u32(q), u32(q + 4); q += 8
        boot = res = -1
        if ver >= 2:
            boot, res = struct.unpack_from('<ii', d, q); q += 8
        mode = 1
        if ver >= 3:
            mode = u32(q); q += 4
        ncl, nlv = u32(q), u32(q + 4); q += 8
        clocks = []
        for _ in range(ncl):
            if mode == 2:
                clocks.append('0x%08x' % u32(q)); q += 4
            else:
                c, q = string(q); clocks.append(c)
        levels = [struct.unpack_from('<Ii', d, q + 8 * i) for i in range(nlv)]
        q += 8 * nlv
        print(f'== {dn}: max {mx} min {mn} boot {boot} resume {res} mode {mode}')
        for i, (lv, en) in enumerate(levels):
            vals = [u32(q + 4 * (i * ncl + j)) for j in range(ncl)]
            print(f'  L{i} {lv:>8} en={en} ' + ' '.join(f'{c}={v}' for c, v in zip(clocks, vals)))
