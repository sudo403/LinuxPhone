#!/usr/bin/env python3
# Tests for logdw_receiver.py (run: python3 -m unittest -v tests/test_logdw_receiver.py)
import io, os, socket, struct, subprocess, sys, tempfile, threading, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import logdw_receiver as e

GGA_FIX = '$GPGGA,063007.00,0000.0000,N,00000.0000,E,1,07,4.4,205.8,M,47.3,M,,'
GGA_NOFIX = '$GPGGA,193724.59,,,,,0,00,999.9,,M,,M,,'


def dg(tag, text, prio=5, lid=0, tid=123, sec=1792000000, nsec=5000000):
    return struct.pack('<BHII', lid, tid, sec, nsec) + bytes([prio]) + tag.encode() + b'\0' + text.encode() + b'\0'


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class Parse(unittest.TestCase):
    def test_text_log(self):
        self.assertEqual(e.parse_datagram(dg('gpsd', 'hello')), (123, 1792000000, 5000000, 5, 'gpsd', 'hello'))

    def test_event_and_short(self):
        self.assertIsNone(e.parse_datagram(dg('x', 'y', lid=2)))
        self.assertIsNone(e.parse_datagram(b'\0' * 12))

    def test_nmea(self):
        text = '&224071W GL_NMEA[0][' + GGA_NOFIX + '*60'
        self.assertEqual(e.nmea_from('gpsd', text), GGA_NOFIX + '*60')
        self.assertIsNone(e.nmea_from('lhd', text))
        self.assertIsNone(e.nmea_from('gpsd', 'nothing'))


class Gga(unittest.TestCase):
    def test_fix(self):
        b, l = e.gga_position(GGA_FIX + '*5A')
        self.assertAlmostEqual(b, 0.0000, places=5)
        self.assertAlmostEqual(l, 0.0000, places=5)

    def test_south_west(self):
        b, l = e.gga_position('$GNGGA,1,3330.0,S,07030.0,W,1,05,1.0,,M,,M,,')
        self.assertAlmostEqual(b, -33.5)
        self.assertAlmostEqual(l, -70.5)

    def test_without_fix(self):
        self.assertIsNone(e.gga_position(GGA_NOFIX))

    def test_gga_garbage(self):
        for s in ('$GPGGA,,,', '$GPGGA,1,ab,N,cd,E,1,', '$GPRMC,063007.00,A,0000.0000,N,00000.0000,E', '', '$GPGGA,1,0000.0000,N,,E,1,'):
            self.assertIsNone(e.gga_position(s), s)


class Store(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.path = os.path.join(self.d, 'last-position')
        self.clock = Clock()
        self.store = e.PositionStore(self.path, interval=60, clock=self.clock)

    def test_writes_and_throttles(self):
        self.assertTrue(self.store.report(GGA_FIX))
        self.assertEqual(open(self.path).read(), '0.000000 0.000000\n')
        self.clock.t += 59
        self.assertFalse(self.store.report(GGA_FIX))
        self.clock.t += 2
        self.assertTrue(self.store.report(GGA_FIX))

    def test_position_root_only(self):
        """The last position is as sensitive as the socket (GeoClue checks the app permission)."""
        alt = os.umask(0o022)
        try:
            self.assertTrue(self.store.report(GGA_FIX))
        finally:
            os.umask(alt)
        self.assertEqual(os.stat(self.path).st_mode & 0o777, 0o600)

    def test_without_fix_kein_schreiben(self):
        self.assertFalse(self.store.report(GGA_NOFIX))
        self.assertFalse(os.path.exists(self.path))

    def test_without_path(self):
        self.assertFalse(e.PositionStore(None).report(GGA_FIX))

    def test_store_unwritable(self):
        store = e.PositionStore(os.path.join(self.d, 'missing', 'pos'))
        self.assertFalse(store.report(GGA_FIX))


class Distribute(unittest.TestCase):
    def test_idle(self):
        clock = Clock()
        v = e.Distributor(clock=clock)
        clock.t += 5
        self.assertEqual(v.idle(), 5)
        a, b = socket.socketpair()
        v.add(a)
        clock.t += 100
        self.assertEqual(v.idle(), 0)
        v.remove(a)
        clock.t += 3
        self.assertEqual(v.idle(), 3)
        b.close()

    def test_send_and_disconnected(self):
        v = e.Distributor()
        a, b = socket.socketpair()
        v.add(a)
        v.send(GGA_NOFIX)
        self.assertEqual(b.recv(100), (GGA_NOFIX + '\r\n').encode())
        b.close()
        v.send(GGA_NOFIX)
        self.assertEqual(v.clients, [])

    def test_send_does_not_block_on_full_client(self):
        v = e.Distributor()
        voll, voll_gegen = socket.socketpair()
        gut, gut_gegen = socket.socketpair()
        voll.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
        v.add(voll)
        v.add(gut)
        start = time.monotonic()
        for _ in range(5000):
            v.send(GGA_NOFIX)
            gut_gegen.setblocking(False)
            try:
                while gut_gegen.recv(65536):
                    pass
            except BlockingIOError:
                pass
        self.assertLess(time.monotonic() - start, 5)
        self.assertIn(voll, v.clients)
        self.assertIn(gut, v.clients)
        voll_gegen.close()
        gut_gegen.close()


class Process(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.ready = os.path.join(self.d, 'lhd-ready')
        self.v = e.Distributor()
        self.store = e.PositionStore(None)

    def test_ready(self):
        out = io.StringIO()
        e.process(dg('lhd', 'ILhEngineCb::OnLhReady()', prio=4), self.v, self.store, self.ready, False, out)
        self.assertTrue(os.path.exists(self.ready))

    def test_only_errors_to_journal(self):
        out = io.StringIO()
        e.process(dg('gpsd', 'warning', prio=5), self.v, self.store, None, False, out)
        self.assertEqual(out.getvalue(), '')
        e.process(dg('gpsd', 'broken', prio=6), self.v, self.store, None, False, out)
        self.assertIn(' E gpsd: broken', out.getvalue())

    def test_full(self):
        out = io.StringIO()
        e.process(dg('gpsd', 'a\nb', prio=3), self.v, self.store, None, True, out)
        self.assertEqual(len(out.getvalue().splitlines()), 2)


class Overall(unittest.TestCase):
    """main() with real sockets in a temp directory."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.logdw = os.path.join(self.d, 'socket', 'logdw')
        self.nmea = os.path.join(self.d, 'nmea.sock')
        self.pos = os.path.join(self.d, 'pos')

    def start(self, idle):
        self.rc = None
        t = threading.Thread(target=lambda: setattr(self, 'rc', e.main(
            [self.logdw, self.nmea, '--position', self.pos, '--idle', str(idle)])), daemon=True)
        t.start()
        for _ in range(50):
            if os.path.exists(self.logdw) and os.path.exists(self.nmea):
                break
            time.sleep(0.05)
        return t

    def test_logdw_root_only(self):
        """Only the chain (root) may write to the log - otherwise NMEA could be forged."""
        s = e.logdw_socket(self.logdw)
        self.assertEqual(os.stat(self.logdw).st_mode & 0o777, 0o600)
        s.close()

    def test_main_ends_without_client(self):
        t = self.start(0.5)
        t.join(5)
        self.assertFalse(t.is_alive())
        self.assertEqual(self.rc, 0)

    def test_main_stays_with_silent_client(self):
        c = socket.socket(socket.AF_UNIX)
        t = self.start(0.5)
        c.connect(self.nmea)
        time.sleep(2.5)
        self.assertTrue(t.is_alive())
        s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        s.sendto(dg('gpsd', 'GL_NMEA[0][' + GGA_FIX + '*5A'), self.logdw)
        c.settimeout(3)
        self.assertEqual(c.recv(200), (GGA_FIX + '*5A\r\n').encode())
        c.close()
        t.join(5)
        self.assertEqual(self.rc, 0)
        self.assertEqual(open(self.pos).read(), '0.000000 0.000000\n')

    def test_socket_from_systemd(self):
        srv = socket.socket(socket.AF_UNIX)
        srv.bind(self.nmea)
        srv.listen(4)
        fd = srv.fileno()
        p = subprocess.Popen([sys.executable, e.__file__, self.logdw, '/not/used', '--idle', '30'],
                             env=dict(os.environ, LISTEN_FDS='1'), close_fds=False,
                             preexec_fn=lambda: os.dup2(fd, 3))
        try:
            c = socket.socket(socket.AF_UNIX)
            c.connect(self.nmea)
            for _ in range(50):
                if os.path.exists(self.logdw):
                    break
                time.sleep(0.05)
            s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            s.sendto(dg('gpsd', 'GL_NMEA[0][' + GGA_NOFIX + '*60'), self.logdw)
            c.settimeout(3)
            self.assertEqual(c.recv(200), (GGA_NOFIX + '*60\r\n').encode())
            self.assertFalse(os.path.exists('/not/used'))
        finally:
            p.kill()
            p.wait()


if __name__ == '__main__':
    unittest.main()
