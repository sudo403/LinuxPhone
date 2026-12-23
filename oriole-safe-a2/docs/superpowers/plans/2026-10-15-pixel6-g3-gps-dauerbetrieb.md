# G.3 GPS im Alltag – Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Die Broadcom-GNSS-Kette startet von selbst, wenn GeoClue eine Ortung will, und geht danach wieder aus; alles kommt als privates Paket `gnss-google-oriole` aufs Handy.

**Architecture:** systemd hält `/run/gnss-share.sock` offen (`gnss-oriole.socket`); die erste Verbindung von GeoClue startet `gnss-oriole.service`. Dessen Startskript lädt die SELinux-Dummy-Richtlinie, startet den Python-Empfänger (übernimmt den Socket, logd-Ersatz, NMEA-Verteiler, Leerlauf-Ende, letzte Position, lhd-Bereit-Meldung) und in einem Mount-Namespace die Android-Kette (`vndservicemanager`, `fake-sensorservice`, `lhd`, `gpsd`, `gnss-bridge`) aus der Chroot `/usr/lib/gnss-oriole/root`. Ein Timer lädt täglich LTO.

**Tech Stack:** Python 3 (stdlib, `unittest`), POSIX-sh (busybox ash auf dem Handy), systemd-Units, abuild/pmbootstrap, Android-NDK r27c.

**Spec:** `docs/superpowers/specs/2026-10-15-pixel6-g3-gps-dauerbetrieb-design.md`

## Global Constraints

- Paket `gnss-google-oriole` ist **privat**: `license="proprietary"`, nie veröffentlichen, im pmaports-Klon nie `git push` (origin = offizielles GitLab).
- Gebaut wird auf dem Baurechner, immer `pmbootstrap build --lax …`, pmbootstrap-Befehle außerhalb der Claude-Sandbox.
- Socket-Pfad `/run/gnss-share.sock` (Modus 0666) – derselbe, den das GeoClue-Drop-in nennt.
- Laufzeitdaten nur in `/var/lib/gnss-oriole` (in der Chroot `/data/vendor/gps`); die Chroot `/usr/lib/gnss-oriole/root` bleibt unverändert.
- Leerlauf-Ende nach **60 s** ohne Client; Position höchstens **1× pro Minute**; eingespeiste Genauigkeit **50000 m**; Warten auf lhd höchstens **20 s**.
- LTO-Quelle `http://gllto2.glpals.com/4day/v5/latest/lto2.dat`, Ziel `/var/lib/gnss-oriole/lto2.dat`, Mindestgröße 50 000 Byte.
- sudo auf dem Handy: `ssh user@172.16.42.1 'echo <PIN> | sudo -S -p "" …'` (PIN beim Nutzer erfragen, nicht ins Repo schreiben).
- Jeder Geräteversuch ins `logbuch.md`; nach jedem Task Status in `CLAUDE.md`, committen, pushen.
- Commits mit Abschlusszeilen `Co-Authored-By: Claude Opus 5.5 (1M context) <noreply@anthropic.com>` und `Claude-Session: (entfernt)

## Review Focus

1. **GeoClue verbindet sich, bevor gpsd Daten liefert** (~20 s Stille) → Kette darf nicht wegen Leerlauf enden, solange ein Client verbunden ist. Test: Task 1 `test_main_bleibt_mit_stillem_client`.
2. **Ein Client liest nicht mehr** (volle Socket-Puffer) → Empfänger blockiert nicht, andere Clients bekommen weiter Daten. Test: Task 1 `test_sende_blockiert_nicht_bei_vollem_client`.
3. **Kaputte/teilweise NMEA-Sätze** (leere Felder, Müll) → keine Ausnahme, keine Position geschrieben. Test: Task 1 `test_gga_muell`.
4. **Positionsdatei nicht schreibbar** (Verzeichnis fehlt) → Empfänger läuft weiter. Test: Task 1 `test_speicher_unschreibbar`.
5. **lhd wird nie bereit** (Treiber fehlt, Chip hängt) → Dienst endet nach ≤ 20 s mit Fehler statt zu hängen; nächste Anfrage startet neu. Test: Task 3 Schritt „Fehlerfall lhd“.

## Dateien

| Datei | Zweck |
|---|---|
| `tools/gnss-oriole/logdw_empfaenger.py` (neu) | logd-Ersatz, NMEA-Verteiler, Leerlauf, Position, lhd-Bereit |
| `tools/gnss-oriole/test_logdw_empfaenger.py` (neu) | `unittest` für den Empfänger (Host) |
| `tools/gnss-oriole/gnss-oriole-start` (neu) | Hauptprozess des Dienstes |
| `tools/gnss-oriole/gnss-oriole-kette` (neu) | Android-Kette im Mount-Namespace |
| `tools/gnss-oriole/gnss-oriole-lto` (neu) | LTO-Download |
| `tools/gnss-oriole/gnss-oriole.socket`, `gnss-oriole.service`, `gnss-oriole-lto.service`, `gnss-oriole-lto.timer` (neu) | systemd |
| `tools/gnss-oriole/90-oriole-gnss.conf`, `gnss-oriole.tmpfiles` (neu) | GeoClue-Drop-in, `/var/lib/gnss-oriole` |
| `tools/gnss-oriole/APKBUILD` (neu) | Paketvorlage (wird nach pmaports kopiert) |
| `scripts/export-gnss.sh` (neu) | NDK-Bau, Chroot-Abzug, Tarball, Paketverzeichnis füllen |
| `pmaports/device/testing/gnss-google-oriole/` (neu, lokal) | Paket |
| `pmaports/device/testing/device-google-oriole/APKBUILD` | `depends` + pkgrel 12 |
| `scripts/gnss-test.sh`, `scripts/logdw-empfaenger.py` | in Task 5 entfernt (abgelöst) |

---

### Task 1: Empfänger mit Tests

**Files:**
- Create: `tools/gnss-oriole/logdw_empfaenger.py`
- Test: `tools/gnss-oriole/test_logdw_empfaenger.py`

**Interfaces:**
- Produces (Aufruf durch Task 2): `python3 /usr/lib/gnss-oriole/logdw_empfaenger.py <logdw-pfad> <nmea-pfad> [--position DATEI] [--bereit DATEI] [--leerlauf SEK]`; Umgebung `LISTEN_FDS=1` → lauschender Socket auf fd 3; `GNSS_LOG=voll` → alle Logzeilen auf stdout. Ende mit Code 0 nach Leerlauf. Positionsdatei: eine Zeile `"%.6f %.6f\n"` (Breite Länge).

- [ ] **Step 1: Tests schreiben**

```python
#!/usr/bin/env python3
# Tests für logdw_empfaenger.py (Host: python3 -m unittest -v tools/gnss-oriole/test_logdw_empfaenger.py)
import io, os, socket, struct, subprocess, sys, tempfile, threading, time, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import logdw_empfaenger as e

GGA_FIX = '$GPGGA,063007.00,0000.0000,N,00000.0000,E,1,07,4.4,205.8,M,47.3,M,,'
GGA_OHNE = '$GPGGA,193724.59,,,,,0,00,999.9,,M,,M,,'


def dg(tag, text, prio=5, lid=0, tid=123, sec=1792000000, nsec=5000000):
    return struct.pack('<BHII', lid, tid, sec, nsec) + bytes([prio]) + tag.encode() + b'\0' + text.encode() + b'\0'


class Uhr:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class Zerlegen(unittest.TestCase):
    def test_textlog(self):
        self.assertEqual(e.zerlege(dg('gpsd', 'hallo')), (123, 1792000000, 5000000, 5, 'gpsd', 'hallo'))

    def test_ereignis_und_kurz(self):
        self.assertIsNone(e.zerlege(dg('x', 'y', lid=2)))
        self.assertIsNone(e.zerlege(b'\0' * 12))

    def test_nmea(self):
        text = '&224071W GL_NMEA[0][' + GGA_OHNE + '*60'
        self.assertEqual(e.nmea_aus('gpsd', text), GGA_OHNE + '*60')
        self.assertIsNone(e.nmea_aus('lhd', text))
        self.assertIsNone(e.nmea_aus('gpsd', 'nichts'))


class Gga(unittest.TestCase):
    def test_fix(self):
        b, l = e.gga_position(GGA_FIX + '*5A')
        self.assertAlmostEqual(b, 0.0000, places=5)
        self.assertAlmostEqual(l, 0.0000, places=5)

    def test_sued_west(self):
        b, l = e.gga_position('$GNGGA,1,3330.0,S,07030.0,W,1,05,1.0,,M,,M,,')
        self.assertAlmostEqual(b, -33.5)
        self.assertAlmostEqual(l, -70.5)

    def test_ohne_fix(self):
        self.assertIsNone(e.gga_position(GGA_OHNE))

    def test_gga_muell(self):
        for s in ('$GPGGA,,,', '$GPGGA,1,ab,N,cd,E,1,', '$GPRMC,063007.00,A,0000.0000,N,00000.0000,E', '', '$GPGGA,1,0000.0000,N,,E,1,'):
            self.assertIsNone(e.gga_position(s), s)


class Speicher(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.pfad = os.path.join(self.d, 'letzte-position')
        self.uhr = Uhr()
        self.sp = e.PositionsSpeicher(self.pfad, abstand=60, uhr=self.uhr)

    def test_schreibt_und_drosselt(self):
        self.assertTrue(self.sp.melde(GGA_FIX))
        self.assertEqual(open(self.pfad).read(), '0.0000 0.0000\n')
        self.uhr.t += 59
        self.assertFalse(self.sp.melde(GGA_FIX))
        self.uhr.t += 2
        self.assertTrue(self.sp.melde(GGA_FIX))

    def test_ohne_fix_kein_schreiben(self):
        self.assertFalse(self.sp.melde(GGA_OHNE))
        self.assertFalse(os.path.exists(self.pfad))

    def test_ohne_pfad(self):
        self.assertFalse(e.PositionsSpeicher(None).melde(GGA_FIX))

    def test_speicher_unschreibbar(self):
        sp = e.PositionsSpeicher(os.path.join(self.d, 'fehlt', 'pos'))
        self.assertFalse(sp.melde(GGA_FIX))


class Verteilen(unittest.TestCase):
    def test_leerlauf(self):
        uhr = Uhr()
        v = e.Verteiler(uhr=uhr)
        uhr.t += 5
        self.assertEqual(v.leerlauf(), 5)
        a, b = socket.socketpair()
        v.neu(a)
        uhr.t += 100
        self.assertEqual(v.leerlauf(), 0)
        v.weg(a)
        uhr.t += 3
        self.assertEqual(v.leerlauf(), 3)
        b.close()

    def test_sende_und_getrennt(self):
        v = e.Verteiler()
        a, b = socket.socketpair()
        v.neu(a)
        v.sende(GGA_OHNE)
        self.assertEqual(b.recv(100), (GGA_OHNE + '\r\n').encode())
        b.close()
        v.sende(GGA_OHNE)
        self.assertEqual(v.clients, [])

    def test_sende_blockiert_nicht_bei_vollem_client(self):
        v = e.Verteiler()
        voll, voll_gegen = socket.socketpair()
        gut, gut_gegen = socket.socketpair()
        voll.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
        v.neu(voll)
        v.neu(gut)
        start = time.monotonic()
        for _ in range(5000):
            v.sende(GGA_OHNE)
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


class Verarbeiten(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.bereit = os.path.join(self.d, 'lhd-bereit')
        self.v = e.Verteiler()
        self.sp = e.PositionsSpeicher(None)

    def test_bereit(self):
        aus = io.StringIO()
        e.verarbeite(dg('lhd', 'ILhEngineCb::OnLhReady()', prio=4), self.v, self.sp, self.bereit, False, aus)
        self.assertTrue(os.path.exists(self.bereit))

    def test_nur_fehler_ins_journal(self):
        aus = io.StringIO()
        e.verarbeite(dg('gpsd', 'warnung', prio=5), self.v, self.sp, None, False, aus)
        self.assertEqual(aus.getvalue(), '')
        e.verarbeite(dg('gpsd', 'kaputt', prio=6), self.v, self.sp, None, False, aus)
        self.assertIn(' E gpsd: kaputt', aus.getvalue())

    def test_voll(self):
        aus = io.StringIO()
        e.verarbeite(dg('gpsd', 'a\nb', prio=3), self.v, self.sp, None, True, aus)
        self.assertEqual(len(aus.getvalue().splitlines()), 2)


class Gesamt(unittest.TestCase):
    """main() mit echten Sockets in einem Temp-Verzeichnis."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.logdw = os.path.join(self.d, 'socket', 'logdw')
        self.nmea = os.path.join(self.d, 'nmea.sock')
        self.pos = os.path.join(self.d, 'pos')

    def starte(self, leerlauf):
        self.rc = None
        t = threading.Thread(target=lambda: setattr(self, 'rc', e.main(
            [self.logdw, self.nmea, '--position', self.pos, '--leerlauf', str(leerlauf)])), daemon=True)
        t.start()
        for _ in range(50):
            if os.path.exists(self.logdw) and os.path.exists(self.nmea):
                break
            time.sleep(0.05)
        return t

    def test_main_endet_ohne_client(self):
        t = self.starte(0.5)
        t.join(5)
        self.assertFalse(t.is_alive())
        self.assertEqual(self.rc, 0)

    def test_main_bleibt_mit_stillem_client(self):
        c = socket.socket(socket.AF_UNIX)
        t = self.starte(0.5)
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
        self.assertEqual(open(self.pos).read(), '0.0000 0.0000\n')

    def test_socket_von_systemd(self):
        srv = socket.socket(socket.AF_UNIX)
        srv.bind(self.nmea)
        srv.listen(4)
        fd = srv.fileno()
        p = subprocess.Popen([sys.executable, e.__file__, self.logdw, '/nicht/benutzt', '--leerlauf', '30'],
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
            s.sendto(dg('gpsd', 'GL_NMEA[0][' + GGA_OHNE + '*60'), self.logdw)
            c.settimeout(3)
            self.assertEqual(c.recv(200), (GGA_OHNE + '*60\r\n').encode())
            self.assertFalse(os.path.exists('/nicht/benutzt'))
        finally:
            p.kill()
            p.wait()


if __name__ == '__main__':
    unittest.main()
```

- [ ] **Step 2: Tests laufen lassen – müssen scheitern**

Run: `cd ~/Projekte/Pixel6 && python3 -m unittest -v tools/gnss-oriole/test_logdw_empfaenger.py`
Expected: FAIL/ERROR `ModuleNotFoundError: No module named 'logdw_empfaenger'`

- [ ] **Step 3: Empfänger schreiben**

```python
#!/usr/bin/env python3
# logdw_empfaenger.py – Pixel 6 (postmarketOS, lokal, G.3)
# Ersatz für Androids logd-Schreibsocket: nimmt liblog-Datagramme der Broadcom-
# GNSS-Kette an /dev/socket/logdw an und
#  - verteilt NMEA-Sätze aus gpsd-Meldungen („GL_NMEA[0][$GPGGA,…“) an alle Clients
#    eines Unix-Sockets (GeoClue „nmea-socket“); den lauschenden Socket übergibt
#    systemd (LISTEN_FDS=1, fd 3), sonst wird er selbst angelegt,
#  - beendet sich mit Code 0, wenn --leerlauf Sekunden lang kein Client verbunden ist,
#  - schreibt die letzte Position (GGA mit Fix) höchstens einmal pro Minute,
#  - legt die Bereit-Datei an, sobald lhd „OnLhReady“ meldet,
#  - gibt nur Fehler (E/F) aus, mit GNSS_LOG=voll alles.
# Datagramm (liblog logd_writer): 11 Byte Kopf (id u8, tid u16, sec u32, nsec u32),
# Priorität u8, Tag\0, Text\0; binäre Ereignisse (id 2) werden übersprungen.
import argparse, os, re, socket, struct, sys, threading, time

NMEA_RE = re.compile(r'GL_NMEA\[\d\]\[(\$G[A-Z]{4},[^\]\s]*)')
PRIO = {2: 'V', 3: 'D', 4: 'I', 5: 'W', 6: 'E', 7: 'F'}
SD_LISTEN_FDS_START = 3


def zerlege(d):
    """liblog-Datagramm → (tid, sec, nsec, prio, tag, text) oder None."""
    if len(d) < 13:
        return None
    lid, tid, sec, nsec = struct.unpack_from('<BHII', d, 0)
    if lid == 2:
        return None
    teile = d[12:].split(b'\0')
    tag = teile[0].decode(errors='replace')
    text = teile[1].decode(errors='replace') if len(teile) > 1 else ''
    return tid, sec, nsec, d[11], tag, text


def nmea_aus(tag, text):
    """NMEA-Satz aus einer gpsd-Meldung oder None."""
    if tag != 'gpsd':
        return None
    m = NMEA_RE.search(text)
    return m.group(1) if m else None


def gga_position(satz):
    """GGA mit Fix (Qualität ≥ 1) → (breite, länge) in Grad, sonst None."""
    f = satz.split(',')
    if len(f) < 7 or not f[0].endswith('GGA'):
        return None
    try:
        if int(f[6] or 0) < 1:
            return None
        b = int(f[2][:2]) + float(f[2][2:]) / 60
        l = int(f[4][:3]) + float(f[4][3:]) / 60
    except ValueError:
        return None
    if f[3] == 'S':
        b = -b
    if f[5] == 'W':
        l = -l
    return b, l


class PositionsSpeicher:
    """Letzte Position für den nächsten Start (inject_location)."""

    def __init__(self, pfad, abstand=60.0, uhr=time.monotonic):
        self.pfad, self.abstand, self.uhr = pfad, abstand, uhr
        self.zuletzt = None

    def melde(self, satz):
        """Schreibt die Position aus satz bei Fix und erreichtem Abstand; True = geschrieben."""
        pos = gga_position(satz)
        if pos is None or not self.pfad:
            return False
        jetzt = self.uhr()
        if self.zuletzt is not None and jetzt - self.zuletzt < self.abstand:
            return False
        tmp = self.pfad + '.neu'
        try:
            with open(tmp, 'w') as f:
                f.write('%.6f %.6f\n' % pos)
            os.replace(tmp, self.pfad)
        except OSError as fehler:
            print('logdw-empfaenger: Position nicht gespeichert: %s' % fehler, file=sys.stderr, flush=True)
            return False
        self.zuletzt = jetzt
        return True


class Verteiler:
    """Clients am NMEA-Socket; misst, wie lange keiner verbunden ist."""

    def __init__(self, uhr=time.monotonic):
        self.uhr = uhr
        self.clients = []
        self.lock = threading.Lock()
        self.leer_seit = uhr()

    def neu(self, c):
        with self.lock:
            self.clients.append(c)

    def weg(self, c):
        with self.lock:
            if c in self.clients:
                self.clients.remove(c)
                if not self.clients:
                    self.leer_seit = self.uhr()
        try:
            c.close()
        except OSError:
            pass

    def sende(self, satz):
        """An alle Clients, ohne zu blockieren; wer nicht liest, verpasst den Satz."""
        daten = (satz + '\r\n').encode()
        with self.lock:
            liste = self.clients[:]
        for c in liste:
            try:
                c.send(daten, socket.MSG_DONTWAIT)
            except BlockingIOError:
                pass
            except OSError:
                self.weg(c)

    def leerlauf(self):
        """Sekunden ohne Client (0, solange einer verbunden ist)."""
        with self.lock:
            return 0.0 if self.clients else self.uhr() - self.leer_seit


def beobachte(v, c):
    """Trennung erkennen: GeoClue schickt nichts, recv liefert erst beim Schließen b''."""
    try:
        while c.recv(256):
            pass
    except OSError:
        pass
    v.weg(c)


def annehmen(v, srv):
    while True:
        c, _ = srv.accept()
        v.neu(c)
        threading.Thread(target=beobachte, args=(v, c), daemon=True).start()


def lausch_socket(pfad):
    """Lauschender NMEA-Socket: von systemd (fd 3) oder selbst angelegt."""
    if os.environ.pop('LISTEN_FDS', None) == '1':
        os.environ.pop('LISTEN_PID', None)
        return socket.socket(fileno=SD_LISTEN_FDS_START)
    try:
        os.unlink(pfad)
    except FileNotFoundError:
        pass
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.bind(pfad)
    os.chmod(pfad, 0o666)
    s.listen(4)
    return s


def logdw_socket(pfad):
    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    try:
        os.unlink(pfad)
    except FileNotFoundError:
        pass
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    s.bind(pfad)
    os.chmod(pfad, 0o666)
    s.settimeout(1.0)
    return s


def verarbeite(datagramm, v, speicher, bereit, voll, aus=sys.stdout):
    z = zerlege(datagramm)
    if z is None:
        return
    tid, sec, nsec, prio, tag, text = z
    satz = nmea_aus(tag, text)
    if satz:
        v.sende(satz)
        speicher.melde(satz)
    if bereit and tag == 'lhd' and 'OnLhReady' in text and not os.path.exists(bereit):
        open(bereit, 'w').close()
    if voll or prio >= 6:
        zeit = time.strftime('%H:%M:%S', time.localtime(sec))
        for t in text.rstrip('\n').split('\n'):
            print(f'{zeit}.{nsec // 1000000:03d} {tid:5d} {PRIO.get(prio, prio)} {tag}: {t}', file=aus, flush=True)


def main(argv=None):
    a = argparse.ArgumentParser(description='logd-Ersatz und NMEA-Verteiler für die Broadcom-GNSS-Kette')
    a.add_argument('logdw')
    a.add_argument('nmea')
    a.add_argument('--position')
    a.add_argument('--bereit')
    a.add_argument('--leerlauf', type=float, default=60.0)
    o = a.parse_args(argv)
    voll = os.environ.get('GNSS_LOG') == 'voll'
    v = Verteiler()
    speicher = PositionsSpeicher(o.position)
    srv = lausch_socket(o.nmea)
    threading.Thread(target=annehmen, args=(v, srv), daemon=True).start()
    s = logdw_socket(o.logdw)
    while v.leerlauf() < o.leerlauf:
        try:
            d = s.recv(65536)
        except socket.timeout:
            continue
        verarbeite(d, v, speicher, o.bereit, voll)
    return 0


if __name__ == '__main__':
    sys.exit(main())
```

- [ ] **Step 4: Tests laufen lassen – müssen bestehen**

Run: `cd ~/Projekte/Pixel6 && python3 -m unittest -v tools/gnss-oriole/test_logdw_empfaenger.py`
Expected: alle Tests `ok`, `OK` am Ende. Schlägt `test_sende_blockiert_nicht_bei_vollem_client` fehl, weil der Kernel den Puffer größer rundet: nicht den Test aufweichen, sondern prüfen, ob `send` blockiert (dann fehlt `MSG_DONTWAIT`).

- [ ] **Step 5: Commit**

```bash
git add tools/gnss-oriole/logdw_empfaenger.py tools/gnss-oriole/test_logdw_empfaenger.py
git commit -m "G.3: Empfänger mit Socket-Übernahme, Leerlauf-Ende, letzter Position, lhd-Bereit (mit Tests)"
git push
```

---

### Task 2: Startskripte, Units, Paketvorlage, Export-Skript

**Files:**
- Create: `tools/gnss-oriole/gnss-oriole-start`, `tools/gnss-oriole/gnss-oriole-kette`, `tools/gnss-oriole/gnss-oriole-lto`
- Create: `tools/gnss-oriole/gnss-oriole.socket`, `tools/gnss-oriole/gnss-oriole.service`, `tools/gnss-oriole/gnss-oriole-lto.service`, `tools/gnss-oriole/gnss-oriole-lto.timer`
- Create: `tools/gnss-oriole/90-oriole-gnss.conf`, `tools/gnss-oriole/gnss-oriole.tmpfiles`, `tools/gnss-oriole/APKBUILD`
- Create: `scripts/export-gnss.sh`
- Create (lokal, nicht im Repo): `stock/gnss-root.tar`, `pmaports/device/testing/gnss-google-oriole/*`

**Interfaces:**
- Consumes: Empfänger-Aufruf aus Task 1.
- Produces: Paket `gnss-google-oriole` (pkgver 1, pkgrel 0) mit den Pfaden aus der Spec 3.1; `scripts/export-gnss.sh` füllt `pmaports/device/testing/gnss-google-oriole/` und ruft `pmbootstrap checksum`.

- [ ] **Step 1: `gnss-oriole-start` schreiben**

```sh
#!/bin/sh
# gnss-oriole-start – Pixel 6 (lokal, G.3): Hauptprozess von gnss-oriole.service.
# Lädt die SELinux-Dummy-Richtlinie, startet den Empfänger (übernimmt den Socket
# von systemd über LISTEN_FDS) und die Android-Kette im eigenen Mount-Namespace.
# Endet der Empfänger (Leerlauf) → Kette stoppen, Code 0; endet die Kette → Fehler.
L=/usr/lib/gnss-oriole
D=/var/lib/gnss-oriole
B=/run/gnss-oriole/lhd-bereit
XML=/vendor/etc/gnss/gps.xml
ERSATZ_POSITION=
[ -r /etc/gnss-oriole.conf ] && . /etc/gnss-oriole.conf

mountpoint -q /sys/fs/selinux || mount -t selinuxfs selinuxfs /sys/fs/selinux || exit 1
[ "$(cat /sys/fs/selinux/deny_unknown)" = 0 ] || cat $L/dummy.pol > /sys/fs/selinux/load || exit 1

POS=
if [ -r $D/letzte-position ] && read BR LA < $D/letzte-position && [ -n "$LA" ]; then
	POS="$BR $LA 50000"
elif [ -n "$ERSATZ_POSITION" ]; then
	POS=$ERSATZ_POSITION
fi

rm -f $B
if [ "${GNSS_LOG:-}" = voll ]; then
	XML=/vendor/etc/gnss/gps-diagnose.xml
	mkdir -p $D/log
	python3 $L/logdw_empfaenger.py /dev/socket/logdw /run/gnss-share.sock \
		--position $D/letzte-position --bereit $B > $D/log/logcat-$(date +%Y%m%d-%H%M%S).txt 2>&1 &
else
	python3 $L/logdw_empfaenger.py /dev/socket/logdw /run/gnss-share.sock \
		--position $D/letzte-position --bereit $B &
fi
EMPF=$!
unset LISTEN_FDS LISTEN_PID LISTEN_FDNAMES
i=0
while [ ! -S /dev/socket/logdw ] && [ $i -lt 20 ]; do sleep 0.25; i=$((i + 1)); done

unshare -m $L/gnss-oriole-kette $L/root $D $B "$XML" "$POS" 3>&- &
KETTE=$!
echo "gnss-oriole: Kette gestartet (Position: ${POS:-keine})"

stopp() {
	kill -TERM $KETTE 2>/dev/null
	wait $KETTE
	kill -TERM $EMPF 2>/dev/null
	wait $EMPF
}
trap 'stopp; exit 0' TERM INT

while kill -0 $EMPF 2>/dev/null && kill -0 $KETTE 2>/dev/null; do sleep 1; done
if kill -0 $KETTE 2>/dev/null; then
	wait $EMPF
	RC=$?
	echo "gnss-oriole: Leerlauf (Empfänger $RC), Kette wird gestoppt"
	kill -TERM $KETTE
	wait $KETTE
	exit $RC
fi
wait $KETTE
RC=$?
echo "gnss-oriole: Kette beendet mit $RC" >&2
kill -TERM $EMPF 2>/dev/null
wait $EMPF
[ $RC = 0 ] && exit 1
exit $RC
```

- [ ] **Step 2: `gnss-oriole-kette` schreiben**

```sh
#!/bin/sh
# gnss-oriole-kette – läuft per unshare -m im eigenen Mount-Namespace:
# Aufruf: gnss-oriole-kette <chroot> <datenverz> <bereit-datei> <gps.xml in der chroot> "<breite länge genauigkeit>"
# Bindet /dev, /proc, /sys, selinuxfs und das Datenverzeichnis ein, startet
# vndservicemanager, fake-sensorservice, lhd (wartet ≤ 20 s auf „bereit“), gpsd und
# gnss-bridge. SIGTERM → Bridge per SIGINT (stop/cleanup), dann Rest, Code 0.
# Stirbt ein Teil → Rest stoppen, Code 1; lhd nicht bereit → Code 2.
R=$1 D=$2 B=$3 XML=$4 POS=$5
mount --bind /dev "$R/dev" && mount -t proc proc "$R/proc" && mount --bind /sys "$R/sys" &&
	mount -t selinuxfs selinuxfs "$R/sys/fs/selinux" && mount --bind "$D" "$R/data/vendor/gps" || exit 9

c() { chroot "$R" "$@"; }
PIDS=
BRIDGE=

aufraeumen() {
	if [ -n "$BRIDGE" ] && kill -0 $BRIDGE 2>/dev/null; then
		kill -INT $BRIDGE
		i=0
		while kill -0 $BRIDGE 2>/dev/null && [ $i -lt 40 ]; do sleep 0.25; i=$((i + 1)); done
	fi
	kill -TERM $BRIDGE $PIDS 2>/dev/null
	sleep 1
	kill -KILL $BRIDGE $PIDS 2>/dev/null
	wait
}
trap 'aufraeumen; exit 0' TERM INT

rm -f "$D/nmea_out"
mkfifo -m 666 "$D/nmea_out"
cat "$D/nmea_out" > /dev/null &
PIDS="$PIDS $!"
c /vendor/bin/vndservicemanager /dev/vndbinder &
PIDS="$PIDS $!"
sleep 1
c /vendor/bin/fake-sensorservice &
PIDS="$PIDS $!"
c /vendor/bin/hw/lhd /vendor/etc/gnss/lhd.conf &
PIDS="$PIDS $!"
i=0
while [ ! -e "$B" ]; do
	i=$((i + 1))
	if [ $i -gt 80 ]; then
		echo "gnss-oriole: lhd nach 20 s nicht bereit" >&2
		aufraeumen
		exit 2
	fi
	sleep 0.25
done
c /vendor/bin/preload-exec /vendor/lib64/libgnss-shim.so /vendor/bin/hw/gpsd -c "$XML" &
PIDS="$PIDS $!"
sleep 3
# $POS absichtlich ohne Anführungszeichen: leer = keine Position, sonst drei Argumente
c /vendor/bin/gnss-bridge /data/vendor/gps/nmea.sock 1000 $POS &
BRIDGE=$!

while kill -0 $BRIDGE 2>/dev/null; do
	for p in $PIDS; do
		if ! kill -0 $p 2>/dev/null; then
			echo "gnss-oriole: Prozess $p der Kette beendet" >&2
			aufraeumen
			exit 1
		fi
	done
	sleep 1
done
echo "gnss-oriole: gnss-bridge beendet" >&2
aufraeumen
exit 1
```

- [ ] **Step 3: `gnss-oriole-lto` schreiben**

```sh
#!/bin/sh
# gnss-oriole-lto – lädt die Broadcom-LTO-Datei (Bahnvorhersage, 4 Tage gültig).
D=/var/lib/gnss-oriole
URL=http://gllto2.glpals.com/4day/v5/latest/lto2.dat
rm -f $D/lto2.dat.neu
wget -q -T 60 -O $D/lto2.dat.neu "$URL" || { rm -f $D/lto2.dat.neu; echo "gnss-oriole-lto: Download fehlgeschlagen" >&2; exit 1; }
GR=$(stat -c %s $D/lto2.dat.neu)
if [ "$GR" -le 50000 ]; then
	rm -f $D/lto2.dat.neu
	echo "gnss-oriole-lto: Datei zu klein ($GR Byte)" >&2
	exit 1
fi
mv $D/lto2.dat.neu $D/lto2.dat
echo "gnss-oriole-lto: lto2.dat aktualisiert ($GR Byte)"
```

- [ ] **Step 4: Units, Drop-in, tmpfiles**

`tools/gnss-oriole/gnss-oriole.socket`:
```ini
[Unit]
Description=GPS (Broadcom-Kette) bei Bedarf – NMEA-Socket für GeoClue

[Socket]
ListenStream=/run/gnss-share.sock
SocketMode=0666
Accept=no

[Install]
WantedBy=sockets.target
```

`tools/gnss-oriole/gnss-oriole.service`:
```ini
[Unit]
Description=GPS (Broadcom-Kette in der Android-Chroot)
Requires=gnss-oriole.socket
After=gnss-oriole.socket

[Service]
Type=simple
ExecStart=/usr/lib/gnss-oriole/gnss-oriole-start
RuntimeDirectory=gnss-oriole
KillMode=mixed
TimeoutStopSec=15
```

`tools/gnss-oriole/gnss-oriole-lto.service`:
```ini
[Unit]
Description=GPS: LTO-Bahndaten laden
Wants=network-online.target
After=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/lib/gnss-oriole/gnss-oriole-lto
```

`tools/gnss-oriole/gnss-oriole-lto.timer`:
```ini
[Unit]
Description=GPS: LTO-Bahndaten täglich laden

[Timer]
OnCalendar=daily
OnBootSec=5min
Persistent=true
RandomizedDelaySec=1h

[Install]
WantedBy=timers.target
```

`tools/gnss-oriole/90-oriole-gnss.conf`:
```ini
# Pixel 6 (lokal, G.3): NMEA der Broadcom-Kette; die Verbindung startet gnss-oriole.service
[network-nmea]
enable=true
nmea-socket=/run/gnss-share.sock
```

`tools/gnss-oriole/gnss-oriole.tmpfiles`:
```
d /var/lib/gnss-oriole 0755 root root -
```

- [ ] **Step 5: `tools/gnss-oriole/APKBUILD` schreiben**

```sh
# Lokal und privat: GPS des Pixel 6 – Broadcom-Kette (lhd/gpsd aus dem Stock-Image
# Android 17 CP3A.261005.002.A1) in einer bionic-Chroot, gestartet bei Bedarf über
# systemd-Socket-Aktivierung (GeoClue). Nicht veröffentlichen.
# Quelle der Dateien: tools/gnss-oriole/ und scripts/export-gnss.sh im Pixel6-Repo.
pkgname=gnss-google-oriole
pkgver=1
pkgrel=0
pkgdesc="GPS des Pixel 6 (Broadcom-Kette, bei Bedarf, privat)"
url="https://developers.google.com/android/images"
arch="aarch64"
license="proprietary"
depends="python3 geoclue"
options="!check !strip !archcheck !tracedeps pmb:cross-native"
source="
	android-gnss-root.tar.gz
	dummy.pol
	logdw_empfaenger.py
	gnss-oriole-start
	gnss-oriole-kette
	gnss-oriole-lto
	gnss-oriole.socket
	gnss-oriole.service
	gnss-oriole-lto.service
	gnss-oriole-lto.timer
	90-oriole-gnss.conf
	gnss-oriole.tmpfiles
"

package() {
	local l="$pkgdir"/usr/lib/gnss-oriole s="$pkgdir"/usr/lib/systemd/system
	mkdir -p "$l"
	tar -xzf "$srcdir"/android-gnss-root.tar.gz -C "$l" --no-same-owner
	install -Dm644 "$srcdir"/dummy.pol "$l"/dummy.pol
	install -Dm644 "$srcdir"/logdw_empfaenger.py "$l"/logdw_empfaenger.py
	install -Dm755 "$srcdir"/gnss-oriole-start "$l"/gnss-oriole-start
	install -Dm755 "$srcdir"/gnss-oriole-kette "$l"/gnss-oriole-kette
	install -Dm755 "$srcdir"/gnss-oriole-lto "$l"/gnss-oriole-lto
	for u in gnss-oriole.socket gnss-oriole.service gnss-oriole-lto.service gnss-oriole-lto.timer; do
		install -Dm644 "$srcdir"/$u "$s"/$u
	done
	mkdir -p "$s"/sockets.target.wants "$s"/timers.target.wants
	ln -s ../gnss-oriole.socket "$s"/sockets.target.wants/gnss-oriole.socket
	ln -s ../gnss-oriole-lto.timer "$s"/timers.target.wants/gnss-oriole-lto.timer
	install -Dm644 "$srcdir"/90-oriole-gnss.conf "$pkgdir"/etc/geoclue/conf.d/90-oriole-gnss.conf
	install -Dm644 "$srcdir"/gnss-oriole.tmpfiles "$pkgdir"/usr/lib/tmpfiles.d/gnss-oriole.conf
}
```
(`sha512sums` ergänzt `pmbootstrap checksum` in Step 7.)

- [ ] **Step 6: `scripts/export-gnss.sh` schreiben**

```bash
#!/bin/bash
# export-gnss.sh – Pixel 6 (lokal, G.3): füllt das private pmaports-Paket
# gnss-google-oriole. Läuft auf dem Baurechner (NDK r27c unter quellen/werkzeuge/).
#  1. Chroot-Abzug vom Handy (einmalig) nach stock/gnss-root.tar – ohne data/, *.alt,
#     *.orig und ohne eigene Programme (die werden hier neu gebaut)
#  2. NDK-Programme bauen, Konfigurationen erzeugen, Tarball deterministisch packen
#  3. Paketdateien kopieren, pmbootstrap checksum
# Umgebung: HANDY (Standard user@172.16.42.1)
set -euo pipefail
R=$(cd "$(dirname "$0")/.." && pwd)
T=$R/tools/gnss-oriole
P=$R/pmaports/device/testing/gnss-google-oriole
CC=$R/quellen/werkzeuge/android-ndk-r27c/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android30-clang
HANDY=${HANDY:-user@172.16.42.1}
ABZUG=$R/stock/gnss-root.tar
W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT

if [ ! -f "$ABZUG" ]; then
	echo "Chroot-Abzug vom Handy → $ABZUG"
	ssh "$HANDY" 'cd /opt/android-gnss && tar -cf - --exclude=./data --exclude="*.alt" --exclude="*.orig" \
		--exclude=./vendor/bin/gnss-bridge --exclude=./vendor/bin/fake-sensorservice \
		--exclude=./vendor/bin/preload-exec --exclude=./vendor/lib64/libgnss-shim.so .' > "$ABZUG.neu"
	scp -q "$HANDY":/opt/gnss-selinux/dummy.pol "$R/stock/gnss-dummy.pol"
	mv "$ABZUG.neu" "$ABZUG"
fi

mkdir -p "$W/root"
tar -xf "$ABZUG" -C "$W/root"
mkdir -p "$W/root/data/vendor/gps" "$W/root/dev" "$W/root/proc" "$W/root/sys"
"$CC" -O2 -Wall -o "$W/root/vendor/bin/gnss-bridge" "$R/tools/gnss-bridge/gnss-bridge.c"
"$CC" -O2 -Wall -o "$W/root/vendor/bin/fake-sensorservice" "$R/tools/gnss-bridge/fake-sensorservice.c"
"$CC" -O2 -Wall -o "$W/root/vendor/bin/preload-exec" "$R/tools/gnss-bridge/preload-exec.c"
"$CC" -O2 -Wall -shared -fPIC -o "$W/root/vendor/lib64/libgnss-shim.so" "$R/tools/gnss-bridge/gnss-shim.c"

G=$W/root/vendor/etc/gnss
# Normalbetrieb: NMEA über das Android-Log (LOGCAT), nur Warnungen
grep -q 'Log="LOGCAT"' "$G/gps.xml" && grep -q 'LogFacMask="LOG_NMEA"' "$G/gps.xml" &&
	grep -q 'IgnoreInjectedSystemTime="false"' "$G/gps.xml" && grep -q 'SensorsMask="0x0"' "$G/gps.xml" ||
	{ echo "gps.xml im Abzug ist nicht im NMEA-Normalbetrieb" >&2; exit 1; }
sed -e 's/LogPriMask="LOG_WARNING"/LogPriMask="LOG_DEBUG"/' \
	-e 's/LogFacMask="LOG_NMEA"/LogFacMask="LOG_DEFAULT_FULL"/' "$G/gps.xml" > "$G/gps-diagnose.xml"
# lhd: Log ins Android-Log statt Datei – der Empfänger braucht „OnLhReady“ als Bereit-Meldung
sed -i -e 's/^Log=FILE/Log=LOGCAT/' "$G/lhd.conf"
grep -q '^LogEnabled=true' "$G/lhd.conf" && grep -q '^Log=LOGCAT' "$G/lhd.conf" ||
	{ echo "lhd.conf: Log nicht auf LOGCAT" >&2; exit 1; }

mkdir -p "$P"
tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner --format=gnu -C "$W" -cf - root |
	gzip -n -9 > "$P/android-gnss-root.tar.gz"
cp "$R/stock/gnss-dummy.pol" "$P/dummy.pol"
cp "$T/logdw_empfaenger.py" "$T/gnss-oriole-start" "$T/gnss-oriole-kette" "$T/gnss-oriole-lto" \
	"$T/gnss-oriole.socket" "$T/gnss-oriole.service" "$T/gnss-oriole-lto.service" "$T/gnss-oriole-lto.timer" \
	"$T/90-oriole-gnss.conf" "$T/gnss-oriole.tmpfiles" "$P/"
# APKBUILD aus der Vorlage, sha512sums aus dem bestehenden Paket behalten pmbootstrap checksum vor
cp "$T/APKBUILD" "$P/APKBUILD"
ls -la "$P"
echo "Weiter: pmbootstrap checksum gnss-google-oriole && pmbootstrap build --lax gnss-google-oriole"
```

- [ ] **Step 7: Ausführbar machen, Export laufen lassen, Prüfsummen**

```bash
cd ~/Projekte/Pixel6
chmod +x scripts/export-gnss.sh tools/gnss-oriole/gnss-oriole-start tools/gnss-oriole/gnss-oriole-kette tools/gnss-oriole/gnss-oriole-lto
sh -n tools/gnss-oriole/gnss-oriole-start && sh -n tools/gnss-oriole/gnss-oriole-kette && sh -n tools/gnss-oriole/gnss-oriole-lto
scripts/export-gnss.sh
pmbootstrap checksum gnss-google-oriole
```
Expected: `sh -n` ohne Ausgabe; Export listet 13 Dateien in `pmaports/device/testing/gnss-google-oriole/`, Tarball 8–15 MB. Zweiter Export-Lauf: `sha512sum pmaports/device/testing/gnss-google-oriole/android-gnss-root.tar.gz` gleich wie beim ersten (deterministisch). Vorher muss auf dem Handy `/opt/android-gnss/vendor/etc/gnss/gps.xml` im Normalbetrieb stehen (seit 2026-10-15 07:52 der Fall).

- [ ] **Step 8: Paket bauen (außerhalb der Sandbox)**

Run: `cd ~/Projekte/Pixel6/pmaports && pmbootstrap build --lax gnss-google-oriole`
Expected: `Done`; Paket unter `~/.local/var/pmbootstrap/packages/edge/aarch64/gnss-google-oriole-1-r0.apk`. Inhalt prüfen: `tar -tzf <apk> | grep -E 'usr/lib/gnss-oriole/(gnss-oriole-start|root/vendor/bin/hw/gpsd|root/data/vendor/gps/)|sockets.target.wants'` → alle vier Treffer.

- [ ] **Step 9: Commits (Repo + pmaports)**

```bash
cd ~/Projekte/Pixel6
git add tools/gnss-oriole scripts/export-gnss.sh
git commit -m "G.3: Startskripte, Units, Paketvorlage und Export für gnss-google-oriole"
git push
cd pmaports && git add device/testing/gnss-google-oriole
git commit -m "local: gnss-google-oriole: GPS bei Bedarf (Broadcom-Kette, privat)"
```
Danach `patches/pmaports/` neu exportieren (Befehl `docs/laptop-setup.md`, Abschnitt „Lokale pmaports-Commits als Patches“), im Pixel6-Repo committen und pushen.

---

### Task 3: Installation und Abnahme auf dem Handy

**Files:**
- Modify: `logbuch.md`, `CLAUDE.md` (Status)

**Interfaces:**
- Consumes: `gnss-google-oriole-1-r0.apk` aus Task 2.

- [ ] **Step 1: Handbetrieb abräumen, Paket installieren**

```bash
scp ~/.local/var/pmbootstrap/packages/edge/aarch64/gnss-google-oriole-1-r0.apk user@172.16.42.1:/tmp/
ssh user@172.16.42.1 'echo <PIN> | sudo -S -p "" sh -c "
pkill -x gnss-bridge; pkill -x gpsd; pkill -x lhd; pkill -f logdw-empfaenger; true
rm -f /run/gnss-share.sock /etc/geoclue/conf.d/90-oriole-gnss.conf
apk add --no-network --allow-untrusted /tmp/gnss-google-oriole-1-r0.apk
systemd-tmpfiles --create /usr/lib/tmpfiles.d/gnss-oriole.conf
cp /opt/android-gnss/data/vendor/gps/lto2.dat /var/lib/gnss-oriole/ 2>/dev/null
systemctl daemon-reload
systemctl start gnss-oriole.socket gnss-oriole-lto.timer
systemctl restart geoclue
systemctl status --no-pager gnss-oriole.socket | head -5"'
```
Expected: apk `OK`, Socket `active (listening)`, `/run/gnss-share.sock` vorhanden.

- [ ] **Step 2: Ohne Client keine Kette**

Run (nach 2 min Wartezeit): `ssh user@172.16.42.1 'pgrep -l -x gpsd; pgrep -l -x lhd; systemctl is-active gnss-oriole.service'`
Expected: keine Prozesse, `inactive`.

- [ ] **Step 3: Fix über GeoClue (Handy am Fenster)**

```bash
ssh user@172.16.42.1 'date +%T; timeout 200 /usr/libexec/geoclue-2.0/demos/where-am-i -t 180 -a 8 2>&1 | grep -E "Accuracy|Latitude" | tail -4; date +%T
journalctl -u gnss-oriole.service --no-pager -n 20 -o short-precise'
```
Expected: im Journal „Kette gestartet (Position: …)“, kein „lhd nach 20 s nicht bereit“ (sonst: meldet lhd „OnLhReady“ mit `Log=LOGCAT` nicht? → mit `GNSS_LOG=voll` nachsehen, welche lhd-Meldung die Bereitschaft anzeigt, und den Empfänger anpassen); `where-am-i` meldet eine Genauigkeit unter 100 m (statt 25000 m IP-Ortung). Zeit bis zum ersten GPS-Wert notieren.

- [ ] **Step 4: Ende nach Leerlauf**

Run (75 s nach Ende von Step 3): `ssh user@172.16.42.1 'systemctl show -p ActiveState,Result,ExecMainStatus gnss-oriole.service; pgrep -l -f "gpsd|lhd|gnss-bridge|vndservicemanager|fake-sensor|logdw_empfaenger"; cat /var/lib/gnss-oriole/letzte-position'`
Expected: `ActiveState=inactive`, `Result=success`, `ExecMainStatus=0`, keine Prozesse, Positionsdatei mit zwei Zahlen.

- [ ] **Step 5: Zweiter Start mit gespeicherter Position**

Step 3 wiederholen. Expected: Journal „Kette gestartet (Position: <breite> <länge> 50000)“; Zeit bis zum Fix ≤ erster Lauf.

- [ ] **Step 6: Fehlerfall lhd**

```bash
ssh user@172.16.42.1 'timeout 90 /usr/libexec/geoclue-2.0/demos/where-am-i -t 80 >/dev/null 2>&1 &
sleep 30; echo <PIN> | sudo -S -p "" pkill -x lhd; sleep 20
systemctl show -p ActiveState,Result,ExecMainStatus gnss-oriole.service; pgrep -l -f "gpsd|gnss-bridge|logdw_empfaenger"'
```
Expected: `Result=exit-code`, `ExecMainStatus=1`, keine Restprozesse. Danach Step 3 erneut kurz (60 s) → Kette startet wieder.

- [ ] **Step 7: Fehlerfall „lhd nie bereit“**

```bash
ssh user@172.16.42.1 'echo <PIN> | sudo -S -p "" sh -c "modprobe -r bcm47765 || true"
timeout 60 /usr/libexec/geoclue-2.0/demos/where-am-i -t 50 >/dev/null 2>&1; sleep 5
journalctl -u gnss-oriole.service --no-pager -n 5; systemctl show -p Result,ExecMainStatus gnss-oriole.service
echo <PIN> | sudo -S -p "" modprobe bcm47765'
```
Expected: „lhd nach 20 s nicht bereit“, `ExecMainStatus=2`, Dienst endet innerhalb ~30 s nach Start (nicht erst nach dem Leerlauf). Lässt sich das Modul nicht entladen (in Benutzung), Step überspringen und im Logbuch vermerken.

- [ ] **Step 8: LTO-Dienst von Hand**

Run: `ssh user@172.16.42.1 'echo <PIN> | sudo -S -p "" systemctl start gnss-oriole-lto.service; journalctl -u gnss-oriole-lto.service -n 3 --no-pager; ls -la /var/lib/gnss-oriole/lto2.dat; systemctl list-timers gnss-oriole-lto.timer --no-pager'`
Expected: „lto2.dat aktualisiert (… Byte)“ mit > 50000 Byte, Timer mit nächstem Termin.

- [ ] **Step 9: Logbuch, Status, Commit**

Ergebnisse von Step 1–8 ins `logbuch.md` (Zeiten, Fix-Dauer, Codes), `CLAUDE.md`-Status G.3 aktualisieren, commit + push.

---

### Task 4: Gerätepaket, Neustart, Strom

**Files:**
- Modify: `pmaports/device/testing/device-google-oriole/APKBUILD` (`depends` + `gnss-google-oriole`, `pkgrel=12`)
- Modify: `logbuch.md`, `CLAUDE.md`

- [ ] **Step 1: Abhängigkeit ergänzen und bauen**

In `depends` alphabetisch nach `firmware-google-oriole-wlan` die Zeile `	gnss-google-oriole` einfügen, `pkgrel=11` → `pkgrel=12`. Dann:
```bash
cd ~/Projekte/Pixel6/pmaports && pmbootstrap build --lax device-google-oriole
scp ~/.local/var/pmbootstrap/packages/edge/aarch64/device-google-oriole-6-r12.apk user@172.16.42.1:/tmp/
ssh user@172.16.42.1 'echo <PIN> | sudo -S -p "" apk add --no-network --allow-untrusted /tmp/device-google-oriole-6-r12.apk'
```
Expected: Build `Done`, apk `OK`.

- [ ] **Step 2: Neustart, Abnahme ohne Eingriff**

Nach dem Neustart (Nutzer entsperrt, USB-Modus „Developer“, SSH per Skill `oriole-ssh`): Task 3 Step 2 und Step 3 wiederholen. Expected: wie dort; SELinux-Richtlinie wird vom Dienst geladen (`cat /sys/fs/selinux/deny_unknown` → 0 erst nach dem ersten Start).

- [ ] **Step 3: Phosh-Karten-App**

Nutzer öffnet die Karten-App (GNOME Maps o. ä.) am Fenster und prüft, ob die Position (genauer Kreis) erscheint; App schließen, nach ~75 s `systemctl is-active gnss-oriole.service` → `inactive`.

- [ ] **Step 4: Strom**

Mit `~/stromlog5d.sh` (Kabel ab, Display aus): 10 min ohne GPS; dann 10 min mit laufendem `where-am-i -t 600` (Display aus). Expected: Grundlast ohne GPS wie vor G.3 (~200 mA, Vergleich Logbuch 5d.2); Mehrverbrauch mit GPS notieren. Liegt die Grundlast deutlich höher, prüfen, ob der Chip nach dem Stopp im Standby ist (`cat …/spi0.0/nstandby`).

- [ ] **Step 5: Commits**

pmaports-Commit `local: device-google-oriole: GPS-Paket als Abhängigkeit, pkgrel 12`, Patches neu exportieren, Logbuch/Status, commit + push.

---

### Task 5: Übergang abschließen

**Files:**
- Delete: `scripts/gnss-test.sh`, `scripts/logdw-empfaenger.py`
- Modify: `CLAUDE.md` (Fakten-Abschnitt GPS: Dienst statt Testkette, Notschalter), `docs/superpowers/specs/2026-10-15-pixel6-g3-gps-dauerbetrieb-design.md` (Kopf: Umsetzung erledigt), `logbuch.md`

- [ ] **Step 1: Handbetrieb vom Handy entfernen**

```bash
ssh user@172.16.42.1 'echo <PIN> | sudo -S -p "" rm -rf /opt/android-gnss /opt/gnss-test.sh /opt/gnss-test.sh.alt /opt/logdw-empfaenger.py /opt/gnss-gps.xml.nmea /opt/gnss-conf-aus /opt/gnss-selinux'
```
Vorher prüfen, dass `stock/gnss-root.tar` und `stock/gnss-dummy.pol` auf dem Baurechner liegen (Abzug aus Task 2).

- [ ] **Step 2: Abgelöste Skripte aus dem Repo, Doku**

`git rm scripts/gnss-test.sh scripts/logdw-empfaenger.py`; in `CLAUDE.md` den GPS-Fakteneintrag auf den Dienst umstellen: Paket `gnss-google-oriole`, Units `gnss-oriole.socket`/`.service`/`-lto.timer`, Daten `/var/lib/gnss-oriole`, Diagnose per Drop-in `Environment=GNSS_LOG=voll`, Notschalter `systemctl mask --now gnss-oriole.socket`, Export `scripts/export-gnss.sh`. Spec-Kopf: „Umsetzung: erledigt (Datum)“. Commit + push.

- [ ] **Step 3: Abschluss-Review**

`superpowers:requesting-code-review` über die G.3-Commits (Empfänger, Skripte, Units, APKBUILD, Export); Befunde einarbeiten, ggf. pkgrel erhöhen, neu bauen und kurz Task 3 Step 3–4 wiederholen.
