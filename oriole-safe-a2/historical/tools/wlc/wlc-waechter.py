#!/usr/bin/env python3
"""wlc-waechter.py – kabelloses Laden am Pixel 6 prüfen: mitschreiben, Grenzen überwachen, bei Überschreitung abschalten.

Auf dem Handy, als root (Kernel mit p9412_charger). Vorher dorthin legen, wo nur root schreiben darf, denn systemd startet es beim
Beenden noch einmal: install -m 755 -o root wlc-waechter.py /usr/local/sbin/

  wlc-waechter.py pruefen              einmal alle Werte zeigen, nichts verändern
  wlc-waechter.py start STUFE [MIN]    als Dienst „wlc-waechter“ starten (läuft ohne SSH weiter, hält das Handy wach)
  wlc-waechter.py aus                  Empfänger abschalten und nachprüfen, ob er aus ist
  wlc-waechter.py lauf STUFE [MIN]     dasselbe wie start, aber im Vordergrund

STUFE: beobachten (nichts laden), 100, 250 oder 500 (mA am Eingang). MIN: Dauer in Minuten, Vorgabe 5.
Mitlesen: tail -f /var/log/wlc/letzter.log      Werte: /var/log/wlc/<Zeit>-<Stufe>.csv

Abschalten heißt: min_level=4 (der Treiber beendet die Übertragung in höchstens 5 s und nimmt dem Empfänger den Strom)
und monitor=1. Hilft das in 12 s nicht, wird das Modul entladen; hilft auch das nicht, meldet das Skript „VOM PAD NEHMEN“.
Nach einem Abbruch bleibt der Empfänger aus, bis man ihn selbst wieder freigibt:
  echo 1 > /sys/module/p9412_charger/parameters/min_level
Endet der Dienst aus irgendeinem Grund (Absturz, kill), schaltet systemd über ExecStopPost ebenfalls ab.
"""
import csv
import glob
import os
import re
import signal
import subprocess
import sys
import time

W = os.environ.get("WLC_WURZEL", "")		# nur für die Probe ohne Handy
T = float(os.environ.get("WLC_ZEITRAFFER", "1"))
PSY, PAR = W + "/sys/class/power_supply/", W + "/sys/module/p9412_charger/parameters/"
ABLAGE = W + "/var/log/wlc/"			# nicht /var/tmp: dort könnte jeder vorher Verweise anlegen, und das Skript schreibt als root
AUS = 4						# min_level: Empfänger aus
STUFEN = {"beobachten": (1, 1, 0), "100": (0, 3, 100), "250": (0, 2, 250), "500": (0, 1, 500)}	# monitor, min_level, mA

# Grenzen (eigene Festlegung, strenger als der Treiber)
AKKU_MAX, AKKU_START_MAX, AKKU_ANSTIEG = 38.0, 30.0, 8.0	# Grad C, K
CHIP_MAX = 65							# Empfänger, Grad C
VBAT_MAX = 4500							# mV
VOUT_MAX, VOUT_BPP_MAX = 13500, 6000				# mV
AKKUSTROM_MAX = 1800						# mA
LESEFEHLER_MAX = 5						# Runden hintereinander
WECHSEL_MAX = 14							# Laden an/aus je 5 min
MELDUNG = re.compile(r"transfer ended|overcurrent|too hot|failed|trying again later|WARNING:|BUG:|Oops|i2c.*(timeout|error)", re.I)
VON_INTERESSE = re.compile(r"p9412|max77759|max20339|Laden:|3-003c|10970000", re.I)


def lies(pfad):
	try:
		with open(pfad) as f:
			return f.read().strip()
	except OSError:
		return None


def zahl(pfad, teiler=1):
	try:
		return int(lies(pfad)) / teiler
	except (TypeError, ValueError):
		return None


def schreib(pfad, wert):
	try:
		with open(pfad, "w") as f:
			f.write(str(wert))
		return True
	except OSError as e:
		print("Schreiben von %s nach %s gescheitert: %s" % (wert, pfad, e), flush=True)
		return False


def messen():
	a, c, w = PSY + "max170xx_battery/", PSY + "max77759-charger/", PSY + "wireless/"
	usb = [lies(p) for p in glob.glob(PSY + "tcpm-source-psy-*/online")]
	stand = lies(W + "/sys/kernel/debug/max77759-lader/stand") or ""
	chip = lies(W + "/sys/kernel/debug/p9412/state") or ""

	def feld(muster, text):
		m = re.search(muster, text)
		return int(m[1]) if m else None

	return {
		"akku_grad": zahl(a + "temp", 10), "akku_mv": zahl(a + "voltage_now", 1000),
		"akku_ma": zahl(a + "current_now", 1000), "akku_soc": zahl(a + "capacity"), "akku_status": lies(a + "status"),
		"lader_online": zahl(c + "online"), "lader_grenze_ma": zahl(c + "input_current_limit", 1000),
		"lader_zustand": lies(c + "health"), "lader_funk": int("kabellos" in stand),
		"lader_modus": (re.search(r"Modus (0x[0-9a-f]+)", stand) or [None, None])[1],
		"funk_online": zahl(w + "online"), "funk_da": zahl(w + "present"),
		"funk_mv": zahl(w + "voltage_now", 1000), "funk_soll_mv": zahl(w + "voltage_max", 1000),
		"funk_ma": zahl(w + "current_now", 1000), "funk_grenze_ma": zahl(w + "current_max", 1000),
		"chip_grad": zahl(w + "temp", 10), "gleichrichter_mv": feld(r"rectifier (\d+) mV", chip),
		"sitzungen": feld(r"sessions: (\d+)", chip), "abbrueche": feld(r"ended by us: (\d+)", chip),
		"usb": int("1" in usb),
	}


def laedt(m):
	return bool(m["funk_online"] or m["lader_funk"])


def verstoss(m, start, grenze_ma):
	"""Grund für den Abbruch oder None. Nur aus den Messwerten, damit es sich prüfen lässt."""
	if m["akku_grad"] is not None:
		if m["akku_grad"] >= AKKU_MAX:
			return "Akku %.1f Grad (Grenze %.0f)" % (m["akku_grad"], AKKU_MAX)
		if m["akku_grad"] - start["akku_grad"] >= AKKU_ANSTIEG:
			return "Akku %.1f K wärmer als beim Start" % (m["akku_grad"] - start["akku_grad"])
	if (m["akku_mv"] or 0) > VBAT_MAX:
		return "Akku %d mV" % m["akku_mv"]
	if (m["chip_grad"] or 0) >= CHIP_MAX:
		return "Empfänger %d Grad (Grenze %d)" % (m["chip_grad"], CHIP_MAX)
	if max(m["funk_mv"] or 0, m["funk_soll_mv"] or 0) > VOUT_MAX:
		return "Empfänger liefert %d mV (Soll %d)" % (m["funk_mv"] or 0, m["funk_soll_mv"] or 0)
	if 0 < (m["funk_soll_mv"] or 0) <= 5500 and (m["funk_mv"] or 0) > VOUT_BPP_MAX:
		return "Empfänger liefert %d mV statt %d" % (m["funk_mv"], m["funk_soll_mv"])
	if (m["funk_ma"] or 0) > max(grenze_ma, 125) * 1.3 + 100:
		return "Eingangsstrom %d mA bei Stufe %d mA" % (m["funk_ma"], grenze_ma)
	if (m["funk_grenze_ma"] or 0) > grenze_ma:
		return "Treiber erlaubt %d mA, Stufe ist %d mA" % (m["funk_grenze_ma"], grenze_ma)
	if m["lader_funk"] and (m["lader_grenze_ma"] or 0) > max(grenze_ma, 125):
		return "Lader auf %d mA, Stufe ist %d mA" % (m["lader_grenze_ma"], grenze_ma)
	if laedt(m) and (m["akku_ma"] or 0) > AKKUSTROM_MAX:
		return "Akkustrom %d mA" % m["akku_ma"]
	if grenze_ma == 0 and laedt(m):
		return "lädt, obwohl nur beobachtet werden soll"
	return None


def abschalten(grund):
	"""True, wenn der Empfänger nachweislich aus ist."""
	print("%s ABSCHALTEN: %s" % (time.strftime("%H:%M:%S"), grund), flush=True)
	if not os.path.isdir(PAR):
		print("Modul p9412_charger ist nicht geladen, es gibt nichts abzuschalten", flush=True)
		return True
	schreib(PAR + "min_level", AUS)
	schreib(PAR + "monitor", "Y")
	if warte_bis_aus(12):
		print("Empfänger ist aus", flush=True)
		return True
	print("nach 12 s noch an: Modul entladen", flush=True)
	try:
		subprocess.run(["rmmod", "p9412_charger"], timeout=20)
	except (OSError, subprocess.TimeoutExpired) as e:
		print("rmmod: %s" % e, flush=True)
	if warte_bis_aus(10):
		print("Empfänger ist aus (Modul entladen)", flush=True)
		return True
	return False


def warte_bis_aus(s):
	ende = time.monotonic() + s / T
	while time.monotonic() < ende:
		m = messen()
		# present = 0 heißt: der Empfänger ist stromlos oder das Modul weg
		if not m["funk_da"] and not laedt(m):
			return True
		time.sleep(0.5 / T)
	return False


def alarm(text):
	print("\a!!! %s !!!" % text, flush=True)
	for d in glob.glob("/run/user/[1-9]*/bus") if not W else []:
		uid = d.split("/")[3]
		try:
			if int(uid) >= 1000:
				subprocess.run(["setpriv", "--reuid", uid, "--clear-groups", "env", "XDG_RUNTIME_DIR=/run/user/" + uid,
						"DBUS_SESSION_BUS_ADDRESS=unix:path=" + d, "notify-send", "-u", "critical",
						"Kabelloses Laden", text], check=False, timeout=5)
		except (OSError, subprocess.TimeoutExpired):
			pass	# die Meldung im Protokoll bleibt


class Kernelprotokoll:
	def __init__(self):
		self.fd = None
		try:
			self.fd = os.open(W + "/dev/kmsg", os.O_RDONLY | os.O_NONBLOCK)
			os.lseek(self.fd, 0, os.SEEK_END)
		except OSError:
			print("Kernelprotokoll nicht lesbar", flush=True)

	def neues(self):
		zeilen = []
		while self.fd is not None:
			try:
				roh = os.read(self.fd, 8192)
			except BlockingIOError:
				break
			except OSError:		# überholt: weiterlesen
				continue
			if not roh:
				break
			for z in roh.decode(errors="replace").split("\n"):
				z = z.split(";", 1)[-1]
				if VON_INTERESSE.search(z) or re.search(r"WARNING:|BUG:|Oops", z):
					zeilen.append(z)
		return zeilen


def zeile(m):
	def z(k, f="%d"):
		return "–" if m[k] is None else f % m[k]
	return ("Akku %s Grad %s mV %s mA %s %% %s | Lader %s %s mA%s Modus %s | Empfänger %s mV %s mA (Grenze %s) %s Grad%s%s" % (
		z("akku_grad", "%.1f"), z("akku_mv"), z("akku_ma", "%+d"), z("akku_soc"), m["akku_status"], m["lader_zustand"],
		z("lader_grenze_ma"), " kabellos" if m["lader_funk"] else "", m["lader_modus"], z("funk_mv"), z("funk_ma"),
		z("funk_grenze_ma"), z("chip_grad"), " (Pad da)" if m["funk_da"] else "", " | USB" if m["usb"] else ""))


def lauf(stufe, minuten):
	monitor, level, grenze = STUFEN[stufe]
	if not os.path.isdir(PAR):
		sys.exit("Modul p9412_charger ist nicht geladen")
	start = messen()
	print("%s Stufe %s, %g min\n%s" % (time.strftime("%F %T"), stufe, minuten, zeile(start)), flush=True)
	if start["akku_grad"] is None or start["akku_mv"] is None:
		sys.exit("keine Akkuwerte, kein Test")
	if start["akku_grad"] > AKKU_START_MAX or not 20 <= (start["akku_soc"] or 0) <= 85:
		sys.exit("Start nur unter %.0f Grad und zwischen 20 und 85 %%" % AKKU_START_MAX)
	if start["usb"] and stufe != "beobachten":
		sys.exit("USB-Kabel abziehen (SSH über WLAN)")

	signal.signal(signal.SIGTERM, lambda *_: sys.exit("beendet"))
	protokoll, sauber, fehler, war, wechsel = Kernelprotokoll(), False, 0, None, []
	os.makedirs(ABLAGE, mode=0o755, exist_ok=True)
	with open(ABLAGE + "%s-%s.csv" % (time.strftime("%m%d-%H%M%S"), stufe), "x", newline="") as f:
		tab = csv.writer(f)
		tab.writerow(["zeit"] + list(start))
		try:
			# „monitor“ aus wirkt erst mit der nächsten Sitzung: den Empfänger darum einmal ausschalten.
			# Liegt das Handy schon auf dem Pad, geht es danach nach spätestens 30 s los.
			schreib(PAR + "min_level", AUS)
			if not warte_bis_aus(12):
				raise RuntimeError("Empfänger geht vor dem Test nicht aus")
			# erst die Grenze, dann das Laden freigeben
			if not (schreib(PAR + "monitor", "NY"[monitor]) and schreib(PAR + "min_level", level)):
				raise RuntimeError("Stufe lässt sich nicht einstellen")
			ende, runde, beide = time.monotonic() + minuten * 60 / T, 0, 0
			grund = None
			while time.monotonic() < ende and not grund:
				m = messen()
				tab.writerow([time.strftime("%T")] + list(m.values()))
				f.flush()
				for z in protokoll.neues():
					print("  Kernel: " + z, flush=True)
					if MELDUNG.search(z):
						grund = "Kernelmeldung"
				fehler = fehler + 1 if None in (m["akku_grad"], m["akku_mv"], m["funk_online"]) else 0
				beide = beide + 1 if m["usb"] and laedt(m) else 0
				if fehler >= LESEFEHLER_MAX:
					grund = "Werte nicht lesbar"
				elif beide >= 5:
					grund = "lädt neben USB weiter kabellos"
				if war is not None and laedt(m) != war:
					wechsel = [t for t in wechsel if time.monotonic() - t < 300 / T] + [time.monotonic()]
					if len(wechsel) > WECHSEL_MAX:
						grund = "Laden springt an und aus (%d Wechsel in 5 min)" % len(wechsel)
				war = laedt(m)
				grund = verstoss(m, start, grenze) or grund
				if runde % 10 == 0 or grund:
					print(time.strftime("%H:%M:%S"), zeile(m), flush=True)
				runde += 1
				time.sleep(1 / T)
			sauber = not grund
		except BaseException as e:
			grund = repr(e)
			raise
		finally:
			if not abschalten(grund or "Zeit abgelaufen"):
				alarm("VOM PAD NEHMEN, der Empfänger lässt sich nicht abschalten")
			elif not sauber:
				alarm("Abbruch: %s. Bitte vom Pad nehmen" % grund)
	if sauber:
		print("Ende ohne Beanstandung, letzte Werte: " + zeile(m))
	return 0 if sauber else 1


def dienst(stufe, minuten):
	ich = os.path.abspath(__file__)
	os.makedirs(ABLAGE, mode=0o755, exist_ok=True)
	log = ABLAGE + "letzter.log"
	if os.path.exists(log):
		os.rename(log, log + ".vorher")
	subprocess.run(["systemctl", "reset-failed", "wlc-waechter"], stderr=subprocess.DEVNULL)
	r = subprocess.run(["systemd-run", "--unit=wlc-waechter", "--collect", "-p", "StandardOutput=append:" + log,
			    "-p", "StandardError=append:" + log, "-p", "TimeoutStopSec=60",
			    "-p", "RuntimeMaxSec=%d" % (minuten * 60 + 120), "-p", "ExecStopPost=%s %s aus" % (sys.executable, ich),
			    "systemd-inhibit", "--what=sleep:idle", "--who=wlc-waechter", "--why=Test", "--mode=block",
			    sys.executable, ich, "lauf", stufe, "%g" % minuten])
	print("gestartet, mitlesen: tail -f " + log if r.returncode == 0 else "Start gescheitert")
	return r.returncode


def main():
	befehl = sys.argv[1] if len(sys.argv) > 1 else ""
	if befehl == "pruefen":
		m = messen()
		print("\n".join("%-17s %s" % x for x in m.items()))
		for p in ("monitor", "min_level"):
			print("%-17s %s" % (p, lies(PAR + p)))
		return 0
	if befehl == "aus":
		if abschalten("von Hand oder Ende des Dienstes"):
			return 0
		alarm("VOM PAD NEHMEN, der Empfänger lässt sich nicht abschalten")
		return 1
	if befehl in ("lauf", "start") and len(sys.argv) > 2 and sys.argv[2] in STUFEN:
		minuten = float(sys.argv[3]) if len(sys.argv) > 3 else 5
		return (lauf if befehl == "lauf" else dienst)(sys.argv[2], minuten)
	print(__doc__)
	return 2


if __name__ == "__main__":
	sys.exit(main())
