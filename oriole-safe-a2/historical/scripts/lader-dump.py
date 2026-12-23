#!/usr/bin/env python3
# Liest den Laderblock des MAX77759 (I²C-Adresse 0x69, Register 0xB0–0xCF) roh, nur lesend.
# Jedes Register in EINER Transaktion (I2C_RDWR) – getrennte Zugriffe (Adresse schreiben, dann lesen)
# liefern falsche Werte, sobald der Kerneltreiber dazwischen selbst zugreift (Befund 2026-11-13).
import ctypes, fcntl, glob, os
BUS = '/dev/i2c-' + os.path.basename(glob.glob('/sys/bus/i2c/devices/*-0069')[0]).split('-')[0]
class Msg(ctypes.Structure):
    _fields_ = [('addr', ctypes.c_uint16), ('flags', ctypes.c_uint16), ('len', ctypes.c_uint16),
                ('buf', ctypes.POINTER(ctypes.c_uint8))]
class Rdwr(ctypes.Structure):
    _fields_ = [('msgs', ctypes.POINTER(Msg)), ('nmsgs', ctypes.c_uint32)]
fd = os.open(BUS, os.O_RDWR)
for r in range(0xB0, 0xD0):
    a, d = (ctypes.c_uint8 * 1)(r), (ctypes.c_uint8 * 1)()
    fcntl.ioctl(fd, 0x0707, Rdwr((Msg * 2)(Msg(0x69, 0, 1, a), Msg(0x69, 1, 1, d)), 2))
    print(f'{r:02x}: {d[0]:02x}')
