#!/usr/bin/python3
# bc12-lesen.py – Pixel 6: BC1.2-Register des MAX77759-TCPC (I²C 0x25) nur lesen (Schritt A0,
# docs/vorarbeit/2026-11-24-usb-bc12-hsi0-rest.md). Je Register EINE Transaktion (I2C_RDWR) wie
# lader.py, damit ein Zugriff des Kerneltreibers nicht dazwischenkommt. Nichts wird geschrieben.
# Aufruf als root: bc12-lesen.py
import ctypes
import fcntl
import glob
import os

ADRESSE = 0x25
BUS = '/dev/i2c-' + os.path.basename(glob.glob('/sys/bus/i2c/devices/*-0025')[0]).split('-')[0]
I2C_RDWR, I2C_M_RD = 0x0707, 0x0001
TYP = {0: 'nicht angeschlossen', 1: 'SDP (Rechner)', 2: 'CDP (Rechner, Laden)', 3: 'DCP (Ladegerät)'}


class Msg(ctypes.Structure):
	_fields_ = [('addr', ctypes.c_uint16), ('flags', ctypes.c_uint16),
		    ('len', ctypes.c_uint16), ('buf', ctypes.POINTER(ctypes.c_uint8))]


class RdWr(ctypes.Structure):
	_fields_ = [('msgs', ctypes.POINTER(Msg)), ('nmsgs', ctypes.c_uint32)]


def lesen(fd, reg):
	a = (ctypes.c_uint8 * 1)(reg)
	w = (ctypes.c_uint8 * 1)()
	msgs = (Msg * 2)(Msg(ADRESSE, 0, 1, a), Msg(ADRESSE, I2C_M_RD, 1, w))
	fcntl.ioctl(fd, I2C_RDWR, RdWr(msgs, 2))
	return w[0]


def main():
	fd = os.open(BUS, os.O_RDWR)
	try:
		w = {r: lesen(fd, r) for r in (0x80, 0x81, 0x82, 0x87, 0x88, 0x8f, 0x93)}
	finally:
		os.close(fd)
	print('Bus %s, TCPC 0x%02x' % (BUS, ADRESSE))
	for r, v in w.items():
		print('  0x%02x = 0x%02x' % (r, v))
	s1 = w[0x87]
	print('VENDOR_BC_STATUS1: CHGTYP %d = %s, DCDTMO %d, CHGTYPRUN %d' % (
		s1 & 3, TYP[s1 & 3], (s1 >> 2) & 1, (s1 >> 6) & 1))
	print('VENDOR_BC_CTRL1: CHGDETEN %d, CHGDETMAN %d' % (w[0x8f] & 1, (w[0x8f] >> 1) & 1))
	print('VENDOR_ALERT_MASK1 (0x82) = 0x%02x' % w[0x82])


main()
