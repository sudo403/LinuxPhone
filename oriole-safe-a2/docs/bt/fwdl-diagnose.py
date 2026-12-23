# C.3-Diagnose: BCM4389-Firmware von Hand laden (Fast Download: Write RAM ohne Warten)
import os, sys, time, glob, termios, fcntl, struct, select
import gpiod
from gpiod.line import Direction, Value
def chip(label):
    for p in sorted(glob.glob('/dev/gpiochip*')):
        with gpiod.Chip(p) as c:
            if c.get_info().label == label: return p
TIOCM_RTS = 0x004
TCGETS2, TCSETS2, BOTHER, CBAUD = 0x802C542A, 0x402C542B, 0o010000, 0o010017
def setup(fd, baud, crtscts):
    a = termios.tcgetattr(fd); a[0] = 0; a[1] = 0; a[3] = 0
    a[2] = termios.CS8 | termios.CREAD | termios.CLOCAL | (termios.CRTSCTS if crtscts else 0)
    a[6][termios.VMIN] = 0; a[6][termios.VTIME] = 0
    termios.tcsetattr(fd, termios.TCSANOW, a)
    buf = bytearray(fcntl.ioctl(fd, TCGETS2, bytes(44)))
    i, o, c, l = struct.unpack_from('IIII', buf, 0)
    struct.pack_into('IIII', buf, 0, i, o, (c & ~CBAUD) | BOTHER, l)
    struct.pack_into('II', buf, 36, baud, baud)
    fcntl.ioctl(fd, TCSETS2, bytes(buf))
def rts(fd, on): fcntl.ioctl(fd, termios.TIOCMBIS if on else termios.TIOCMBIC, struct.pack('I', TIOCM_RTS))
def rd(fd, t):
    end = time.time() + t; b = b''
    while time.time() < end:
        r, _, _ = select.select([fd], [], [], 0.02)
        if r:
            try: b += os.read(fd, 4096)
            except BlockingIOError: pass
    return b
def wall(fd, data, t=3.0):
    end = time.time() + t
    while data:
        if time.time() > end:
            st = struct.unpack('I', fcntl.ioctl(fd, termios.TIOCMGET, struct.pack('I', 0)))[0]
            raise SystemExit('Schreiben blockiert, CTS=%d, Rest %d Byte' % (bool(st & 0x020), len(data)))
        _, w, _ = select.select([], [fd], [], 0.05)
        if w:
            try: data = data[os.write(fd, data):]
            except BlockingIOError: pass
def cmd(fd, op, p=b'', t=0.5):
    wall(fd, bytes([1, op & 0xff, op >> 8, len(p)]) + p)
    return rd(fd, t)
reg = gpiod.request_lines(chip('gpp16'), consumer='bt-fw', config={2: gpiod.LineSettings(direction=Direction.OUTPUT, output_value=Value.INACTIVE)})
wake = gpiod.request_lines(chip('gpp14'), consumer='bt-fw', config={3: gpiod.LineSettings(direction=Direction.OUTPUT, output_value=Value.INACTIVE)})
fd = os.open('/dev/ttySAC16', os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
hcd = open(sys.argv[1], 'rb').read()
recs = []; i = 0
while i < len(hcd):
    op = hcd[i] | hcd[i+1] << 8; n = hcd[i+2]; recs.append((op, hcd[i+3:i+3+n])); i += 3 + n
OPER = int(sys.argv[2]) if len(sys.argv) > 2 else 1536000
# Einschalten im Normalmodus
setup(fd, 115200, False); rts(fd, False); time.sleep(0.2)
reg.set_value(2, Value.ACTIVE); wake.set_value(3, Value.ACTIVE); time.sleep(0.15)
rts(fd, True); setup(fd, 115200, True); termios.tcflush(fd, termios.TCIOFLUSH)
print('Reset 115200:', cmd(fd, 0x0c03).hex())
print('Baud %d:' % OPER, cmd(fd, 0xfc18, b'\0\0' + struct.pack('<I', OPER)).hex())
setup(fd, OPER, True); time.sleep(0.01)
print('Version ROM:', cmd(fd, 0x1001).hex())
print('Minidriver:', cmd(fd, 0xfc2e).hex())
time.sleep(0.05)
t0 = time.time(); ein = b''
for k, (op, p) in enumerate(recs[:-1]):
    try:
        wall(fd, bytes([1, op & 0xff, op >> 8, len(p)]) + p)
    except SystemExit as e:
        print('bei Befehl %d: %s; empfangen bisher %s' % (k, e, ein[:32].hex())); raise
    r, _, _ = select.select([fd], [], [], 0)
    if r:
        try: ein += os.read(fd, 4096)
        except BlockingIOError: pass
termios.tcdrain(fd)
print('Write RAM: %d Befehle in %.2f s, empfangen %d Byte (Anfang %s)' % (len(recs) - 1, time.time() - t0, len(ein), ein[:24].hex()))
op, p = recs[-1]
print('Launch RAM:', cmd(fd, op, p, 0.5).hex())
def ev(b):
    out = []; i = 0
    while i + 3 <= len(b) and b[i] == 4:
        n = b[i+2]; out.append('%02x(%d)%s' % (b[i+1], n, b[i+3:i+3+min(n, 6)].hex())); i += 3 + n
    if i < len(b): out.append('Rest:%s' % b[i:i+16].hex())
    return out
setup(fd, 115200, True)
boot = rd(fd, 0.4)
print('nach Launch (0,4 s, 115200):', ev(boot))
termios.tcflush(fd, termios.TCIFLUSH)
r = cmd(fd, 0x0c03, t=1.5); print('Reset:', ev(r))
r = cmd(fd, 0x1001, t=0.3); print('Version:', ev(r), r.hex())
r = cmd(fd, 0x0c14, t=0.3); print('Name:', r[7:40])
r = cmd(fd, 0x1009, t=0.3); print('BD_ADDR:', r[7:13][::-1].hex(':'))
reg.set_value(2, Value.INACTIVE); wake.set_value(3, Value.INACTIVE)
