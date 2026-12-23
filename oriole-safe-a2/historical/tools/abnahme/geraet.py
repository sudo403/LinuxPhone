#!/usr/bin/env python3
"""Geräteprüfung eines Kernels oder des laufenden Systems nach einem Update, läuft als root auf dem Handy (gestartet von abnahme.sh, geht auch einzeln).

  geraet.py [--nur start,netz,…] [--ohne deep] [--ziel /var/tmp/abnahme]

Jede Prüfung hat eine Zeitgrenze. Der Bericht (ZIEL.md, ZIEL.json) wird vor und nach jeder Prüfung geschrieben: Hängt sich
das Handy auf, steht darin, wobei. Schreibt nichts Dauerhaftes außer dem Bericht. Kein Ton, kein Licht, keine Vibration."""
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import time

HIER = os.path.dirname(os.path.abspath(__file__))
NUTZER, UID = "user", 10000
UMGEBUNG = ("XDG_RUNTIME_DIR=/run/user/%d WAYLAND_DISPLAY=wayland-1 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/%d/bus "
            "QT_QPA_PLATFORM=wayland" % (UID, UID))
MODULE = ["gs101_drm", "bcmdhd4389", "gs101_mfc", "hci_uart", "panfrost", "cpif"]
DIENSTE = ["bluetooth", "NetworkManager", "oriole-modem", "oriole-sensors", "oriole-speaker-tuning", "oriole-suspend",
           "oriole-fingerprint-trusty", "greetd|plasma-mobile"]
# systemd-suspend bleibt nach einem abgebrochenen Schlafversuch „failed“, bis der nächste gelingt; ob der Schlaf geht, prüft „deep“
BEKANNT_FEHLER = {"plymouth-start.service", "systemd-firstboot.service", "systemd-suspend.service"}
# doppelter Autostart: beide laufen schon als mmsd-tng.service und vvmd.service, der zweite Start endet mit „Lost Dbus Connection“
BEKANNT_FEHLER_NUTZER = {"app-mmsd@autostart.service", "app-vvmd@autostart.service"}
# Kernelmeldungen, die nie vorkommen dürfen
SCHLIMM = re.compile(r"WARNING:|BUG:|Oops|Internal error|external abort|Power domain .* failed|kein Link|TRAP type|"
                     r"rcu.*stall|no answer to request|sequence number pool|can not keep up|TX queue is full|Timeout! ch:")
# bcmdhd schreibt jeden Verbindungsschritt als Warnung: im Vergleich zählen davon nur Zeilen, die nach einem Fehler klingen;
# „Modules linked in“ folgt immer auf eine WARNING-Zeile, und die prüft schon schlimm()
GESPRAECHIG = re.compile(r"^Modules linked in:|\[(?:dhd|cfg80211)\]\[wlan\](?!.*(?i:error|fail|warn|time.?out|trap|hang|invalid|mismatch))")
HARMLOS = re.compile(r"State of device not saved by dhdpcie_\w+")
# Kopfzeile derselben Warnung (Googles bcmdhd, einmal je Start); harmlos nur, wenn auch die Zeile von bcmdhd dasteht
HARMLOS_KOPF = re.compile(r"WARNING: drivers/pci/pci-driver\.c:\d+ at pci_pm_suspend\+")
# cam -l nennt keine Sensornamen, nur den Pfad im Gerätebaum (wie scripts/kamera-sensor.sh)
SENSOREN = {"s5kgn1": "i2c@10900000/sensor@3d", "imx386": "i2c@10920000/sensor@1a", "imx355": "i2c@10910000/sensor@1a"}

RAM = "--ram" in sys.argv


class Fehler(Exception):
    pass


def sh(befehl, frist=30, als=None):
    """Shell-Befehl, liefert (Rückgabewert, Ausgabe); Zeitgrenze überschritten = Rückgabewert 124"""
    if als:
        befehl = ["su", als, "-c", "env %s sh -c '%s'" % (UMGEBUNG, befehl.replace("'", "'\\''"))]
    else:
        befehl = ["sh", "-c", befehl]
    p = subprocess.Popen(befehl, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True,
                         errors="replace", start_new_session=True)
    try:
        aus = p.communicate(timeout=frist)[0]
        return p.returncode, aus
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, 9)
        return 124, p.communicate()[0]


def lies(pfad):
    try:
        with open(pfad) as f:
            return f.read().strip()
    except OSError:
        return ""


def warte(bedingung, sekunden, schritt=0.5):
    """wartet, bis bedingung() wahr ist; liefert die Dauer oder None"""
    t = time.monotonic()
    while time.monotonic() - t < sekunden:
        if bedingung():
            return time.monotonic() - t
        time.sleep(schritt)
    return None


def verlange(ok, text):
    if not ok:
        raise Fehler(text)


def form(zeile):
    """Meldung ohne Uhrzeit, Zahlen und Adressen (bcmdhd: Zufalls-MACs mit xx, Thread-Nummern hexadezimal), zum Vergleichen zwischen Starts"""
    zeile = re.sub(r"\b(?:[0-9a-fx]{2}:){5}[0-9a-fx]{2}\b", "MAC", zeile.strip())
    return re.sub(r"0x[0-9a-f]+|\b[0-9a-f]{8,}\b|\b(?=[a-f]*\d)[0-9a-f]+\b|\d+", "#", zeile)


def meldungen(start="0", stufe="warning"):
    return [z for z in sh("journalctl -k -b %s -p %s -o cat --no-pager" % (start, stufe), 60)[1].splitlines() if z.strip()]


def alte_meldungen(anzahl=8):
    """Meldungen früherer Starts mit einem anderen Kernel (dem geflashten): was es schon gab, ist nicht neu"""
    alt, kerne = set(), {}
    for b in range(-1, -40, -1):
        rc, aus = sh("journalctl -k -b %d -o cat --no-pager | grep -m1 -oE 'Linux version [^ ]+'" % b, 20)
        if not aus.strip():
            break
        kern = aus.split()[-1]
        if kern == os.uname().release:
            continue
        alt |= {form(z) for z in meldungen(str(b))}
        kerne[kern] = kerne.get(kern, 0) + 1
        if sum(kerne.values()) >= anzahl:
            break
    return alt, kerne


def schlimm():
    alle = meldungen(stufe="debug")
    bcmdhd = any(HARMLOS.search(z) for z in alle)
    return [z for z in alle if SCHLIMM.search(z) and not HARMLOS.search(z) and not (bcmdhd and HARMLOS_KOPF.search(z))]


# --- die Prüfungen: Rückgabe = Text für den Bericht, Fehler = nicht bestanden ---

def start():
    rel = os.uname().release
    pak = sh("apk list -I 2>/dev/null | grep -o '^linux-postmarketos-gs101-[0-9.]*-r[0-9]*'")[1].strip()
    verlange(rel.split("-")[-1] == pak.split("-")[-1], "Kernel %s, aber Paket %s" % (rel, pak))
    fehlt = [m for m in MODULE if not os.path.isdir("/sys/module/" + m)]
    verlange(not fehlt, "Module fehlen: " + ", ".join(fehlt))
    schlecht = {z.split()[0] for z in sh("systemctl --failed --no-legend --plain")[1].splitlines() if z.split()} - BEKANNT_FEHLER
    verlange(not schlecht, "Dienste gescheitert: " + ", ".join(sorted(schlecht)))
    verlange("c" == sh("stat -c %F /dev/null")[1][:1], "/dev/null ist kein Gerät mehr")
    return "%s, alle Module da, kein Dienst gescheitert" % rel


def dienste():
    aus = [d for d in DIENSTE if not any(sh("systemctl is-active " + x)[1].strip() == "active" for x in d.split("|"))]
    verlange(not aus, "nicht aktiv: " + ", ".join(aus))
    return "%d Dienste aktiv" % len(DIENSTE)


def kalibrierung():
    """Werkskalibrierungen aus persist: fehlt eine, meldet das nur eine Zeile im Journal (Lautsprecher 2026-12-19 bis -22 zu leise)"""
    fehlt = []
    for dienst, gut in (("oriole-audio", "factory calibration applied, gain 17"), ("oriole-haptics-calibration", "factory calibration applied")):
        if gut not in sh("journalctl -b -o cat --no-pager -u %s" % dienst)[1]:
            fehlt.append(dienst)
    n = len(glob.glob("/var/lib/oriole-sensors/*_fac_cal.reg"))
    if n < 6:
        fehlt.append("oriole-sensors (%d von 6 Dateien)" % n)
    verlange(not fehlt, "ohne Werkskalibrierung: " + ", ".join(fehlt))
    return "Lautsprecher, Vibration und %d Sensoren mit Werkskalibrierung" % n


def pakete():
    r, aus = sh("apk fix --simulate 2>&1", 60)
    verlange(r == 0 and "ERROR" not in aus, "apk fix: " + aus.strip()[-300:])
    welt = lies("/etc/apk/world").split()
    # beim RAM-Test kommt der Kernel aus einer Datei und ist deshalb festgenagelt
    fest = [n for n in (w.split(">")[0] for w in welt if "><" in w) if not (RAM and n == "linux-postmarketos-gs101")]
    verlange(not fest, "in world festgenagelt: " + ", ".join(fest))
    # alles, was in world aus unserer Quelle kommen soll, muss installiert sein und dort in dieser Fassung liegen
    unsere = [w[:-7] for w in welt if w.endswith("@oriole")]
    fremd, block = [], ""
    for z in sh("apk policy " + " ".join(unsere), 60)[1].splitlines() + ["ENDE policy:"]:
        if z.endswith("policy:"):
            if block and not re.search(r"^  \S+:\n    lib/apk/db/installed\n    @oriole ", block, re.M):
                fremd.append(block.split()[0])
            block = ""
        block += z + "\n"
    verlange(not fremd, "nicht aus unserer Quelle installiert: " + ", ".join(fremd))
    neu = [z for z in sh("find /etc -name '*.apk-new'")[1].splitlines() if z]
    return "Datenbank heil, %d unserer Pakete aus @oriole%s" % (len(unsere), ", offene .apk-new: " + " ".join(neu) if neu else "")


def sitzung():
    fehlt = [p for p in ("kwin_wayland", "plasmashell") if sh("pgrep -u %s -x %s" % (NUTZER, p))[0]]
    verlange(not fehlt, "läuft nicht: " + ", ".join(fehlt))
    schlecht = {z.split()[0] for z in sh("systemctl --user --failed --no-legend --plain", als=NUTZER)[1].splitlines() if z.split()} - BEKANNT_FEHLER_NUTZER
    verlange(not schlecht, "Nutzerdienste gescheitert: " + ", ".join(sorted(schlecht)))
    # gleich nach dem Start ist die Sitzung noch nicht fertig (r335 im RAM: 27 s nach dem Kernelstart)
    ruht = lambda: [d for d in ("oriole-ear", "plasma-mobile-back-gesture") if sh("systemctl --user is-active " + d, als=NUTZER)[1].strip() != "active"]
    warte(lambda: not ruht(), 30, 1)
    aus = ruht()
    verlange(not aus, "Nutzerdienste nicht aktiv: " + ", ".join(aus))
    verlange("platform-sound-aoc.speaker" in sh("pactl list short sinks", als=NUTZER)[1], "PulseAudio kennt den Lautsprecher nicht")
    kameras = [k for k in SENSOREN if k in sh("wpctl status", als=NUTZER)[1]]
    verlange(len(kameras) == len(SENSOREN), "PipeWire kennt nur diese Kameras: " + (", ".join(kameras) or "keine"))
    return "Plasma, Nutzerdienste, Lautsprecher und %d Kameras in der Sitzung" % len(kameras)


def fremdes_wlan():
    """Zahl der sichtbaren Netze, wenn keines davon eingerichtet ist (anderer Standort), sonst 0"""
    nm = lambda b: [z for z in sh("nmcli " + b, 30)[1].splitlines() if z.strip()]
    profile = [z.rsplit(":", 1)[0] for z in nm("-t -f UUID,TYPE connection") if z.endswith("wireless")]
    eigene = {z for u in profile for z in nm("-g 802-11-wireless.ssid connection show " + u)}
    sichtbar = nm("-g SSID device wifi list --rescan yes")
    return 0 if eigene & set(sichtbar) else len(sichtbar)


def funk(frist=40):
    """WLAN und Mobilfunk verbunden, Bluetooth an; liefert den Text"""
    stand = lambda: dict(z.split(":")[:2] for z in sh("nmcli -t -f DEVICE,STATE device")[1].splitlines() if ":" in z)
    gut = lambda d: stand().get(d, "").startswith("connected")
    text = []
    for d, name in (("wlan0", "WLAN"), ("umts_ipc0", "Mobilfunk")):
        fremd = 0 if d != "wlan0" or gut(d) else fremdes_wlan()
        if fremd:
            text.append("WLAN NICHT GEPRÜFT (kein eingerichtetes Netz hier, der Chip sieht %d)" % fremd)
            continue
        t = warte(lambda: gut(d), frist, 1)
        verlange(t is not None, "%s nicht verbunden (%s)" % (name, stand().get(d, "fehlt")))
        netz_if = sh("nmcli -g GENERAL.IP-IFACE device show " + d)[1].strip() or d      # Modem: umts_ipc0 -> rmnet0
        verlange(warte(lambda: sh("ping -c1 -W3 -q -I %s 1.1.1.1" % netz_if)[0] == 0, 15, 1) is not None, "%s: kein Ping über %s" % (name, netz_if))
        text.append("%s nach %.0f s" % (name, t))
    verlange("Powered: yes" in sh("bluetoothctl show")[1], "Bluetooth aus")
    return ", ".join(text) + ", Bluetooth an"


def netz():
    return funk()


def usb(runden=3):
    gadget, rolle = "/sys/kernel/config/usb_gadget/g1/UDC", glob.glob("/sys/class/usb_role/*/role")
    name = lies(gadget)
    verlange(name and rolle, "kein USB-Gadget gebunden")
    zustand = lambda: lies(glob.glob("/sys/class/udc/*/state")[0])
    if zustand() != "configured":
        return "übersprungen, kein Kabel"
    zeiten, hsi0 = [], []
    for _ in range(runden):
        open(gadget, "w").write("\n")
        open(rolle[0], "w").write("none")
        time.sleep(6)
        hsi0.append(re.search(r"^hsi0\s+(\S+)", lies("/sys/kernel/debug/pm_genpd/pm_genpd_summary"), re.M).group(1))
        open(rolle[0], "w").write("device")
        time.sleep(1)
        open(gadget, "w").write(name)
        t = warte(lambda: zustand() == "configured", 30)
        if t is None:                               # Notschalter wie scripts/kabel-sim.sh
            for p in ("11110000.usb", "soc@0:usb@11110000"):
                open("/sys/bus/platform/devices/%s/power/control" % p, "w").write("on")
            raise Fehler("USB kommt nach dem Trennen nicht zurück")
        zeiten.append("%.0f" % (t + 1))
    return "%d× getrennt, zurück nach %s s, HSI0 dabei %s" % (runden, "/".join(zeiten), "/".join(hsi0))


def bluetooth():
    zeiten = []
    for _ in range(2):
        sh("bluetoothctl power off")
        time.sleep(3)
        verlange("Powered: no" in sh("bluetoothctl show")[1], "geht nicht aus")
        t = time.monotonic()
        sh("bluetoothctl power on", 20)
        verlange(warte(lambda: "Powered: yes" in sh("bluetoothctl show")[1], 15) is not None, "geht nicht an")
        zeiten.append("%.1f" % (time.monotonic() - t))
    return "2× aus und an, an nach %s s" % "/".join(zeiten)


def anzeige(runden=5):
    if sh("pidof kwin_wayland")[0]:
        return "übersprungen, KWin läuft nicht"
    dpms = lambda: lies(glob.glob("/sys/class/drm/card*-DSI-1/dpms")[0])
    schalte = lambda w: sh("kscreen-doctor --dpms " + w, 15, NUTZER)
    try:
        for i in range(runden):
            for w, soll in (("off", "Off"), ("on", "On")):
                schalte(w)
                verlange(warte(lambda: dpms() == soll, 5, 0.1) is not None, "Runde %d: Display %s klappt nicht" % (i + 1, w))
                time.sleep(0.8)
    finally:
        schalte("on")
    d = lies("/sys/kernel/debug/gs101-drm/dsim")
    verlange("fehler" not in d.lower().split("\n")[0], "DSIM: " + d.split("\n")[0])
    return "%d× aus und an" % runden


def kamera():
    liste = sh("cam -l", 30, NUTZER)[1]
    text = []
    for s, pfad in SENSOREN.items():
        m = re.search(r"^(\d+):.*%s" % re.escape(pfad), liste, re.M)      # die Nummern wechseln von Start zu Start
        nr = m and m.group(1)
        verlange(nr, "%s nicht gefunden" % s)
        rc, aus = sh("cam -c %s --capture=12" % nr, 30, NUTZER)
        bilder = len(re.findall(r"seq: ?\d+", aus))
        verlange(rc == 0 and bilder >= 10, "%s: %d Bilder, Rückgabewert %d" % (s, bilder, rc))
        fps = re.findall(r"\(([\d.]+) fps\)", aus)
        text.append("%s %s Bilder/s" % (s, fps[-1] if fps else "?"))
    return ", ".join(text)


def ton():
    """zwei Sekunden Stille abspielen (läuft der Kanal in Echtzeit?) und zwei Sekunden aufnehmen (kommt etwas an?)"""
    t = time.monotonic()
    rc, aus = sh("head -c 384000 /dev/zero | pacat --playback --raw --format=s16le --rate=48000 --channels=2", 15, NUTZER)
    dauer = time.monotonic() - t
    verlange(rc == 0 and 1.5 < dauer < 6, "Wiedergabe: %.1f s statt 2, %s" % (dauer, aus.strip()[-100:]))
    rc, aus = sh("timeout 3 parec --raw --format=s16le --rate=48000 --channels=2 | od -An -v -td2 | tr -s ' ' '\\n' | "
                 "awk '$1!=\"\" { n++; if ($1 != 0) z++ } END { print n+0, z+0 }'", 20, NUTZER)
    werte = [int(x) for x in re.findall(r"\d+", aus)[-2:]]
    verlange(len(werte) == 2 and werte[0] > 48000 and werte[1] > werte[0] // 10, "Aufnahme leer (%s)" % aus.strip()[-60:])
    return "Wiedergabe %.1f s für 2 s Stille, Aufnahme %d Werte" % (dauer, werte[0])


def video():
    """in Hardware kodieren, in Hardware und Software dekodieren, Bilder vergleichen"""
    text = []
    with tempfile.TemporaryDirectory(dir="/tmp") as d:
        for codec, soft in (("h264", "h264"), ("hevc", "hevc")):
            datei = "%s/%s.mp4" % (d, codec)
            rc, aus = sh("ffmpeg -v error -y -f lavfi -i testsrc2=s=1280x720:r=30:d=2 -pix_fmt nv12 -c:v %s_v4l2m2m "
                         "-b:v 6M %s" % (codec, datei), 40)
            verlange(rc == 0 and os.path.exists(datei), "%s kodieren: %s" % (codec, aus.strip()[-120:]))
            summe = lambda c: [z.split(",")[-1].strip() for z in sh(
                "ffmpeg -v error -c:v %s -i %s -pix_fmt yuv420p -f framemd5 -" % (c, datei), 40)[1].splitlines() if z[:1] == "0"]
            hart, weich = summe(codec + "_v4l2m2m"), summe(soft)
            verlange(len(weich) >= 55 and hart == weich, "%s: %d Bilder in Hardware, %d in Software, %d gleich"
                     % (codec, len(hart), len(weich), sum(a == b for a, b in zip(hart, weich))))
            text.append("%s %d Bilder bitgleich" % (codec, len(hart)))
    return ", ".join(text)


def takt():
    skript = os.path.join(HIER, "taktprobe.py")
    if not os.path.exists(skript):
        return "übersprungen, taktprobe.py fehlt"
    rc, aus = sh("python3 %s 200" % skript, 45)
    ende = aus.strip().splitlines()[-1] if aus.strip() else ""
    verlange(rc == 0 and ": 0 falsch, PLL falsch 0" in ende, "Rückgabewert %d: %s" % (rc, aus.strip()[-300:]))
    return ende


def deep(zyklen=3):
    zaehler = lambda n: int(lies("/sys/power/suspend_stats/" + n) or 0)
    s, f, zeiten = zaehler("success"), zaehler("fail"), []
    for i in range(zyklen):
        sh("rtcwake -m no -s 14")
        t = time.time()
        sh("systemctl suspend -i")
        verlange(warte(lambda: zaehler("success") > s + i or zaehler("fail") > f, 60) is not None, "Zyklus %d schläft nicht" % (i + 1))
        zeiten.append("%.0f" % (time.time() - t))
        time.sleep(4)
    verlange(zaehler("fail") == f, "%d von %d gescheitert (%s)" % (zaehler("fail") - f, zyklen, lies("/sys/power/suspend_stats/last_failed_dev").split("\n")[0]))
    verlange("deep" in sh("journalctl -k -b -o cat --no-pager -g 'PM: suspend entry' | tail -1")[1], "das war kein deep")
    return "%d Zyklen (%s s), danach %s" % (zyklen, "/".join(zeiten), funk())


def meldung():
    s = schlimm()
    verlange(not s, "%d schlimme Meldungen, zuerst: %s" % (len(s), " | ".join(s[:4])[:400]))
    alt, kerne = alte_meldungen()
    if not kerne:
        return "keine schlimmen Meldungen; kein älterer Kernel zum Vergleich im Journal"
    neu = {}
    for z in meldungen():
        if form(z) not in alt and not HARMLOS.search(z) and not GESPRAECHIG.search(z):
            neu.setdefault(form(z), z)
    text = "keine schlimmen Meldungen; %d neue Warnungen gegenüber %s" % (len(neu), ", ".join("%s (%d Starts)" % k for k in kerne.items()))
    return text + "".join("\n  - `%s`" % z[:180].replace("`", "'") for z in list(neu.values())[:25])


PRUEFUNGEN = [("start", "Start", start, 60), ("dienste", "Dienste", dienste, 30),
              ("kalibrierung", "Kalibrierung", kalibrierung, 30), ("pakete", "Pakete", pakete, 120), ("sitzung", "Sitzung", sitzung, 60),
              ("netz", "Funk", netz, 150), ("ton", "Ton", ton, 45),
              ("bluetooth", "Bluetooth", bluetooth, 90), ("anzeige", "Anzeige", anzeige, 90), ("kamera", "Kameras", kamera, 150),
              ("video", "Videocodec", video, 200), ("takt", "CPU-Takt", takt, 60), ("usb", "USB trennen", usb, 150),
              ("deep", "Tiefschlaf", deep, 400), ("meldung", "Kernelmeldungen", meldung, 300)]


def schreibe(ziel, kopf, erg):
    with open(ziel + ".json.neu", "w") as f:
        json.dump({"kopf": kopf, "ergebnis": erg}, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(ziel + ".json.neu", ziel + ".json")
    with open(ziel + ".md", "w") as f:
        f.write("# Geräteprüfung %s\n\n%s, Akku %s %%. Bestanden %d, nicht bestanden %d, übersprungen %d.\n\n| Prüfung | Ergebnis | Dauer |\n|---|---|---|\n"
                % (kopf["kernel"], kopf["zeit"], kopf["akku"], sum(e["ok"] is True and not e["text"].startswith("übersprungen") for e in erg),
                   sum(e["ok"] is False for e in erg), sum(e["text"].startswith("übersprungen") for e in erg)))
        for e in erg:
            kurz, _, rest = e["text"].partition("\n")
            f.write("| %s | %s%s | %s |\n" % (e["name"], {True: "", False: "**FEHLER:** ", None: "**läuft oder hier abgebrochen** "}[e["ok"]],
                                              kurz.replace("|", "\\|"), "%.0f s" % e["dauer"] if e["dauer"] else ""))
        for e in erg:
            if "\n" in e["text"]:
                f.write("\n%s:\n\n%s\n" % (e["name"], "\n".join(z.strip() for z in e["text"].split("\n")[1:])))
        f.flush()
        os.fsync(f.fileno())


def main():
    a = sys.argv[1:]
    wert = lambda n, vorgabe: a[a.index(n) + 1] if n in a else vorgabe
    unbekannt = [x for i, x in enumerate(a) if x.startswith("-") and x not in ("--nur", "--ohne", "--ziel", "--ram")]
    namen = [p[0] for p in PRUEFUNGEN]
    nur, ohne = wert("--nur", ",".join(namen)).split(","), [x for x in wert("--ohne", "").split(",") if x]
    if unbekannt or set(nur + ohne) - set(namen):
        sys.exit(__doc__ + "\nPrüfungen: " + ", ".join(namen))
    if os.geteuid():
        sys.exit("als root starten")
    ziel = wert("--ziel", "/var/tmp/abnahme")
    kopf = {"kernel": os.uname().release, "zeit": time.strftime("%Y-%m-%d %H:%M"), "akku": lies("/sys/class/power_supply/max170xx_battery/capacity")}
    erg = []
    for kurz, name, pruefe, frist in PRUEFUNGEN:
        if kurz not in nur or kurz in ohne:
            continue
        e = {"name": name, "ok": None, "text": "", "dauer": 0}
        erg.append(e)
        schreibe(ziel, kopf, erg)
        t = time.monotonic()
        try:
            e["text"], e["ok"] = pruefe(), True
        except Fehler as x:
            e["text"], e["ok"] = str(x), False
        except Exception as x:                      # Fehler im Skript selbst: melden, weitermachen
            e["text"], e["ok"] = "Prüfung selbst gescheitert: %r" % x, False
        e["dauer"] = round(time.monotonic() - t, 1)
        if e["dauer"] > frist and e["ok"]:
            e["ok"], e["text"] = False, "dauerte %.0f s, erlaubt sind %d; %s" % (e["dauer"], frist, e["text"])
        schreibe(ziel, kopf, erg)
        print("%-16s %s %s" % (name, "ok    " if e["ok"] else "FEHLER", e["text"].split("\n")[0]), flush=True)
    schlecht = sum(not e["ok"] for e in erg)
    print("ENDE %s" % ("bestanden" if not schlecht else "%d Prüfungen nicht bestanden" % schlecht), flush=True)
    sys.exit(1 if schlecht else 0)


if __name__ == "__main__":
    main()
