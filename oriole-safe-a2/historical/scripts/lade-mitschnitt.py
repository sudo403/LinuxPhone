#!/usr/bin/env python3
"""Mitschnitt für Ladetests am Handy (als root): schreibt jede Änderung an Netzteil, BC1.2, USB-PD und Lader.

Start:    systemd-run --unit=laden -p StandardOutput=append:/var/tmp/laden.log python3 lade-mitschnitt.py [Sekunden]
Auswerten: je Anstecken ein Abschnitt; die Zeile „Strom“ kommt alle 10 s (Mittel seit der letzten).
Nur lesend. Braucht Kernel ab r304 für „BC1.2“ und „Regler“, läuft aber auch auf älteren.
"""
import glob
import sys
import time

P = "/sys/class/power_supply/"
ENDE = time.time() + (float(sys.argv[1]) if len(sys.argv) > 1 else 14400)


def lies(pfad, vorgabe="-"):
    try:
        with open(pfad) as f:
            return f.read().strip()
    except OSError:
        return vorgabe


def gewaehlt(t):
    return t[t.index("[") + 1:t.index("]")] if "[" in t else t


def zahl(pfad):
    try:
        return int(lies(pfad))
    except ValueError:
        return 0


def stand():
    t = (glob.glob(P + "tcpm-source-psy-*") or [P + "keins"])[0] + "/"
    an = lies(t + "online")
    s = "Netzteil an" if an not in ("0", "-") else "kein Netzteil"
    if an not in ("0", "-"):
        s += ", Typ-C %s %d mV %d mA (%s)" % (gewaehlt(lies(t + "usb_type")), zahl(t + "voltage_now") // 1000,
                                              zahl(t + "current_max") // 1000,
                                              lies("/sys/class/typec/port0/power_operation_mode"))
    b = P + "usb/"
    bc = "BC1.2 %s %d mA, Rechner gibt %d mA" % (gewaehlt(lies(b + "usb_type")), zahl(b + "current_max") // 1000,
                                                zahl(b + "input_current_limit") // 1000)
    c = P + "max77759-charger/"
    lader = "Lader %s, Eingang %d mA, %s mV, %d mA" % (lies(c + "status"), zahl(c + "input_current_limit") // 1000,
                                                      lies(c + "constant_charge_voltage_max"),
                                                      zahl(c + "constant_charge_current_max") // 1000)
    regler = [z for z in lies("/sys/kernel/debug/max77759-lader/stand", "").split("\n") if z.startswith(("Regler", "Gesetzt"))]
    return [s, bc, lader, " | ".join(regler), "USB " + (lies((glob.glob("/sys/class/udc/*/state") or ["-"])[0]))]


def main():
    f = P + "max170xx_battery/"
    alt, summe, n, zuletzt = None, 0, 0, time.time()
    while time.time() < ENDE:
        s = stand()
        if s != alt:
            neu = [z for i, z in enumerate(s) if z and (alt is None or z != alt[i])]
            print(time.strftime("%H:%M:%S"), "\n         ".join(neu), flush=True)
            alt = s
        summe += zahl(f + "current_now") / 1000
        n += 1
        if time.time() - zuletzt >= 10:
            print(time.strftime("%H:%M:%S"), "Strom %+d mA, Akku %s %% %s, %d mV, %.1f Grad" % (
                summe / n, lies(f + "capacity"), lies(f + "status"), zahl(f + "voltage_now") // 1000, zahl(f + "temp") / 10),
                flush=True)
            summe, n, zuletzt = 0, 0, time.time()
        time.sleep(0.5)


main()
