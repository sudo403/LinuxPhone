#!/usr/bin/env python3
"""Pixel 6 im USB-Rettungsmodus („Pixel ROM Recovery“, 18d1:4f00) in Fastboot bringen.

Beantwortet die Anfragen des Handys mit den ORIGINALEN, signierten Stufen aus dem
Factory-Image (stock/eub/, entpackt aus bootloader-oriole-*.img). Alles landet nur im
RAM, geschrieben wird nichts.

Geht nur, wenn BL1 noch vom Speicher startet und erst die nächste Stufe über USB
verlangt – die erste Anfrage lautet dann DPM. Verlangt das ROM selbst BL1, hilft das
Programm nicht: Googles BL1 ist nicht für USB freigegeben („bl1 header fail“).
Protokoll: docs/2026-12-21-slot-merker-rettung.md.
"""
import argparse, glob, os, re, struct, sys, time

KOPF = 4096
# Anfrage -> (Kennung bei 0x400, Teil)
STUFEN = {
    'BL1': ('APBL', 'ganz'), 'EPBL': ('EPBL', 'ganz'), 'EPBB': ('EPBL', 'rumpf'),
    'BL2': ('BL2', 'kopf'), 'BL2B': ('BL2', 'rumpf'), 'GSA1': ('GSA1', 'ganz'),
    'ABL': ('ABL', 'kopf'), 'ABLB': ('ABL', 'rumpf'), 'TZSW': ('TZSW', 'kopf'),
    'TZSB': ('TZSW', 'rumpf'), 'LDFW': ('LDFW', 'kopf'), 'LDFB': ('LDFW', 'rumpf'),
    'BL31': ('BL31', 'kopf'), 'BL3B': ('BL31', 'rumpf'),
}

def log(*a):
    # Die ROM-Kennung enthält die Seriennummer des Chips: nur die SoC-Nummer zeigen.
    t = re.sub(r'\b(0984)[0-9a-f]{8,}', r'\1…', ' '.join(map(str, a)))
    print(f'{time.strftime("%H:%M:%S")} {t}', flush=True)

def lade(ordner):
    bilder = {}
    for f in sorted(glob.glob(os.path.join(ordner, '*.bin'))):
        b = open(f, 'rb').read()
        if len(b) > KOPF:
            bilder[b[0x400:0x404].rstrip(b'\0').decode('ascii', 'replace')] = b
    fehlt = {k for k, _ in STUFEN.values()} - bilder.keys()
    if fehlt:
        sys.exit(f'Stufen fehlen in {ordner}: {sorted(fehlt)}')
    return bilder

def nutzlast(bilder, stufe):
    if stufe == 'DPM':
        return bytes(KOPF)          # kein DPM im Factory-Image, wie tensor-usbdl
    kennung, teil = STUFEN[stufe]
    b = bilder[kennung]
    return {'ganz': b, 'kopf': b[:KOPF], 'rumpf': b[KOPF:]}[teil]

def rahmen(daten):
    return b'\x1bDNW' + struct.pack('<I', len(daten) + 10) + daten + b'\xff\xff'

def finde():
    for t in glob.glob('/sys/class/tty/ttyACM*'):
        d = os.path.realpath(t + '/device/..')
        try:
            v = open(d + '/idVendor').read().strip() + ':' + open(d + '/idProduct').read().strip()
        except OSError:
            continue
        if v == '18d1:4f00':
            return '/dev/' + os.path.basename(t)

class Sitzung:
    def __init__(self, bilder):
        self.bilder, self.anfrage, self.erste, self.fertig = bilder, None, None, []

    def zeile(self, z):
        """Eine Zeile des Handys auswerten; True = Abbruch."""
        if not z:
            return False
        m = re.search(r'eub:req:(\w+):(\w+)', z)
        if m:
            if not m[1].startswith('0984'):
                log('Fremder Chip, Abbruch'); return True
            st = m[2].upper()
            if st != self.anfrage:
                log('< Anfrage', st)
            self.anfrage = st
            if self.erste is None:
                self.erste = st
                if st == 'BL1':
                    log('Das ROM verlangt BL1: BL1 lief nicht vom Speicher. Abbruch, nichts gesendet.')
                    log('Neu starten NUR mit der Einschalttaste, ohne Lautstärketasten.')
                    return True
            return False
        log('<', z)
        return 'header fail' in z or 'eub:nak' in z or 'irom_booting_failure' in z

    def bediene(self, port, ende):
        """Bis zum Trennen bedienen. 0 = getrennt, 1 = Abbruch, 2 = Zeit um."""
        puffer, letzte = b'', time.time()
        while time.time() < ende:
            try:
                d = port.read(4096)
            except OSError:
                return 0
            if d:
                letzte = time.time()
                puffer += d
                *zeilen, puffer = re.split(rb'[\r\n\0]+', puffer)
                for z in zeilen:
                    z = z.decode('ascii', 'replace')
                    if z == 'C':
                        puffer = b'C' + puffer
                    elif z.startswith('C') and 'eub:' in z:
                        if self.zeile(z[1:]): return 1
                    elif self.zeile(z):
                        return 1
            if puffer == b'C' or puffer == b'CC':
                puffer = b''
                st = self.anfrage
                if st is None:
                    continue
                if st != 'DPM' and st not in STUFEN:
                    log('Unbekannte Stufe', st); return 1
                if self.fertig.count(st) >= 5:
                    log('Stufe', st, 'fünfmal gesendet, Abbruch'); return 1
                f, t0 = rahmen(nutzlast(self.bilder, st)), time.time()
                try:
                    for i in range(0, len(f), 10240):
                        port.write(f[i:i + 10240])
                    port.flush()
                except OSError as e:
                    log('> getrennt beim Senden von', st, e); return 0
                self.fertig.append(st)
                log(f'> {st}: {len(f) - 10} Bytes in {time.time() - t0:.2f} s')
                self.anfrage = None
        return 2

def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--stufen', default=os.path.join(os.path.dirname(__file__), '../../stock/eub'))
    p.add_argument('--warten', type=float, default=3600, help='Sekunden bis das Handy erscheint')
    p.add_argument('--port', help='fester Anschluss (Test)')
    a = p.parse_args()
    import serial
    s = Sitzung(lade(a.stufen))
    ende = time.time() + a.warten
    log('Warte auf das Handy (18d1:4f00) …')
    while time.time() < ende:
        dev = a.port or finde()
        if not dev:
            if s.fertig and os.system('fastboot devices 2>/dev/null | grep -q fastboot') == 0:
                log('Fastboot ist da. Gesendet:', *s.fertig); return 0
            time.sleep(0.05)
            continue
        try:
            port = serial.Serial(dev, 115200, timeout=0.05, write_timeout=30, exclusive=True)
        except (OSError, serial.SerialException) as e:
            time.sleep(0.1); continue
        log('Verbunden:', dev)
        r = s.bediene(port, ende)
        try: port.close()
        except OSError: pass
        if r == 1: return 1
        log('Verbindung beendet, gesendet bisher:', *s.fertig)
        if a.port: return 0
        if not s.fertig: s.erste = None
    log('Zeit um'); return 2

if __name__ == '__main__':
    sys.exit(main())
