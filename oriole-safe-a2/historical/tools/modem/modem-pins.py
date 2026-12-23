#!/usr/bin/env python3
"""Steuerleitungen des Modems von Hand schalten (Telefonie M.1, als root).

  modem-pins.py zeigen        Pegel aller Leitungen (belegt nichts um)
  modem-pins.py probe [s]     einschalten wie Androids cpif (power_on_cp mit
                              CP_WRESET_WA), s Sekunden die Antworten
                              mitschreiben, wieder ausschalten

Nur ohne geladenen cpif – der belegt die Leitungen selbst.
"""
import sys
import time

import gpiod
from gpiod.line import Direction, Value

LEITUNG = {  # Name: (Bank, Nummer)
    "AP2CP_WAKEUP": ("gph0", 2), "AP2CP_DUMP_NOTI": ("gph0", 3),
    "CP_PWR_ON": ("gph1", 0), "AP_ACTIVE": ("gph1", 1), "NRESET": ("gph1", 3),
    "CP2AP_WAKEUP": ("gpa8", 4), "PHONE_ACTIVE": ("gpa8", 5), "PS_HOLD": ("gpa9", 5),
}
AUS = [n for n, (b, _) in LEITUNG.items() if b.startswith("gph")]
EIN = [n for n in LEITUNG if n not in AUS]


def chips():
    import glob
    d = {}
    for p in glob.glob("/dev/gpiochip*"):
        with gpiod.Chip(p) as c:
            d[c.get_info().label.split("-")[0]] = p
    return d


def belegen(ausgaenge):
    """je Bank eine Anforderung; Ausgänge starten wie bei cpif mit 0"""
    c, anf = chips(), {}
    for bank in sorted({b for b, _ in LEITUNG.values()}):
        cfg = {}
        for n, (b, nr) in LEITUNG.items():
            if b != bank:
                continue
            if n in AUS and ausgaenge:
                cfg[nr] = gpiod.LineSettings(direction=Direction.OUTPUT, output_value=Value.INACTIVE)
            else:
                cfg[nr] = gpiod.LineSettings(
                    direction=Direction.INPUT if n in EIN else Direction.AS_IS)
        anf[bank] = gpiod.request_lines(c[bank], consumer="modem-pins", config=cfg)
    return anf


def lies(anf, n):
    b, nr = LEITUNG[n]
    return int(anf[b].get_value(nr) == Value.ACTIVE)


def setze(anf, n, v, ms=0.0):
    b, nr = LEITUNG[n]
    anf[b].set_value(nr, Value.ACTIVE if v else Value.INACTIVE)
    time.sleep(ms / 1000)


def stand(anf):
    return " ".join("%s=%d" % (n, lies(anf, n)) for n in LEITUNG)


def main():
    was = sys.argv[1] if len(sys.argv) > 1 else "zeigen"
    anf = belegen(was == "probe")
    print("vorher :", stand(anf), flush=True)
    if was != "probe":
        return
    dauer = float(sys.argv[2]) if len(sys.argv) > 2 else 5
    try:
        # cpif power_on_cp: AP_ACTIVE 1, DUMP_NOTI 0, dann gpio_power_offon_cp
        setze(anf, "AP_ACTIVE", 1)
        setze(anf, "AP2CP_DUMP_NOTI", 0)
        setze(anf, "NRESET", 0, 50)
        setze(anf, "CP_PWR_ON", 0, 0.05)
        t0 = time.monotonic()
        setze(anf, "CP_PWR_ON", 1, 50)
        setze(anf, "NRESET", 1)
        alt = None
        while time.monotonic() - t0 < dauer:
            neu = tuple(lies(anf, n) for n in EIN)
            if neu != alt:
                print("%8.1f ms:" % ((time.monotonic() - t0) * 1000),
                      " ".join("%s=%d" % x for x in zip(EIN, neu)), flush=True)
                alt = neu
            time.sleep(0.001)
        print("an     :", stand(anf), flush=True)
    finally:
        setze(anf, "NRESET", 0, 50)
        setze(anf, "CP_PWR_ON", 0, 50)
        setze(anf, "AP_ACTIVE", 0)
        print("danach :", stand(anf), flush=True)


main()
