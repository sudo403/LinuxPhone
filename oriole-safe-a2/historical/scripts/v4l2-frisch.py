#!/usr/bin/env python3
"""Kamera K.4: Videoknoten im Dauerbetrieb prüfen (mmap, ohne Fremdpakete).

Nullt vor jedem QBUF Anfang und Ende des Puffers und prüft nach DQBUF, ob
die DMA beides neu geschrieben hat (Sensor-Testbild PN9 = keine Nullbytes).
Meldet Bildrate, Sequenzlücken und „alte“ Puffer.

  v4l2-frisch.py /dev/video0 [bilder] [puffer] [--halten N]

--halten N: N Puffer nie zurückgeben (Treiber muss dann verwerfen).
--nachpruefen: jeden geholten Puffer 100 ms halten und prüfen, ob die DMA
  nach der Rückgabe noch hineinschreibt (Adresse zu spät neu geladen).
Lokal für das Pixel 6.
"""
import fcntl
import mmap
import os
import struct
import sys
import time

REQBUFS, QUERYBUF, QBUF, DQBUF = 0xC0145608, 0xC0585609, 0xC058560F, 0xC0585611
STREAMON, STREAMOFF, G_FMT = 0x40045612, 0x40045613, 0xC0D05604
CAPTURE, MMAP = 1, 1
PROBE = 4096                      # so viele Bytes am Anfang und Ende prüfen


def buf(index=0):
    b = bytearray(88)
    struct.pack_into('<II', b, 0, index, CAPTURE)
    struct.pack_into('<I', b, 60, MMAP)
    return b


def main():
    dev = sys.argv[1]
    frames = int(sys.argv[2]) if len(sys.argv) > 2 else 100
    nbuf = int(sys.argv[3]) if len(sys.argv) > 3 else 4
    hold = int(sys.argv[sys.argv.index('--halten') + 1]) if '--halten' in sys.argv else 0
    recheck = '--nachpruefen' in sys.argv
    fd = os.open(dev, os.O_RDWR)
    f = bytearray(208)
    struct.pack_into('<I', f, 0, CAPTURE)
    fcntl.ioctl(fd, G_FMT, f)
    w, h, pix, _, bpl, size = struct.unpack_from('<IIIIII', f, 8)
    print(f'Format {w}x{h} {pix.to_bytes(4, "little").decode()} bpl {bpl} Größe {size}')
    rb = bytearray(struct.pack('<IIII', nbuf, CAPTURE, MMAP, 0) + bytes(4))
    fcntl.ioctl(fd, REQBUFS, rb)
    nbuf = struct.unpack_from('<I', rb, 0)[0]
    maps = []
    for i in range(nbuf):
        b = buf(i)
        fcntl.ioctl(fd, QUERYBUF, b)
        off, length = struct.unpack_from('<I', b, 64)[0], struct.unpack_from('<I', b, 72)[0]
        maps.append(mmap.mmap(fd, length, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE, offset=off))
    for i in range(nbuf):
        maps[i][:PROBE] = bytes(PROBE)
        maps[i][size - PROBE:size] = bytes(PROBE)
        if i >= hold:
            fcntl.ioctl(fd, QBUF, buf(i))
    fcntl.ioctl(fd, STREAMON, struct.pack('<I', CAPTURE))
    t0 = time.monotonic()
    last_seq, gaps, stale, late = None, 0, 0, 0
    stale_seqs = []
    for _ in range(frames):
        b = buf()
        fcntl.ioctl(fd, DQBUF, b)
        i = struct.unpack_from('<I', b, 0)[0]
        seq = struct.unpack_from('<I', b, 56)[0]
        m = maps[i]
        if not any(m[:PROBE]) or not any(m[size - PROBE:size]):
            stale += 1
            stale_seqs.append((seq, i, 'A' if not any(m[:PROBE]) else '', 'E' if not any(m[size - PROBE:size]) else ''))
        if last_seq is not None and seq != last_seq + 1:
            gaps += seq - last_seq - 1
        last_seq = seq
        m[:PROBE] = bytes(PROBE)
        m[size - PROBE:size] = bytes(PROBE)
        if recheck:
            time.sleep(0.1)
            if any(m[:PROBE]) or any(m[size - PROBE:size]):
                late += 1
        fcntl.ioctl(fd, QBUF, buf(i))
    dt = time.monotonic() - t0
    fcntl.ioctl(fd, STREAMOFF, struct.pack('<I', CAPTURE))
    print(f'{frames} Bilder in {dt:.2f} s = {frames / dt:.1f} fps, letzte Sequenz {last_seq}, '
          f'übersprungen {gaps}, nicht neu beschrieben {stale}'
          + (f', nach Rückgabe beschrieben {late}' if recheck else ''))
    if stale_seqs:
        print('nicht neu (Sequenz, Puffer, A=Anfang/E=Ende leer):', stale_seqs[:20])
    return 1 if stale or late else 0


if __name__ == '__main__':
    sys.exit(main())
