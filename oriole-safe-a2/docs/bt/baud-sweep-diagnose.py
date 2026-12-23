# BT-Diagnose C.3: BT_REG_ON/DEV_WAKE per gpiod, HCI über /dev/ttySAC16 (ohne hci_bcm)
import os, sys, time, glob, termios, fcntl, struct, select
import gpiod
from gpiod.line import Direction, Value

def chip(label):
    for p in sorted(glob.glob('/dev/gpiochip*')):
        with gpiod.Chip(p) as c:
            if c.get_info().label == label:
                return p
    raise SystemExit('kein gpiochip ' + label)

TIOCM_RTS, TIOCM_CTS = 0x004, 0x020
def mget(fd): return struct.unpack('I', fcntl.ioctl(fd, termios.TIOCMGET, struct.pack('I', 0)))[0]
def rts(fd, on): fcntl.ioctl(fd, termios.TIOCMBIS if on else termios.TIOCMBIC, struct.pack('I', TIOCM_RTS))
BAUD = {115200: termios.B115200, 921600: termios.B921600, 1500000: termios.B1500000, 3000000: termios.B3000000}

TCGETS2, TCSETS2, BOTHER, CBAUD = 0x802C542A, 0x402C542B, 0o010000, 0o010017
def setup(fd, baud, crtscts):
    a = termios.tcgetattr(fd)
    a[0] = 0; a[1] = 0; a[3] = 0
    a[2] = termios.CS8 | termios.CREAD | termios.CLOCAL | (termios.CRTSCTS if crtscts else 0)
    a[6][termios.VMIN] = 0; a[6][termios.VTIME] = 0
    termios.tcsetattr(fd, termios.TCSANOW, a)
    buf = bytearray(fcntl.ioctl(fd, TCGETS2, bytes(44)))
    iflag, oflag, cflag, lflag = struct.unpack_from('IIII', buf, 0)
    cflag = (cflag & ~CBAUD) | BOTHER
    struct.pack_into('IIII', buf, 0, iflag, oflag, cflag, lflag)
    struct.pack_into('II', buf, 36, baud, baud)
    fcntl.ioctl(fd, TCSETS2, bytes(buf))
def readall(fd, t):
    end = time.time() + t; buf = b''
    while time.time() < end:
        r, _, _ = select.select([fd], [], [], 0.05)
        if r:
            try: buf += os.read(fd, 512)
            except BlockingIOError: pass
    return buf
reg = gpiod.request_lines(chip('gpp16'), consumer='bt-diag', config={2: gpiod.LineSettings(direction=Direction.OUTPUT, output_value=Value.INACTIVE)})
wake = gpiod.request_lines(chip('gpp14'), consumer='bt-diag', config={3: gpiod.LineSettings(direction=Direction.OUTPUT, output_value=Value.INACTIVE)})
fd = os.open('/dev/ttySAC16', os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
RESET = bytes([0x01, 0x03, 0x0c, 0x00])
def probe(baud):
    reg.set_value(2, Value.INACTIVE); wake.set_value(3, Value.INACTIVE)
    setup(fd, baud, False); rts(fd, False)
    time.sleep(0.2); termios.tcflush(fd, termios.TCIOFLUSH)
    reg.set_value(2, Value.ACTIVE); wake.set_value(3, Value.ACTIVE)
    time.sleep(0.25)
    rts(fd, True); time.sleep(0.02); termios.tcflush(fd, termios.TCIFLUSH)
    os.write(fd, RESET)
    return readall(fd, 0.4).hex()
b = 3000
while b <= 14000:
    r = probe(int(b))
    print('%6d -> %s%s' % (b, r if r else '-', '   <== RESET OK' if r == '040e0401030c00' else ''))
    b *= 1.03
reg.set_value(2, Value.INACTIVE); wake.set_value(3, Value.INACTIVE)
os.close(fd)
