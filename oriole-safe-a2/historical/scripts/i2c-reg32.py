#!/usr/bin/env python3
# Liest 32-Bit-Register (32-Bit-Adresse, big endian) eines I2C-Geräts per I2C_RDWR – ohne i2c-tools.
# Nur lesend: schreibt nur den Adresszeiger. Aufruf (root): i2c-reg32.py <bus> <adresse> <reg> [<reg> ...]
# Beispiel CS40L25A (Haptik): i2c-reg32.py 0 0x43 0x0 0x4   → DEVID 0x0040a25a, REVID
import ctypes, fcntl, os, sys

I2C_RDWR, I2C_M_RD = 0x0707, 0x0001


class Msg(ctypes.Structure):
    _fields_ = [("addr", ctypes.c_uint16), ("flags", ctypes.c_uint16),
                ("len", ctypes.c_uint16), ("buf", ctypes.POINTER(ctypes.c_uint8))]


class RdWr(ctypes.Structure):
    _fields_ = [("msgs", ctypes.POINTER(Msg)), ("nmsgs", ctypes.c_uint32)]


def lies(fd, addr, reg):
    w = (ctypes.c_uint8 * 4)(*reg.to_bytes(4, "big"))
    r = (ctypes.c_uint8 * 4)()
    msgs = (Msg * 2)(Msg(addr, 0, 4, w), Msg(addr, I2C_M_RD, 4, r))
    fcntl.ioctl(fd, I2C_RDWR, RdWr(msgs, 2))
    return int.from_bytes(bytes(r), "big")


bus, addr = int(sys.argv[1]), int(sys.argv[2], 0)
fd = os.open(f"/dev/i2c-{bus}", os.O_RDWR)
for a in sys.argv[3:]:
    reg = int(a, 0)
    try:
        print(f"0x{reg:08x}: 0x{lies(fd, addr, reg):08x}")
    except OSError as e:
        print(f"0x{reg:08x}: Fehler {e.strerror}")
os.close(fd)
