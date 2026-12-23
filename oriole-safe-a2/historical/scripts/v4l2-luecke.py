#!/usr/bin/env python3
"""Kamera K.4-Diagnose: wie viele Zeilen stehen beim DQBUF im Puffer, und schreibt
die DMA danach noch hinein? Puffer vor jedem QBUF ganz nullen (Testbild PN9).

  v4l2-luecke.py /dev/video0 [bilder] [halten_ms]
"""
import fcntl, mmap, os, struct, sys, time

REQBUFS, QUERYBUF, QBUF, DQBUF = 0xC0145608, 0xC0585609, 0xC058560F, 0xC0585611
STREAMON, STREAMOFF, G_FMT = 0x40045612, 0x40045613, 0xC0D05604


def buf(i=0):
    b = bytearray(88)
    struct.pack_into('<II', b, 0, i, 1)
    struct.pack_into('<I', b, 60, 1)
    return b


def zeilen(m, bpl, h):
    """Anzahl geschriebener Zeilen von oben (binäre Suche, Stichproben je Zeile)."""
    def da(y):
        return any(m[y * bpl:y * bpl + bpl - 64:97])
    lo, hi = 0, h          # [0, lo) geschrieben, [hi, h) nicht
    while lo < hi:
        mid = (lo + hi) // 2
        if da(mid):
            lo = mid + 1
        else:
            hi = mid
    return lo


def main():
    frames = int(sys.argv[2]) if len(sys.argv) > 2 else 120
    hold = (int(sys.argv[3]) if len(sys.argv) > 3 else 20) / 1000
    fd = os.open(sys.argv[1], os.O_RDWR)
    f = bytearray(208)
    struct.pack_into('<I', f, 0, 1)
    fcntl.ioctl(fd, G_FMT, f)
    w, h, _, _, bpl, size = struct.unpack_from('<IIIIII', f, 8)
    rb = bytearray(struct.pack('<IIII', 4, 1, 1, 0) + bytes(4))
    fcntl.ioctl(fd, REQBUFS, rb)
    maps = []
    for i in range(4):
        b = buf(i)
        fcntl.ioctl(fd, QUERYBUF, b)
        off, ln = struct.unpack_from('<I', b, 64)[0], struct.unpack_from('<I', b, 72)[0]
        m = mmap.mmap(fd, ln, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE, offset=off)
        m[:size] = bytes(size)
        maps.append(m)
        fcntl.ioctl(fd, QBUF, buf(i))
    fcntl.ioctl(fd, STREAMON, struct.pack('<I', 1))
    res = []
    for _ in range(frames):
        b = buf()
        fcntl.ioctl(fd, DQBUF, b)
        i = struct.unpack_from('<I', b, 0)[0]
        seq = struct.unpack_from('<I', b, 56)[0]
        m = maps[i]
        l1 = zeilen(m, bpl, h)
        time.sleep(hold)
        l2 = zeilen(m, bpl, h)
        res.append((seq, i, l1, l2))
        m[:size] = bytes(size)
        fcntl.ioctl(fd, QBUF, buf(i))
    fcntl.ioctl(fd, STREAMOFF, struct.pack('<I', 1))
    voll = sum(1 for r in res if r[2] == h)
    nach = [r for r in res if r[3] != r[2]]
    teil = [r for r in res if r[2] != h]
    print(f'{w}x{h} bpl {bpl}: {len(res)} Bilder, vollständig {voll}, unvollständig {len(teil)}, '
          f'danach weiter beschrieben {len(nach)}')
    print('unvollständig (seq, puffer, zeilen beim DQBUF, zeilen nach halten):', teil[:25])


if __name__ == '__main__':
    main()
