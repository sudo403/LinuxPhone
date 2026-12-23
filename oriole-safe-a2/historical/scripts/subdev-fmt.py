#!/usr/bin/env python3
# Sensorformat am V4L2-Subdev lesen/setzen: subdev-fmt.py /dev/v4l-subdevN [BREITE HÖHE]
import fcntl, struct, sys
G_FMT, S_FMT = 0xC0585604, 0xC0585605	# _IOWR('V', 4/5, struct v4l2_subdev_format) = 88 Byte
ACTIVE = 1
fd = open(sys.argv[1], 'rb+', buffering=0)
buf = bytearray(struct.pack('<II', ACTIVE, 0) + bytes(80))
fcntl.ioctl(fd, G_FMT, buf)
w, h, code = struct.unpack_from('<III', buf, 8)
print(f'aktiv: {w}x{h} code {code:#x}')
if len(sys.argv) == 4:
    struct.pack_into('<II', buf, 8, int(sys.argv[2]), int(sys.argv[3]))
    fcntl.ioctl(fd, S_FMT, buf)
    w, h, code = struct.unpack_from('<III', buf, 8)
    print(f'gesetzt: {w}x{h} code {code:#x}')
