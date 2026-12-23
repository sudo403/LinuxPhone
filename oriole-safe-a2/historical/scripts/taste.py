#!/usr/bin/env python3
# Virtuelle Taste über /dev/uinput (Pixel 6): drückt eine Taste mehrmals,
# z. B. „t“ = Foto in Snapshot (Kamera K.4). Verallgemeinert power-taste.py.
# Aufruf als root: taste.py <keycode> [anzahl] [abstand-s]   (KEY_T = 20, KEY_POWER = 116)
import fcntl
import os
import struct
import sys
import time

UI_SET_EVBIT = 0x40045564	# _IOW('U', 100, int)
UI_SET_KEYBIT = 0x40045565	# _IOW('U', 101, int)
UI_DEV_SETUP = 0x405C5503	# _IOW('U', 3, struct uinput_setup) – 92 Bytes
UI_DEV_CREATE = 0x5501
UI_DEV_DESTROY = 0x5502
EV_SYN, EV_KEY = 0, 1


def ereignis(fd, typ, code, wert):
	t = time.time()
	os.write(fd, struct.pack('<qqHHi', int(t), int(t % 1 * 1e6), typ, code, wert))


def main():
	code = int(sys.argv[1])
	anzahl = int(sys.argv[2]) if len(sys.argv) > 2 else 1
	abstand = float(sys.argv[3]) if len(sys.argv) > 3 else 1.0
	fd = os.open('/dev/uinput', os.O_WRONLY | os.O_NONBLOCK)
	fcntl.ioctl(fd, UI_SET_EVBIT, EV_KEY)
	fcntl.ioctl(fd, UI_SET_KEYBIT, code)
	fcntl.ioctl(fd, UI_DEV_SETUP,
		    struct.pack('<HHHH80sI', 0x06, 0x1d6b, 0x0001, 1, b'oriole-test-taste', 0))
	fcntl.ioctl(fd, UI_DEV_CREATE)
	time.sleep(2)		# udev/libinput/phoc müssen das Gerät erst sehen
	for i in range(anzahl):
		ereignis(fd, EV_KEY, code, 1)
		ereignis(fd, EV_SYN, 0, 0)
		time.sleep(0.1)
		ereignis(fd, EV_KEY, code, 0)
		ereignis(fd, EV_SYN, 0, 0)
		print(f'Taste {code} gedrückt ({i + 1}/{anzahl})', flush=True)
		time.sleep(abstand)
	fcntl.ioctl(fd, UI_DEV_DESTROY)


if __name__ == '__main__':
	main()
