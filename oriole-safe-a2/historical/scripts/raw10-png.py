#!/usr/bin/env python3
"""Gepacktes MIPI-RAW10 (4 Pixel in 5 Byte, Zeilen im Abstand `stride`) als PNG.

Kamera K.3: liest das Bild aus debugfs `gs101-csis/frame` und schreibt ein
8-Bit-Graustufen-PNG oder ein RGB-PNG in halber Auflösung (2×2-Bayer-Block
→ ein Pixel). Nur Standardbibliothek (zlib, struct).

  raw10-png.py frame.raw bild.png --breite 3280 --hoehe 2464 --stride 4112
               [--bayer RGGB] [--strecken]
  raw10-png.py --selbsttest

Lokal für das Pixel 6.
"""
import argparse
import struct
import sys
import zlib


def unpack_line(data, width):
    """Eine Zeile: je 5 Byte = 4 obere Bytes, dann die 4 × 2 unteren Bits."""
    out = []
    for i in range(0, width // 4 * 5, 5):
        b0, b1, b2, b3, lsb = data[i:i + 5]
        out += [b0 << 2 | lsb & 3, b1 << 2 | lsb >> 2 & 3,
                b2 << 2 | lsb >> 4 & 3, b3 << 2 | lsb >> 6 & 3]
    return out


def pack_line(pixels):
    out = bytearray()
    for i in range(0, len(pixels), 4):
        p = pixels[i:i + 4]
        out += bytes(v >> 2 for v in p)
        out.append(sum((v & 3) << (2 * k) for k, v in enumerate(p)))
    return bytes(out)


def to_gray(rows, lo=0, hi=1023):
    """10 Bit → 8 Bit; lo…hi wird auf 0…255 abgebildet (Vorgabe: v >> 2)."""
    span = hi - lo + 1
    return [[min(255, max(0, (v - lo) * 256 // span)) for v in r] for r in rows]


# Lage von R, B und den beiden G im 2×2-Block: (y, x)
BAYER = {
    'RGGB': ((0, 0), (1, 1), (0, 1), (1, 0)),
    'BGGR': ((1, 1), (0, 0), (0, 1), (1, 0)),
    'GRBG': ((0, 1), (1, 0), (0, 0), (1, 1)),
    'GBRG': ((1, 0), (0, 1), (0, 0), (1, 1)),
}


def to_rgb_half(rows, bayer):
    """Je 2×2-Block ein RGB-Pixel (8 Bit), G = Mittel der beiden G."""
    (ry, rx), (by, bx), (g1y, g1x), (g2y, g2x) = BAYER[bayer]
    out = []
    for y in range(0, len(rows) - 1, 2):
        r0, r1 = rows[y], rows[y + 1]
        blk = (r0, r1)
        line = []
        for x in range(0, len(r0) - 1, 2):
            g = (blk[g1y][x + g1x] + blk[g2y][x + g2x]) // 2
            line += [blk[ry][x + rx] >> 2, g >> 2, blk[by][x + bx] >> 2]
        out.append(line)
    return out


def subtract_black(rows, black):
    """Schwarzwert abziehen und den Rest wieder auf 0…1023 spreizen."""
    return [[max(0, v - black) * 1023 // (1023 - black) for v in r] for r in rows]


def white_balance(rgb_rows):
    """Gray-World: R und B so skalieren, dass ihr Mittel dem von G entspricht."""
    flat = [v for r in rgb_rows for v in r]
    mean = [max(1, sum(flat[c::3]) / (len(flat) // 3)) for c in range(3)]
    gain = (mean[1] / mean[0], 1.0, mean[1] / mean[2])
    return [[min(255, round(v * gain[i % 3])) for i, v in enumerate(r)] for r in rgb_rows]


def png_bytes(width, height, rows, channels):
    def chunk(kind, payload):
        return (struct.pack('>I', len(payload)) + kind + payload +
                struct.pack('>I', zlib.crc32(kind + payload) & 0xffffffff))
    ctype = {1: 0, 3: 2}[channels]
    raw = b''.join(b'\x00' + bytes(r[:width * channels]) for r in rows[:height])
    return (b'\x89PNG\r\n\x1a\n' +
            chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, ctype, 0, 0, 0)) +
            chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))


def selbsttest():
    row0 = [0, 1, 2, 3, 1023, 512, 256, 1]
    row1 = [4, 8, 16, 32, 64, 128, 256, 1000]
    packed0 = pack_line(row0)
    assert packed0 == bytes([0, 0, 0, 0, 0b11100100, 255, 128, 64, 0, 0b01000011]), packed0.hex()
    stride = 16                                  # 10 Byte Daten + 6 Byte Füllung
    raw = packed0 + bytes(6) + pack_line(row1) + bytes(6)
    rows = [unpack_line(raw[y * stride:(y + 1) * stride], 8) for y in range(2)]
    assert rows == [row0, row1], rows
    assert to_gray(rows)[0] == [0, 0, 0, 0, 255, 128, 64, 0]
    assert to_gray(rows, lo=0, hi=255)[1][:4] == [4, 8, 16, 32]
    rgb = to_rgb_half(rows, 'RGGB')              # R=p00, G=(p01+p10)/2, B=p11
    assert rgb[0][:3] == [0 >> 2, ((1 + 4) // 2) >> 2, 8 >> 2], rgb[0][:3]
    assert rgb[0][3:6] == [2 >> 2, ((3 + 16) // 2) >> 2, 32 >> 2], rgb[0][3:6]
    assert rgb[0][9:12] == [256 >> 2, ((1 + 256) // 2) >> 2, 1000 >> 2], rgb[0][9:12]
    rgb = to_rgb_half(rows, 'BGGR')
    assert rgb[0][:3] == [8 >> 2, ((1 + 4) // 2) >> 2, 0 >> 2], rgb[0][:3]
    # Gray-World: R und B auf das Mittel von G skaliert, auf 255 begrenzt
    assert white_balance([[100, 50, 25, 100, 50, 25]]) == [[50, 50, 50, 50, 50, 50]]
    assert white_balance([[200, 100, 100, 0, 100, 100]]) == [[200, 100, 100, 0, 100, 100]]
    assert white_balance([[10, 200, 2, 10, 200, 1]])[0][2] == 255   # B × 133 begrenzt
    assert subtract_black([[64, 70, 1023, 10]], 64) == [[0, 6, 1023, 0]]
    png = png_bytes(8, 2, to_gray(rows), 1)
    assert png[:8] == b'\x89PNG\r\n\x1a\n'
    w, h, depth, ctype = struct.unpack('>IIBB', png[16:26])
    assert (w, h, depth, ctype) == (8, 2, 8, 0), (w, h, depth, ctype)
    idat = png[png.index(b'IDAT') + 4:png.index(b'IEND') - 8]
    assert zlib.decompress(idat) == b'\x00' + bytes(to_gray(rows)[0]) + b'\x00' + bytes(to_gray(rows)[1])
    print('Selbsttest ok')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('eingabe', nargs='?')
    ap.add_argument('ausgabe', nargs='?')
    ap.add_argument('--breite', type=int, default=3280)
    ap.add_argument('--hoehe', type=int, default=2464)
    ap.add_argument('--stride', type=int)
    ap.add_argument('--bayer', choices=['RGGB', 'GRBG', 'GBRG', 'BGGR'])
    ap.add_argument('--strecken', action='store_true', help='1 %%…99 %%-Bereich auf 0…255 spreizen')
    ap.add_argument('--schwarz', type=int, default=0, help='Schwarzwert abziehen (IMX355: 64)')
    ap.add_argument('--weissabgleich', action='store_true', help='Gray-World (nur mit --bayer)')
    ap.add_argument('--selbsttest', action='store_true')
    a = ap.parse_args()
    if a.selbsttest:
        selbsttest()
        return
    if not a.eingabe or not a.ausgabe:
        ap.error('Eingabe und Ausgabe fehlen')
    stride = a.stride or (a.breite * 10 // 8 + 15) // 16 * 16
    data = open(a.eingabe, 'rb').read()
    height = min(a.hoehe, len(data) // stride)
    rows = [unpack_line(data[y * stride:y * stride + stride], a.breite) for y in range(height)]
    if a.schwarz:
        rows = subtract_black(rows, a.schwarz)
    lo, hi = 0, 1023
    if a.strecken:
        vals = sorted(v for r in rows[::max(1, height // 64)] for v in r[::7])
        lo, hi = vals[len(vals) // 100], max(vals[len(vals) * 99 // 100], vals[len(vals) // 100] + 1)
    if a.bayer:
        if a.strecken:
            rows = [[min(1023, max(0, (v - lo) * 1023 // (hi - lo))) for v in r] for r in rows]
        rows = to_rgb_half(rows, a.bayer)
        if a.weissabgleich:
            rows = white_balance(rows)
        png = png_bytes(a.breite // 2, height // 2, rows, 3)
    else:
        png = png_bytes(a.breite, height, to_gray(rows, lo, hi), 1)
    open(a.ausgabe, 'wb').write(png)
    print(f'{a.ausgabe}: {height} Zeilen, Bereich {lo}…{hi}')


if __name__ == '__main__':
    sys.exit(main())
