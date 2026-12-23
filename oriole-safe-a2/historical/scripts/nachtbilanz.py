#!/usr/bin/env python3
"""nachtbilanz.py [seit] [bis]: Verbrauch und Weckgründe einer Nacht ohne Kabel (Vorgabe: letzte 16 h), nur gelesen.

Verbrauch wie scripts/schlafbilanz.sh. Weckgründe aus dem Kernel-Protokoll: Modem = cp2ap_wakeup beim Aufwachen, Wecker = RTC
(WAKEUP_STAT 0x10), „WLAN, Taste oder Kabel“ = 0x20 ohne das Modem. Dazu die häufigsten Gründe, wach zu bleiben, und Anrufe/SMS aus dem
Schlaf (scripts/anrufe-im-schlaf.py). HANDY=… überschreibt das Ziel."""
import collections
import json
import os
import re
import shlex
import subprocess
import sys

H = os.path.dirname(os.path.realpath(__file__))
HANDY = os.environ.get("HANDY", "user@172.16.42.1")
MUSTER = r"gs101-sleep: aufgewacht|cp2ap_wakeup work pending|PM: suspend entry|^staying awake|^going to sleep|^woke up \(sleep"


def weckgruende(zeilen):
    """zeilen: (Start, Text) -> (Zähler der Weckgründe, Zähler der Gründe fürs Wachbleiben)"""
    gruende, wach, offen = collections.Counter(), collections.Counter(), None
    for start, text in zeilen + [(None, "PM: suspend entry")]:
        m = re.search(r"gs101-sleep: aufgewacht( \(vorzeitig[^)]*\))?, WAKEUP_STAT (0x\w+)", text)
        if offen and (m or "suspend entry" in text or start != offen[0]):      # nächste Runde: kein Modem gesehen
            stat = int(offen[1], 16)
            gruende["Wecker (RTC)" if stat & 0x10 else "WLAN, Taste oder Kabel" if stat & 0x20 else "ohne Merker"] += 1
            offen = None
        if m and m[1]:
            gruende["vorzeitig, SoC war noch nicht aus"] += 1
        elif m:
            offen = (start, m[2])
        elif "cp2ap_wakeup" in text and offen:
            gruende["Modem"] += 1
            offen = None
        elif text.startswith("staying awake"):
            wach[re.sub(r"\d+", "N", text)[:110]] += 1
    return gruende, wach


def main():
    seit, bis = (sys.argv[1:] + ["-16h", ""])[0] if len(sys.argv) > 1 else "-16h", sys.argv[2] if len(sys.argv) > 2 else ""
    grenzen = [seit] + ([bis] if bis else [])
    b = ["journalctl", "--no-pager", "-o", "json", "--output-fields=MESSAGE,_BOOT_ID", "-g", MUSTER, "--case-sensitive=true", "--since", seit]
    b += ["--until", bis] if bis else []
    starte = lambda *a: subprocess.Popen(a, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True)  # noqa: E731
    bilanz = starte("sh", H + "/schlafbilanz.sh", *grenzen)         # alle drei gleichzeitig
    anrufe = starte(sys.executable, "-B", H + "/anrufe-im-schlaf.py", *grenzen)
    journal = starte("ssh", "-o", "ConnectTimeout=5", HANDY, shlex.join(b))
    zeilen = [(d["_BOOT_ID"], d["MESSAGE"]) for d in map(json.loads, journal.communicate()[0].splitlines()) if isinstance(d.get("MESSAGE"), str)]
    print("== Verbrauch\n" + bilanz.communicate()[0])
    gruende, wach = weckgruende(zeilen)
    print("== Aufgewacht: %d" % sum(gruende.values()))
    for g, n in gruende.most_common():
        print("%5d  %s" % (n, g))
    if wach:
        print("== Wach gehalten von")
        for g, n in wach.most_common(5):
            print("%5d  %s" % (n, g))
    print("== Anrufe und SMS\n" + anrufe.communicate()[0])


if __name__ == "__main__":
    main()
