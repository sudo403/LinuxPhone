#!/usr/bin/env python3
"""fship.py: MAX77759 „FSHIP_NOT_RD“ lesen/löschen (wie Androids Ladetreiber, sysfs fship_dtls).
PMIC-Teil 0x66 Register 0x26 (TOPSYS_INT_MASK) Bit 0 = FSHIP_NOT_RD, Lader 0x69 Register 0xb8
(CHG_DETAILS_03) Bits 7:6 = FSHIP_EXIT_DTLS. Steht das Bit beim Start nach einem Absturz noch,
meldet der Bootloader „Power/Hard Reset“ (0xcfcc) statt des echten Grundes (z. B. APM Watchdog)
und lässt das ACPM-Protokoll im Absturzbericht weg (REA abl 2026-11-21).
  sudo python3 fship.py          lesen
  sudo python3 fship.py clear    Bit 0 löschen (nur dieses Bit, Lesen und Schreiben je eine Transaktion)
"""
import ctypes, fcntl, glob, os, sys
I2C_RDWR, I2C_M_RD = 0x0707, 1
class Msg(ctypes.Structure):
    _fields_ = [("addr", ctypes.c_uint16), ("flags", ctypes.c_uint16), ("len", ctypes.c_uint16),
                ("buf", ctypes.POINTER(ctypes.c_uint8))]
class Rdwr(ctypes.Structure):
    _fields_ = [("msgs", ctypes.POINTER(Msg)), ("nmsgs", ctypes.c_uint32)]
bus = '/dev/i2c-' + os.path.basename(glob.glob('/sys/bus/i2c/devices/*-0069')[0]).split('-')[0]
fd = os.open(bus, os.O_RDWR)
def lesen(adr, reg):
    a, d = (ctypes.c_uint8 * 1)(reg), (ctypes.c_uint8 * 1)()
    m = (Msg * 2)(Msg(adr, 0, 1, a), Msg(adr, I2C_M_RD, 1, d))
    fcntl.ioctl(fd, I2C_RDWR, Rdwr(m, 2)); return d[0]
def schreiben(adr, reg, w):
    a = (ctypes.c_uint8 * 2)(reg, w)
    m = (Msg * 1)(Msg(adr, 0, 2, a)); fcntl.ioctl(fd, I2C_RDWR, Rdwr(m, 1))
m, d = lesen(0x66, 0x26), lesen(0x69, 0xb8)
print(f"{bus}: TOPSYS_INT_MASK=0x{m:02x} FSHIP_NOT_RD={m & 1}  CHG_DETAILS_03=0x{d:02x} FSHIP_EXIT_DTLS={d >> 6}")
if len(sys.argv) > 1 and sys.argv[1] == "clear" and m & 1:
    schreiben(0x66, 0x26, m & 0xfe)
    print(f"gelöscht -> 0x{lesen(0x66, 0x26):02x}")
