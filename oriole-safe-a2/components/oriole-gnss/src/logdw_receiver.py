#!/usr/bin/env python3
# logdw_receiver.py - Pixel 6 (postmarketOS)
# Replacement for Android's logd write socket: accepts liblog datagrams from the Broadcom
# GNSS chain on /dev/socket/logdw and
#  - distributes NMEA sentences from gpsd messages ("GL_NMEA[0][$GPGGA,...") to all clients
#    of a Unix socket (GeoClue "nmea-socket"); systemd passes the listening socket
#    (LISTEN_FDS=1, fd 3), otherwise it is created here,
#  - exits with code 0 if no client has been connected for --idle seconds,
#  - writes the last position (GGA with fix) at most once per minute,
#  - creates the ready file as soon as lhd reports "OnLhReady",
#  - prints only errors (E/F), everything with GNSS_LOG=full.
# Datagram (liblog logd_writer): 11 byte header (id u8, tid u16, sec u32, nsec u32),
# priority u8, tag\0, text\0; binary events (id 2) are skipped.
import argparse, os, re, socket, struct, sys, threading, time

NMEA_RE = re.compile(r'GL_NMEA\[\d\]\[(\$G[A-Z]{4},[^\]\s]*)')
PRIO = {2: 'V', 3: 'D', 4: 'I', 5: 'W', 6: 'E', 7: 'F'}
SD_LISTEN_FDS_START = 3


def parse_datagram(d):
    """liblog datagram -> (tid, sec, nsec, prio, tag, text) or None."""
    if len(d) < 13:
        return None
    lid, tid, sec, nsec = struct.unpack_from('<BHII', d, 0)
    if lid == 2:
        return None
    parts = d[12:].split(b'\0')
    tag = parts[0].decode(errors='replace')
    text = parts[1].decode(errors='replace') if len(parts) > 1 else ''
    return tid, sec, nsec, d[11], tag, text


def nmea_from(tag, text):
    """NMEA sentence from a gpsd message or None."""
    if tag != 'gpsd':
        return None
    m = NMEA_RE.search(text)
    return m.group(1) if m else None


def gga_position(sentence):
    """GGA with fix (quality >= 1) -> (latitude, longitude) in degrees, otherwise None."""
    f = sentence.split(',')
    if len(f) < 7 or not f[0].endswith('GGA'):
        return None
    try:
        if int(f[6] or 0) < 1:
            return None
        lat = int(f[2][:2]) + float(f[2][2:]) / 60
        lon = int(f[4][:3]) + float(f[4][3:]) / 60
    except ValueError:
        return None
    if f[3] == 'S':
        lat = -lat
    if f[5] == 'W':
        lon = -lon
    return lat, lon


class PositionStore:
    """Last position for the next start (inject_location)."""

    def __init__(self, path, interval=60.0, clock=time.monotonic):
        self.path, self.interval, self.clock = path, interval, clock
        self.last = None

    def report(self, sentence):
        """Writes the position from sentence on a fix once the interval has passed; True = written."""
        pos = gga_position(sentence)
        if pos is None or not self.path:
            return False
        now = self.clock()
        if self.last is not None and now - self.last < self.interval:
            return False
        tmp = self.path + '.new'
        try:
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, 'w') as f:
                f.write('%.6f %.6f\n' % pos)
            os.replace(tmp, self.path)
        except OSError as err:
            print('logdw-receiver: position not saved: %s' % err, file=sys.stderr, flush=True)
            return False
        self.last = now
        return True


class Distributor:
    """Clients on the NMEA socket; measures how long none has been connected."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.clients = []
        self.lock = threading.Lock()
        self.empty_since = clock()

    def add(self, c):
        with self.lock:
            self.clients.append(c)

    def remove(self, c):
        with self.lock:
            if c in self.clients:
                self.clients.remove(c)
                if not self.clients:
                    self.empty_since = self.clock()
        try:
            c.close()
        except OSError:
            pass

    def send(self, sentence):
        """To all clients without blocking; whoever does not read misses the sentence."""
        data = (sentence + '\r\n').encode()
        with self.lock:
            clients = self.clients[:]
        for c in clients:
            try:
                c.send(data, socket.MSG_DONTWAIT)
            except BlockingIOError:
                pass
            except OSError:
                self.remove(c)

    def idle(self):
        """Seconds without a client (0 while one is connected)."""
        with self.lock:
            return 0.0 if self.clients else self.clock() - self.empty_since


def watch(d, c):
    """Detect disconnection: GeoClue sends nothing, recv only returns b'' on close."""
    try:
        while c.recv(256):
            pass
    except OSError:
        pass
    d.remove(c)


def accept_clients(d, srv):
    while True:
        c, _ = srv.accept()
        d.add(c)
        threading.Thread(target=watch, args=(d, c), daemon=True).start()


def listen_socket(path):
    """Listening NMEA socket: from systemd (fd 3) or created here."""
    if os.environ.pop('LISTEN_FDS', None) == '1':
        os.environ.pop('LISTEN_PID', None)
        return socket.socket(fileno=SD_LISTEN_FDS_START)
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.bind(path)
    os.chmod(path, 0o666)
    s.listen(4)
    return s


def logdw_socket(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    s.bind(path)
    os.chmod(path, 0o600)   # only the chain (root) writes; otherwise NMEA could be forged
    s.settimeout(1.0)
    return s


def process(datagram, d, store, ready, full, out=sys.stdout):
    z = parse_datagram(datagram)
    if z is None:
        return
    tid, sec, nsec, prio, tag, text = z
    sentence = nmea_from(tag, text)
    if sentence:
        d.send(sentence)
        store.report(sentence)
    if ready and tag == 'lhd' and 'OnLhReady' in text and not os.path.exists(ready):
        open(ready, 'w').close()
    if full or prio >= 6:
        stamp = time.strftime('%H:%M:%S', time.localtime(sec))
        for t in text.rstrip('\n').split('\n'):
            print(f'{stamp}.{nsec // 1000000:03d} {tid:5d} {PRIO.get(prio, prio)} {tag}: {t}', file=out, flush=True)


def main(argv=None):
    a = argparse.ArgumentParser(description='logd replacement and NMEA distributor for the Broadcom GNSS chain')
    a.add_argument('logdw')
    a.add_argument('nmea')
    a.add_argument('--position')
    a.add_argument('--ready')
    a.add_argument('--idle', type=float, default=60.0)
    o = a.parse_args(argv)
    full = os.environ.get('GNSS_LOG') == 'full'
    d = Distributor()
    store = PositionStore(o.position)
    srv = listen_socket(o.nmea)
    threading.Thread(target=accept_clients, args=(d, srv), daemon=True).start()
    s = logdw_socket(o.logdw)
    while d.idle() < o.idle:
        try:
            dg = s.recv(65536)
        except socket.timeout:
            continue
        process(dg, d, store, o.ready, full)
    return 0


if __name__ == '__main__':
    sys.exit(main())
