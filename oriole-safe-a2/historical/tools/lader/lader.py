#!/usr/bin/python3
# lader.py – Pixel 6 (S.2-Messungen): Lader MAX77759 per i2c ein-/ausschalten
#
# Mit „aus“ (CHG_CNFG_00.MODE = 0, Buck aus) läuft das Handy am USB-Kabel aus dem
# Akku – USB-Daten (SSH) bleiben, und der Akkustrom (max170xx current_now /
# charge_counter) zeigt den ganzen Verbrauch. „an“ stellt Lader + Buck (MODE 5)
# wieder her; Kabel ab/an tut das ebenso (Treiber schreibt den Modus neu).
# Aufruf als root: lader.py status|aus|an
#
# Gelesen wird in EINER I²C-Transaktion (I2C_RDWR, Registeradresse + Lesen mit
# wiederholtem Start). Bis 2026-11-13 waren es zwei getrennte Zugriffe; schob der
# Kerneltreiber einen eigenen dazwischen, kam der Wert eines anderen Registers
# zurück und dessen obere Bits wurden mitgeschrieben (0x60/0xc5 statt 0x00/0x05).
# Geschrieben wird nur der Modus; die Bits 7:4 (WDTCLR, CP_EN, BYPV_RAMP_BYPASS)
# bleiben 0 wie nach dem Einschalten.
import ctypes
import fcntl
import glob
import os
import sys

# Busnummer ändert sich mit den aktiven I2C-Bussen (seit K.6: 5 statt 1) → am Gerätenamen suchen
ADRESSE, CNFG_00 = 0x69, 0xB9
BUS = '/dev/i2c-' + os.path.basename(glob.glob('/sys/bus/i2c/devices/*-0069')[0]).split('-')[0]
I2C_RDWR, I2C_M_RD = 0x0707, 0x0001
MODI = {0x0: 'aus', 0x4: 'nur Buck', 0x5: 'Lader+Buck', 0xA: 'OTG'}


class Msg(ctypes.Structure):
	_fields_ = [('addr', ctypes.c_uint16), ('flags', ctypes.c_uint16),
		    ('len', ctypes.c_uint16), ('buf', ctypes.POINTER(ctypes.c_uint8))]


class Rdwr(ctypes.Structure):
	_fields_ = [('msgs', ctypes.POINTER(Msg)), ('nmsgs', ctypes.c_uint32)]


def lesen(fd, reg):
	a, d = (ctypes.c_uint8 * 1)(reg), (ctypes.c_uint8 * 1)()
	msgs = (Msg * 2)(Msg(ADRESSE, 0, 1, a), Msg(ADRESSE, I2C_M_RD, 1, d))
	fcntl.ioctl(fd, I2C_RDWR, Rdwr(msgs, 2))
	return d[0]


def schreiben(fd, reg, wert):
	a = (ctypes.c_uint8 * 2)(reg, wert)
	msgs = (Msg * 1)(Msg(ADRESSE, 0, 2, a))
	fcntl.ioctl(fd, I2C_RDWR, Rdwr(msgs, 1))


def main():
	befehl = sys.argv[1] if len(sys.argv) > 1 else 'status'
	fd = os.open(BUS, os.O_RDWR)
	if befehl in ('aus', 'an'):
		schreiben(fd, CNFG_00, 0x0 if befehl == 'aus' else 0x5)
	wert = lesen(fd, CNFG_00)
	print(f'CHG_CNFG_00 = 0x{wert:02x} (Modus {MODI.get(wert & 0xF, hex(wert & 0xF))})')


if __name__ == '__main__':
	main()
