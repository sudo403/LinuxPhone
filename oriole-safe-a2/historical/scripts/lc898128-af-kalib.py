#!/usr/bin/env python3
"""K.6d: Fokus-Kalibrierung der Hauptkamera aus dem LC898128 (OIS, hsi2c_1 @0x24) NUR LESEN.

Ablauf exakt wie Googles Kamera-HAL (REA docs/kamera/k6/2026-10-25-k6d-af-rea.md §8):
Version prüfen, Hilfsprogramm in den Programmspeicher laden, Prüfsumme, Nutzerbereich in den Speicher laden,
dann Flash-Wörter über 0x5000/0x5001 lesen. Schreibzugriffe nur auf die Adressen der Lesefolge (Liste unten);
die Flash-/Schreibschutz-Register des Firmware-Updates werden nie berührt.

Die HAL kennt für „gargoyle-nagual“ zwei Layouts (liblyric_hwl.so, Deskriptoren 0x13a84f0/0x13a8510 und
0x13a8530). Beim Pixel 6 (Version 0x0901) liegen die Werte im Layout A; die Offsets von Layout B fallen hier
in die Schattierungstabelle des Moduls (Byte 0x0B8…0x79F). Ausgegeben werden beide.

Die Regler ldo1–3 (mit GN1/AK7377 geteilt) müssen an sein: während des Laufs z. B. per
  while true; do v4l2-ctl -d <ak7377-subdev> -c focus_absolute=0; sleep 0.5; done
Danach alle Nutzer loslassen, damit die Regler aus- und der Chip neu startet (OIS-Firmware).

Aufruf als root:  lc898128-af-kalib.py <hilfsprogramm.bin> [/dev/i2c-0] [--dump von bis]
  --dump: zusätzlich Flash-Wörter von…bis (hex, im Bereich 0x2000…0x27FF) ausgeben
Das Hilfsprogramm (1725 Byte, aus liblyric_hwl.so, SHA-256 2f5ad2a3…) liegt nicht im Repo.
"""
import ctypes
import fcntl
import hashlib
import os
import sys
import time

ADDR = 0x24
I2C_RDWR = 0x0707
I2C_M_RD = 0x0001
LOADER_SHA256 = '2f5ad2a352bc953453b2637f8c87271a4df16a2ac7d97dd4ede7235df3dae150'
CHECKSUM = bytes([0x00, 0x00, 0x78, 0x8F, 0xEB, 0x08, 0x2A, 0x89])

# Einzige erlaubte Schreibziele (RAM/Befehl bzw. IO-Register über 0xC000/0xD000)
RAM_WRITES = {0xC000, 0xD000, 0xE000, 0x3000, 0xF007, 0x5004, 0x5000}
CNT_WRITES = {0x4000, 0xF00E}
IO_WRITES = {0xE0701C, 0xD000AC}
IO_VERBOTEN = set(range(0xE07000, 0xE07019)) | {0xE07554, 0xE07AA8, 0xE074CC, 0xE07664, 0xE07CCC}


class Msg(ctypes.Structure):
    _fields_ = [('addr', ctypes.c_uint16), ('flags', ctypes.c_uint16),
                ('len', ctypes.c_uint16), ('buf', ctypes.c_void_p)]


class RdWr(ctypes.Structure):
    _fields_ = [('msgs', ctypes.POINTER(Msg)), ('nmsgs', ctypes.c_uint32)]


class Lc898128:
    def __init__(self, dev):
        self.fd = os.open(dev, os.O_RDWR)

    def _xfer(self, wbuf, rlen=0):
        w = ctypes.create_string_buffer(bytes(wbuf), len(wbuf))
        msgs = [Msg(ADDR, 0, len(wbuf), ctypes.cast(w, ctypes.c_void_p))]
        r = None
        if rlen:
            r = ctypes.create_string_buffer(rlen)
            msgs.append(Msg(ADDR, I2C_M_RD, rlen, ctypes.cast(r, ctypes.c_void_p)))
        arr = (Msg * len(msgs))(*msgs)
        data = RdWr(arr, len(msgs))
        fcntl.ioctl(self.fd, I2C_RDWR, data)
        return r.raw if r is not None else None

    def ram_write(self, a, v):
        if a not in RAM_WRITES:
            raise SystemExit(f'Schreiben nach 0x{a:04x} nicht erlaubt')
        self._xfer([a >> 8, a & 0xFF, (v >> 24) & 0xFF, (v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF])

    def ram_read(self, a):
        return int.from_bytes(self._xfer([a >> 8, a & 0xFF], 4), 'big')

    def io_write(self, r, v):
        if r in IO_VERBOTEN or r not in IO_WRITES:
            raise SystemExit(f'IO-Schreiben nach 0x{r:06x} nicht erlaubt')
        self.ram_write(0xC000, r)
        self.ram_write(0xD000, v)

    def io_read(self, r):
        self.ram_write(0xC000, r)
        return self.ram_read(0xD000)

    def cnt_write(self, r, data):
        if r not in CNT_WRITES:
            raise SystemExit(f'CntWrt nach 0x{r:04x} nicht erlaubt')
        self._xfer([r >> 8, r & 0xFF] + list(data))

    def cnt_read(self, r, n):
        return self._xfer([r >> 8, r & 0xFF], n)


def warte_null(chip, adresse, fehler):
    for _ in range(12):
        time.sleep(0.004)
        if chip.ram_read(adresse) == 0:
            return
    time.sleep(0.004)
    chip.io_write(0xE0701C, 2)
    raise SystemExit(f'Zeitüberschreitung an 0x{adresse:04x} (HAL-Fehler 0x{fehler:02x})')


def nutzerbereich_laden(chip, loader):
    v0, v8 = chip.ram_read(0x8000), chip.ram_read(0x8008)
    version = ((v0 >> 24) << 8) | ((v8 >> 8) & 0xFF)
    print(f'0x8000 = 0x{v0:08x}, 0x8008 = 0x{v8:08x}, Version 0x{version:04x}')
    if version not in (0x0101, 0x0901):
        raise SystemExit('unbekannte Version – Abbruch (HAL 0xF0)')
    if (v0 >> 16) & 0xFF != 0x17:
        raise SystemExit('Byte 2 von 0x8000 != 0x17 – Abbruch (HAL 1)')

    chip.ram_write(0xE000, 0)
    time.sleep(0.060)
    if chip.io_read(0xE050D4) != 0x0B:
        print('0xE050D4 != 0x0B, Rückfall wie HAL: 0xD000AC = 0x1400')
        chip.io_write(0xD000AC, 0x1400)
        time.sleep(0.060)
        if chip.io_read(0xE050D4) != 0x0B:
            raise SystemExit('0xE050D4 != 0x0B – Abbruch (HAL 2)')

    chip.io_write(0xE0701C, 0)
    chip.ram_write(0x3000, 0x00080000)
    for i in range(0, len(loader), 20):
        chip.cnt_write(0x4000, loader[i:i + 20])
    worte = len(loader) // 5
    chip.cnt_write(0xF00E, [worte >> 8, worte & 0xFF, 0, 0])
    warte_null(chip, 0x88, 0x21)
    summe = chip.cnt_read(0xF00E, 8)
    chip.io_write(0xE0701C, 2)
    if summe != CHECKSUM:
        raise SystemExit(f'Prüfsumme {summe.hex()} falsch – Abbruch (HAL 0x22)')

    chip.io_write(0xE0701C, 0)
    chip.ram_write(0xF007, 0)
    chip.ram_write(0x5004, 0)
    warte_null(chip, 0x5004, 0x10)
    chip.io_write(0xE0701C, 2)
    print('Nutzerbereich geladen')


def wort(chip, flash_addr):
    if flash_addr & 0xFFFFF800 != 0x2000:
        raise SystemExit('Flash-Adresse außerhalb 0x2000…0x27FF')
    chip.ram_write(0x5000, flash_addr * 4 - 0x8000)
    return chip.ram_read(0x5001)


def s16(v):
    return v - 0x10000 if v & 0x8000 else v


# Byte-Offsets im Abbild ab Wort 0x2200 (Layout-Eintrag der HAL, s16 big-endian)
LAYOUTS = {
    'A (0x13a84f0/0x13a8510, Wörter 0x2200…0x24E2)': {
        'infinity_up': 0x7A4, 'macro_up': 0x7AA, 'infinity_fwd': 0x7A6, 'macro_fwd': 0x7AC,
        'infinity_down': 0x7A8, 'macro_down': 0x7AE, 'af_sensitivity': 0x7BA},
    'B (0x13a8530, Wörter 0x2200…0x2528)': {
        'infinity_up': 0x79C, 'macro_up': 0x7A2, 'infinity_fwd': 0x79E, 'macro_fwd': 0x7A4,
        'infinity_down': 0x7A0, 'macro_down': 0x7A6, 'af_sensitivity': 0x7B2},
}


def feld(chip, cache, n):
    a = 0x2200 + n // 4
    if a not in cache:
        cache[a] = wort(chip, a)
    return s16((cache[a] >> (16 - 8 * (n % 4))) & 0xFFFF)


def main():
    loader = open(sys.argv[1], 'rb').read()
    if hashlib.sha256(loader).hexdigest() != LOADER_SHA256 or len(loader) != 1725:
        raise SystemExit('Hilfsprogramm passt nicht (SHA-256/Länge)')
    args = sys.argv[2:]
    dump = None
    if '--dump' in args:
        i = args.index('--dump')
        dump = (int(args[i + 1], 16), int(args[i + 2], 16))
        del args[i:i + 3]
    chip = Lc898128(args[0] if args else '/dev/i2c-0')
    nutzerbereich_laden(chip, loader)

    if dump:
        for a in range(dump[0], dump[1] + 1, 4):
            ws = [wort(chip, b) for b in range(a, min(a + 4, dump[1] + 1))]
            print(f'0x{a:04x} (Byte 0x{(a - 0x2200) * 4:03x}): ' + ' '.join(f'{w:08x}' for w in ws))

    cache = {}
    for name, layout in LAYOUTS.items():
        print(f'Layout {name}:')
        for k, n in layout.items():
            print(f'  {k:15s} {feld(chip, cache, n):6d}   (Byte 0x{n:03x})')


if __name__ == '__main__':
    main()
