# FF_RUMBLE-Test über evdev: ff-rumble.py <gerät> <dauer_ms> <anzahl> [stärke 0…65535]
import fcntl, os, struct, sys, time
geraet, dauer, anzahl = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
EVIOCSFF = 0x40304580  # _IOW('E', 0x80, struct ff_effect), 48 Byte
fd = os.open(geraet, os.O_RDWR)
# type FF_RUMBLE, id -1, direction, trigger, replay(length, delay), Pad, rumble(strong, weak), Rest
eff = bytearray(struct.pack('<HhHHHHH2xHH28x', 0x50, -1, 0, 0, 0, dauer, 0, int(sys.argv[4], 0) if len(sys.argv) > 4 else 0xffff, 0))
fcntl.ioctl(fd, EVIOCSFF, eff)
eid = struct.unpack_from('<h', eff, 2)[0]
for _ in range(anzahl):
    os.write(fd, struct.pack('<qqHHi', 0, 0, 0x15, eid, 1))   # EV_FF, Effekt, abspielen
    time.sleep(dauer / 1000 + 1)
os.close(fd)
print(time.strftime('%T'), 'Effekt', eid, 'gespielt')
