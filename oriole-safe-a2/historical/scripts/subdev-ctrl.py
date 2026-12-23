#!/usr/bin/env python3
# V4L2-Control am Subdev lesen/setzen: subdev-ctrl.py /dev/v4l-subdevN ID [WERT]
import fcntl, struct, sys
G_CTRL, S_CTRL = 0xC008561B, 0xC008561C	# _IOWR('V', 27/28, struct v4l2_control)
fd = open(sys.argv[1], 'rb+', buffering=0)
cid = int(sys.argv[2], 0)
buf = bytearray(struct.pack('<Ii', cid, 0))
if len(sys.argv) > 3:
    struct.pack_into('<Ii', buf, 0, cid, int(sys.argv[3], 0))
    fcntl.ioctl(fd, S_CTRL, buf)
fcntl.ioctl(fd, G_CTRL, buf)
print(hex(cid), struct.unpack('<Ii', buf)[1])
