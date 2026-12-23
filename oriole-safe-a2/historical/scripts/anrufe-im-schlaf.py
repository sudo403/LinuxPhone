#!/usr/bin/env python3
"""anrufe-im-schlaf.py [seit] [bis]: Weckt ein ankommender Anruf (oder eine SMS über IMS) das schlafende Handy, und wie schnell?

Liest nur das Journal des Handys per SSH (HANDY=… überschreibt das Ziel), wählt nie und zeigt keine Rufnummern. Zeitraum wie bei
journalctl (Vorgabe: letzte 7 Tage). Je Ereignis: Dauer der Schlafphase davor, Kabel, Zeit vom Aufwachen des Kernels bis zur Meldung
des Modems, bei Anrufen dazu Klingeln, Annehmen, Ton und Ende. Gemessen in CLOCK_MONOTONIC, die im Schlaf steht: Die Zeit vom Anwählen
bis zum Wecken sieht man hier nicht. Ein Anruf, der das Handy gar nicht erreicht, fehlt in der Liste."""
import json
import os
import re
import shlex
import subprocess
import sys

NAH = 10            # s wach: so lange nach dem Aufwachen gilt ein Ereignis als Weckgrund
MUSTER = (r"gs101-sleep: aufgewacht|PM: suspend entry|^woke up \(sleep|^Call \d+: |^Call ended|^SMS indication|^Audio o|^Voice tuning"
          r"|Feedback 'phone-incoming-call' triggered|^Audio does not work|^staying awake")


def auswerten(zeilen):
    """zeilen: (Start, Uhrzeit, Monotonic in s, Text) -> Liste von Ereignissen"""
    start = wach = anruf = None
    aus = []
    offen = []      # Ereignisse, deren Schlafdauer oriole-suspend erst noch meldet
    for boot, uhr, t, text in zeilen:
        if boot != start:
            start, wach, anruf, offen = boot, None, None, []
        if "gs101-sleep: aufgewacht" in text:
            wach = t
        elif text.startswith("woke up (sleep"):     # Dauer aus den Rohwerten: der Text nennt lange Phasen in Stunden
            m = re.search(r"\[balance (\S+) \S+ (\S+) (\S+) \S+ (\S+)\]", text)
            for e in offen:
                if m:
                    e["schlaf"], e["kabel"] = round(float(m[3]) - float(m[1])), "1" in (m[2], m[4])
            offen = []
        elif m := re.match(r"(Call \d+: 0 -> 3|SMS indication)", text):
            e = {"uhr": uhr, "t": t, "art": "Anruf" if text[0] == "C" else "SMS", "nach": t - wach if wach is not None and t - wach < NAH else None,
                 "schlaf": None, "kabel": None, "ton": []}
            aus.append(e)
            if e["nach"] is not None:
                offen.append(e)
            if e["art"] == "Anruf":
                anruf = e
        elif anruf:
            seit = t - anruf["t"]
            if "Feedback" in text:
                anruf.setdefault("klingelt", seit)
            elif re.match(r"Call \d+: 3 -> 4", text):
                anruf["angenommen"] = seit
            elif text.startswith("Audio on"):
                anruf["ton_an"] = seit
            elif text.startswith(("Voice tuning: ", "Audio does not work")):
                anruf["ton"].append(text)
            elif re.match(r"Call \d+: \d+ -> 7", text):
                anruf["ende"] = seit
            elif text.startswith("Call ended"):
                anruf["grund"], anruf = text.split()[-1], None
    return aus


def main():
    seit, bis = (sys.argv[1:] + ["-7d", ""])[0], (sys.argv + ["", "", ""])[2]
    if len(sys.argv) < 2:
        seit = "-7d"
    befehl = ["journalctl", "--no-pager", "-o", "json", "--output-fields=MESSAGE,_SOURCE_MONOTONIC_TIMESTAMP,_BOOT_ID", "-g", MUSTER,
              "--case-sensitive=true", "--since", seit] + (["--until", bis] if bis else [])
    p = subprocess.run(["ssh", "-o", "ConnectTimeout=5", os.environ.get("HANDY", "user@172.16.42.1"), shlex.join(befehl)],
                       stdout=subprocess.PIPE, stdin=subprocess.DEVNULL)
    zeilen = []
    import time
    for z in p.stdout.splitlines():
        d = json.loads(z)
        if isinstance(d.get("MESSAGE"), str):
            zeilen.append((d["_BOOT_ID"], time.strftime("%d.%m. %H:%M:%S", time.localtime(int(d["__REALTIME_TIMESTAMP"]) / 1e6)),
                           int(d.get("_SOURCE_MONOTONIC_TIMESTAMP") or d["__MONOTONIC_TIMESTAMP"]) / 1e6, d["MESSAGE"]))
    ereignisse = auswerten(zeilen)
    s = lambda e, k: "%.1f s" % e[k] if k in e else "–"  # noqa: E731
    for e in ereignisse:
        lage = "wach" if e["nach"] is None else "aus dem Schlaf nach %s, %s; gemeldet %.1f s nach dem Aufwachen" % (
            "%d s" % e["schlaf"] if e["schlaf"] is not None else "?", {True: "am Kabel", False: "ohne Kabel", None: "Kabel ?"}[e["kabel"]], e["nach"])
        print("%s  %-5s  %s" % (e["uhr"], e["art"], lage))
        if e["art"] == "Anruf":
            print("%23s klingelt nach %s, angenommen %s, Ton an %s, Ende %s (Grund %s)%s" % ("", s(e, "klingelt"), s(e, "angenommen"),
                  s(e, "ton_an"), s(e, "ende"), e.get("grund", "?"), "; " + "; ".join(e["ton"]) if e["ton"] else ""))
    lang = [e["schlaf"] for e in ereignisse if e["schlaf"]]
    print("\n%d Ereignisse, davon %d aus dem Schlaf; längste Schlafphase davor: %s s" % (len(ereignisse), len(lang), max(lang, default="–")))


if __name__ == "__main__":
    main()
