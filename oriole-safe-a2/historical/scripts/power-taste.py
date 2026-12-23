#!/usr/bin/env python3
# Virtuelle Power-Taste über /dev/uinput (Pixel 6, S.1-Tests): Phosh schaltet
# das Display um wie bei der echten Taste, ohne dass jemand drücken muss.
# Aufruf als root: power-taste.py [anzahl-drücke]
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
EV_SYN, EV_KEY, KEY_POWER = 0, 1, 116


def ereignis(fd, typ, code, wert):
	t = time.time()
	os.write(fd, struct.pack('<qqHHi', int(t), int(t % 1 * 1e6), typ, code, wert))


def main():
	anzahl = int(sys.argv[1]) if len(sys.argv) > 1 else 1
	fd = os.open('/dev/uinput', os.O_WRONLY | os.O_NONBLOCK)
	fcntl.ioctl(fd, UI_SET_EVBIT, EV_KEY)
	fcntl.ioctl(fd, UI_SET_KEYBIT, KEY_POWER)
	fcntl.ioctl(fd, UI_DEV_SETUP,
		    struct.pack('<HHHH80sI', 0x06, 0x1d6b, 0x0001, 1, b'oriole-test-power', 0))
	fcntl.ioctl(fd, UI_DEV_CREATE)
	time.sleep(2)		# udev/libinput/phoc müssen das Gerät erst sehen
	for _ in range(anzahl):
		ereignis(fd, EV_KEY, KEY_POWER, 1)
		ereignis(fd, EV_SYN, 0, 0)
		time.sleep(0.15)
		ereignis(fd, EV_KEY, KEY_POWER, 0)
		ereignis(fd, EV_SYN, 0, 0)
		time.sleep(1)
	fcntl.ioctl(fd, UI_DEV_DESTROY)
	os.close(fd)


if __name__ == '__main__':
	main()
