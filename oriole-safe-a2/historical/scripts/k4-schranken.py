#!/usr/bin/env python3
"""K.4 Sicherheits-Review: Schranken des Videoknotens prüfen (root).

1. CREATE_BUFS mit sizeimage ohne Schutzzone -> EINVAL
2. CREATE_BUFS mit sizeimage + 64 Zeilen -> ok
3. Während des Streamens: S_FMT ACTIVE am CSIS-Subdev -> EBUSY
4. Während des Streamens: S_FMT ACTIVE am Sensor-Subdev (/dev/v4l-subdev1) -> EBUSY (ab Kernel r143)
"""
import errno, fcntl, os, struct, sys, time

G_FMT, REQBUFS, CREATE_BUFS = 0xC0D05604, 0xC0145608, 0xC100565C
QUERYBUF, QBUF, DQBUF = 0xC0585609, 0xC058560F, 0xC0585611
STREAMON, STREAMOFF = 0x40045612, 0x40045613
SUBDEV_S_FMT = 0xC0585605
CAPTURE, MMAP, ACTIVE = 1, 1, 1


def ioctl(fd, req, buf):
    try:
        fcntl.ioctl(fd, req, buf)
        return 0
    except OSError as e:
        return e.errno


def create_bufs(fd, fmt, size):
    cb = bytearray(256)
    struct.pack_into('<III', cb, 0, 0, 1, MMAP)
    cb[16:16 + 208] = fmt
    struct.pack_into('<I', cb, 16 + 8 + 20, size)   # pix.sizeimage
    return ioctl(fd, CREATE_BUFS, cb), struct.unpack_from('<I', cb, 0)[0]


def main():
    ok = True
    fd = os.open('/dev/video0', os.O_RDWR)
    fmt = bytearray(208)
    struct.pack_into('<I', fmt, 0, CAPTURE)
    fcntl.ioctl(fd, G_FMT, fmt)
    w, h, _, _, bpl, size = struct.unpack_from('<IIIIII', fmt, 8)
    print(f'Format {w}x{h} bpl {bpl} sizeimage {size}')

    err, _ = create_bufs(fd, fmt, size)
    print('1. CREATE_BUFS ohne Schutzzone:', errno.errorcode.get(err, err) if err else 'ok')
    ok &= err == errno.EINVAL
    err, idx = create_bufs(fd, fmt, size + 64 * bpl)
    print('2. CREATE_BUFS mit Schutzzone:', errno.errorcode.get(err, err) if err else f'ok (Index {idx})')
    ok &= err == 0

    b = bytearray(88)
    struct.pack_into('<II', b, 0, idx, CAPTURE)
    struct.pack_into('<I', b, 60, MMAP)
    fcntl.ioctl(fd, QBUF, b)
    fcntl.ioctl(fd, STREAMON, struct.pack('<I', CAPTURE))
    time.sleep(0.3)
    sd = os.open('/dev/v4l-subdev0', os.O_RDWR)
    sf = bytearray(88)
    struct.pack_into('<II', sf, 0, ACTIVE, 0)
    struct.pack_into('<III', sf, 8, 3280, 2464, 0x300f)   # SRGGB10_1X10
    err = ioctl(sd, SUBDEV_S_FMT, sf)
    print('3. S_FMT am CSIS-Subdev während des Streamens:', errno.errorcode.get(err, err) if err else 'ok')
    ok &= err == errno.EBUSY
    # Review K.4 I1 (ab r143): auch der Sensor lehnt ACTIVE-Formate bei laufender Pipeline ab
    sens = os.open('/dev/v4l-subdev1', os.O_RDWR)
    sf = bytearray(88)
    struct.pack_into('<II', sf, 0, ACTIVE, 0)
    struct.pack_into('<III', sf, 8, 3280, 2464, 0x300f)
    err = ioctl(sens, SUBDEV_S_FMT, sf)
    print('4. S_FMT am Sensor-Subdev während des Streamens:', errno.errorcode.get(err, err) if err else 'ok')
    ok &= err == errno.EBUSY
    fcntl.ioctl(fd, STREAMOFF, struct.pack('<I', CAPTURE))
    rb = bytearray(struct.pack('<IIII', 0, CAPTURE, MMAP, 0) + bytes(4))
    fcntl.ioctl(fd, REQBUFS, rb)
    print('Ergebnis:', 'alle Schranken greifen' if ok else 'FEHLER')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
