#!/usr/bin/env python3
"""AT-Kanal des Modems dauerhaft bedienen: Befehle annehmen, Meldungen protokollieren (Telefonie M.3, als root)

  at-dienst.py                 Dienst starten (einziger Leser von /dev/umts_router)
  at-dienst.py frage BEFEHL…   Befehle über den laufenden Dienst schicken, Nummern unkenntlich

SMS übernimmt sit.py (SIT-Kanal, wie Android). Dieser Dienst stellt deshalb nichts um (kein AT+CNMI, kein
AT+CSMS). Kommt trotzdem eine SMS hier an (+CMT), wird sie nach /var/lib/modem/sms/ gesichert und bestätigt.
Im Protokoll stehen weder Inhalte noch Nummern.
"""
import os
import re
import select
import socket
import sys
import time

SOCKEL = "/run/modem-at.sock"
ORDNER = "/var/lib/modem/sms"
VERBOTEN = re.compile(r"^ATD|EGMR|SETNV|NVRESET|FACTORY|WIPE|ERASE|IMEI\s*=|CGSN\s*=|\+CLCK=.*,[01]|\+CPWD|\+CPIN\s*=|\+CPUK", re.I)
ENDE = re.compile(rb"^(OK|ERROR|NO CARRIER|\+CM[ES] ERROR:.*)$")


def maske(t):
    return re.sub(r"\+?\d{7,}", "<Nr>", t)


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def frage(befehle):
    for b in befehle:
        s = socket.socket(socket.AF_UNIX)
        s.connect(SOCKEL)
        s.sendall(b.encode() + b"\n")
        t = b""
        while True:
            d = s.recv(65536)
            if not d:
                break
            t += d
        print("> %s" % b)
        for z in t.decode("utf-8", "replace").splitlines():
            if z.strip() and z.strip() != b:
                print("   ", maske(z))


class Kanal:
    def __init__(self):
        self.fd = os.open("/dev/umts_router", os.O_RDWR | os.O_NONBLOCK)
        self.rest = b""
        self.pdu_folgt = None
        self.bestaetigen = False

    def zeilen(self, sek):
        """fertige Zeilen; Unaufgefordertes wird gleich behandelt"""
        if select.select([self.fd], [], [], sek)[0]:
            self.rest += os.read(self.fd, 8192)
        while b"\n" in self.rest:
            z, self.rest = self.rest.split(b"\n", 1)
            z = z.strip()
            if not z:
                continue
            if self.pdu_folgt:
                self.sichern(self.pdu_folgt, z)
                self.pdu_folgt = None
                continue
            if re.match(rb"\+(CMT|CDS):", z):
                self.pdu_folgt = z
                continue
            yield z

    def sichern(self, kopf, pdu):
        art = "sms" if kopf.startswith(b"+CMT") else "bericht"
        pfad = "%s/%s-%d.pdu" % (ORDNER, art, time.time_ns())
        with open(pfad + ".neu", "wb") as f:
            f.write(pdu + b"\n")
            f.flush()
            os.fsync(f.fileno())
        os.rename(pfad + ".neu", pfad)
        d = os.open(ORDNER, os.O_RDONLY)
        os.fsync(d)
        os.close(d)
        log("gesichert:", os.path.basename(pfad), "%d Byte" % (len(pdu) // 2))
        self.bestaetigen = True

    def befehl(self, b, sek=60):
        os.write(self.fd, b.encode() + b"\r")
        aus, ende = [], time.monotonic() + sek
        while time.monotonic() < ende:
            for z in self.zeilen(0.5):
                aus.append(z)
                if ENDE.match(z):
                    return aus
        return aus + [b"(keine Antwort)"]

    def quittung(self):
        while self.bestaetigen:
            self.bestaetigen = False
            log("bestätigt:", self.befehl("AT+CNMA", 10)[-1].decode())


def dienst():
    os.umask(0o077)
    os.makedirs(ORDNER, exist_ok=True)
    k = Kanal()
    for b in ("AT", "AT+CMGF=0", "AT+CNMI?", "AT+CEREG=2", "AT+CREG=2"):
        log(b, "→", maske(" ".join(z.decode("latin1") for z in k.befehl(b, 10)[1:])))
    if os.path.exists(SOCKEL):
        os.unlink(SOCKEL)
    s = socket.socket(socket.AF_UNIX)
    s.bind(SOCKEL)
    s.listen(4)
    log("bereit")
    while True:
        if k.bestaetigen:
            k.quittung()
        r = select.select([k.fd, s], [], [])[0]
        if k.fd in r:
            for z in k.zeilen(0):
                log("Meldung:", maske(z.decode("latin1")))
        if s in r:
            c, _ = s.accept()
            c.settimeout(5)
            try:
                b = c.makefile("r").readline().strip()
                if not b or VERBOTEN.search(b):
                    c.sendall(b"abgelehnt\n")
                else:
                    c.sendall(b"\n".join(k.befehl(b, 180 if "COPS=" in b else 60)) + b"\n")
            except OSError as e:
                log("Anfrage:", e)
            c.close()


if sys.argv[1:2] == ["frage"]:
    frage(sys.argv[2:])
else:
    dienst()
