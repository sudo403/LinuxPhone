#!/usr/bin/env python3
"""Probe von wlc-waechter.py ohne Handy: nachgebildetes /sys, ein einfacher „Treiber“ und Störungen."""
import os, subprocess, sys, tempfile, threading, time
S = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wlc-waechter.py")
RAFFER = 20

class Handy:
	def __init__(self, treiber_tot=False):
		self.w = tempfile.mkdtemp(prefix="wlc-", dir=os.path.dirname(S))
		self.akku = dict(temp=250, voltage_now=3900000, current_now=-150000, capacity=50, status="Discharging")
		self.chip, self.vout, self.soll, self.iout, self.usb = 35, 5000, 5000, 0, 0
		self.pad, self.tot, self.ende, self.plus, self.stoer = True, treiber_tot, False, 0, None
		p = self.w + "/sys/module/p9412_charger/parameters"
		os.makedirs(p); open(p + "/monitor", "w").write("Y"); open(p + "/min_level", "w").write("1")
		os.makedirs(self.w + "/dev"); open(self.w + "/dev/kmsg", "w").write("6,1,1,-;alt: transfer ended\n")
		os.makedirs(self.w + "/var/log")
		self.schritt()
		self.t = threading.Thread(target=self.lauf); self.t.start()
	def set(self, pfad, wert):
		pfad = self.w + pfad
		os.makedirs(os.path.dirname(pfad), exist_ok=True)
		open(pfad + ".neu", "w").write("%s\n" % wert); os.replace(pfad + ".neu", pfad)
	def par(self, n):
		return open(self.w + "/sys/module/p9412_charger/parameters/" + n).read().strip()
	def schritt(self):
		mon, lvl = self.par("monitor"), int(self.par("min_level") or 0)
		self.aus = lvl >= 4 and not self.tot
		an = self.pad and not self.aus
		laden = an and (mon == "N" or self.tot) and not self.usb
		grenze = {0: 700, 1: 500, 2: 250, 3: 100}.get(min(lvl, 3)) if laden else 0
		if self.tot: grenze = 500 if laden else 0
		self.iout = max(grenze * 9 // 10, 0) + (self.plus if laden else 0)
		if self.stoer: self.stoer(self, laden)
		A, L, F = ("/sys/class/power_supply/" + x + "/" for x in ("max170xx_battery", "max77759-charger", "wireless"))
		for k, v in self.akku.items():
			if v is None:
				try: os.unlink(self.w + A + k)
				except OSError: pass
			else: self.set(A + k, v)
		self.set(L + "online", int(laden)); self.set(L + "input_current_limit", max(grenze, 125) * 1000 if laden else 500000)
		self.set(L + "health", "Good"); self.set(F + "online", int(laden)); self.set(F + "present", int(an))
		self.set(F + "current_max", grenze * 1000); self.set(F + "current_now", self.iout * 1000)
		self.set(F + "voltage_now", self.vout * 1000 if an else 0); self.set(F + "voltage_max", self.soll * 1000 if an else 0)
		if an: self.set(F + "temp", self.chip * 10)
		self.set("/sys/class/power_supply/tcpm-source-psy-5-0025/online", self.usb)
		self.set("/sys/kernel/debug/max77759-lader/stand", "Eingang: %d mA%s\nChip: Modus 0x%x, Zustand 1" % (grenze, " kabellos" if laden else "", 5 if laden else 0))
		self.set("/sys/kernel/debug/p9412/state", "output: 1 mV (set 2 mV), rectifier 5200 mV, 0 mA\nsessions: 1, transfers ended by us: 0")
	def lauf(self):
		while not self.ende:
			self.schritt(); time.sleep(0.02)

def fall(name, stufe, tu, erwartet_rc, text, minuten=1, **kw):
	h = Handy(**kw); aus = None
	try:
		vor = kw and None
		u = dict(os.environ, WLC_WURZEL=h.w, WLC_ZEITRAFFER=str(RAFFER), PATH=os.path.dirname(S) + "/leer:" + os.environ["PATH"])
		p = subprocess.Popen([sys.executable, S, "lauf", stufe, str(minuten)], env=u, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
		time.sleep(0.8)
		if tu: tu(h, p)
		aus = p.communicate(timeout=60)[0]
		ok = p.returncode == erwartet_rc and text in aus and (h.tot or h.par("min_level") in ("4",) and h.par("monitor") == "Y" or "Start nur" in aus)
		print("%-42s %s" % (name, "ok" if ok else "FALSCH (rc %s, min_level %s)\n%s" % (p.returncode, h.par("min_level"), aus)), flush=True)
		return ok
	finally:
		h.ende = True; h.t.join(); subprocess.run(["rm", "-r", "--", h.w])

def akku(**k): return lambda h, p: h.akku.update(k)
def attr(**k): return lambda h, p: [setattr(h, a, v) for a, v in k.items()]
def kmsg(z): return lambda h, p: open(h.w + "/dev/kmsg", "a").write("4,2,2,-;" + z + "\n")
def flattern(h, p):
	def s(h, laden, n=[0]):
		n[0] += 1; h.pad = n[0] // 12 % 2 == 0
	h.stoer = s
R = [
	fall("sauberer Lauf 500 mA", "500", None, 0, "Ende ohne Beanstandung"),
	fall("sauberer Lauf nur beobachten", "beobachten", None, 0, "Ende ohne Beanstandung"),
	fall("Akku 38 Grad", "500", akku(temp=380), 1, "Grenze 38"),
	fall("Akku 8 K wärmer", "250", akku(temp=331), 1, "wärmer als beim Start"),
	fall("Empfänger 65 Grad", "100", attr(chip=65), 1, "Empfänger 65 Grad"),
	fall("Akkuspannung", "500", akku(voltage_now=4510000), 1, "Akku 4510 mV"),
	fall("BPP mit 7 V", "500", attr(vout=7000), 1, "statt 5000"),
	fall("EPP mit 15 V", "500", attr(vout=15000, soll=9000), 1, "liefert 15000 mV"),
	fall("Überstrom", "250", attr(plus=300), 1, "Eingangsstrom"),
	fall("Akkuwerte fehlen", "500", akku(temp=None), 1, "nicht lesbar"),
	fall("Kernelmeldung", "500", kmsg("p9412-charger 3-003c: overcurrent, transfer ended"), 1, "Kernelmeldung"),
	fall("fremde Kernelmeldung stört nicht", "500", kmsg("usb 1-1: device descriptor read failed"), 0, "Ende ohne"),
	fall("Laden flattert", "500", flattern, 1, "springt an und aus", 5),
	fall("kill (SIGTERM)", "500", lambda h, p: p.terminate(), 1, "ABSCHALTEN: SystemExit"),
	fall("Treiber reagiert nicht", "500", akku(temp=400), 1, "VOM PAD NEHMEN", treiber_tot=True),
]
print("alle in Ordnung" if all(R) else "FEHLER"); sys.exit(not all(R))
