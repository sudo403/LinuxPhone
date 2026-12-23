# CPU-Takt wechseln, ohne auf die Firmware zu warten

Gefunden beim Messen von Firefox mit der Video-Ebene (5f): Die GPU war aus, der Verbrauch sank trotzdem kaum.

**Stand 2026-12-22 07:55:** Die erste Fassung (r939) hat das Handy im Dauertest aufgehängt. Die Korrektur (r940, nur RAM) hält am
Gerät. Der große Stromgewinn von r939 hat sich auf r940 **nicht bestätigt**: Die CPU-Last sinkt, der Verbrauch kaum (Abschnitt
„r940 am Gerät“).

## Ursache

- Bei einem Video wechselt der Taktregler (`schedutil`) den Takt des kleinen und des großen Clusters je etwa 400-mal in der
  Sekunde.
- Unser ACPM-Takttreiber schickte je Wechsel zwei Nachrichten (neuer Takt, dann Rückfrage) und wartete auf beide in einer
  `udelay`-Schleife: 0,43 und 0,55 ms je Wechsel. Die Threads `sugov:0` und `sugov:6` belegten damit 19 und 23 % eines Kerns.
- Android wartet bei MIF, INT und den drei CPU-Clustern nicht (`config.response = false` in `exynos_acpm_set_rate()`,
  `quellen/soc-gs/drivers/soc/google/cal-if/acpm_dvfs.c`) und nimmt den angeforderten Takt als den aktuellen.

## Messung (r939, ein Start, Schalter zur Laufzeit umgelegt)

Summe der PMIC-Kanäle, Firefox mit 1080p-Video im Vollbild auf der Video-Ebene, drei Runden im Wechsel:

| Variante | Firefox-Video | Lastspitzen (`burst.py`) |
|---|---|---|
| warten wie bisher (`clk_acpm.nowait=0`) | 1488 / 1322 / 1295 mW | 685 / 677 mW |
| **nicht warten** (`nowait=1`) | **950 / 953 / 1083 mW** | **617 / 612 mW** |
| nicht warten + Androids Grenze fürs Heruntertakten | 1274 / 1437 / 1235 mW | 655 / 631 mW |

- Firefox im Mittel 995 statt 1368 mW, also 27 % weniger; Lastspitzen 10 % weniger. Die Reaktionszeit war überall gleich
  (Median 8,6 ms).
- **Bewusste Abweichung von Android:** Dessen Regler `sched_pixel` taktet erst nach 5 ms (klein) bzw. 20 ms (mittel, groß)
  herunter. Bei uns kostet das Strom und bringt nichts Messbares, darum nicht übernommen.

## Absturz im Dauertest und Korrektur

`tools/cputakt/taktprobe.py` stellt auf allen Clustern zufällige Takte ein und vergleicht sie mit der Buchführung der
Firmware und den echten PLLs.

| Lauf (r939) | Wechsel | falsche Takte | Ergebnis |
|---|---|---|---|
| `nowait=0`, ohne Pausen | 6214 (1700/s) | 0 | gut |
| `nowait=1`, mit 20 ms Pausen | 3613 (834/s) | 0 | gut |
| `nowait=1`, ohne Pausen | – | – | **Handy hängt, startet neu** |

Wahrscheinliche Ursache, aus der dekompilierten ACPM-Firmware (`FUN_00007c84`): Ist die Antwortschlange voll, schreibt sie
„qfull“ ins Protokoll und bleibt **für immer** in einer Warteschleife. Der Kernel ließ nur einen Platz frei; solange jeder auf
seine Antwort wartete, fiel das nicht auf. Vom Absturz selbst gibt es kein Protokoll.

Nachgestellt am Rechner (`tools/acpm-sim/`): die Sendefunktionen des Treibers unverändert übersetzt, fünf Threads gegen eine
nachgebildete Firmware, die bei „qfull“ stehen bleibt; Schlangenlänge 3, 4, 8, 16 und 32:

| Fassung | nicht warten | warten |
|---|---|---|
| r939 | steht bei **jeder** Länge, nach 37 bis 153 Wechseln | gut ab Länge 8, steht bei 3 und 4 |
| r940 | gut, rund 19 500 Wechsel je Sekunde, höchstens 7 Antworten in der Schlange | gut |

Alle Rückfragen lieferten den zuletzt gewünschten Takt, auch beim Umschalten zur Laufzeit und mit langsamer Firmware; die
Prüfer von GCC für Wettläufe und Speicherfehler fanden im Treiber nichts. Die Länge der echten Schlange ist nicht bekannt.

Korrektur in `exynos-acpm.c` (Zweig `acpm-nowait` von linux-gs101, `4d6933917`): Reihenfolge und zwei freie Plätze wie
Androids `__acpm_ipc_send_data()`, dazu je Takt höchstens eine offene Anfrage. Der zweite Wechsel desselben Takts schläft, bis
der erste fertig ist.

## r940 am Gerät (2026-12-22, 07:32–07:55)

| Lauf | Wechsel | Ergebnis |
|---|---|---|
| `nowait=0`, ohne Pausen | 6454 (1850/s) | gut |
| `nowait=1`, ohne Pausen, 2× (daran hing r939) | 14 608 (2200/s) | kein Hänger |
| `nowait=1` mit Speicherlast, Temperatur- und PMIC-Lesen | 14 506 (1962/s) | kein Hänger |
| `nowait=1`, 3000 Runden | 70 846 (2281/s) | kein Hänger |
| `nowait=1`, nach jedem von 8 Schlafversuchen (6× deep) | je rund 1400 | 0 falsch, kein „no answer to request“ |

- „qfull“ als Ursache des Hängers ist damit gestützt, aber nicht bewiesen.
- **Scheinbar falsche Takte (14 von 9000, mit `nowait=0` 2 von 3000) waren ein Fehler der Probe:** War der gewünschte Takt zufällig
  auch der vorvorige, hielt sie den alten Stand für das Ergebnis. Der richtige Takt kam jedes Mal nach höchstens 0,47 ms, die PLL
  stimmte. `taktprobe.py` fasst jetzt bis zu 20 ms nach und zählt solche Fälle getrennt („noch unterwegs“).

Verbrauch wie oben gemessen, aber mit einem 105 s langen Video und Kontrolle, dass die Ebene läuft (734 bis 744 Bilder je Messung):

| Variante | Firefox-Video | CPU-Last | Lastspitzen | CPU-Last |
|---|---|---|---|---|
| warten (`nowait=0`) | 1023 / 1039 / 1137 mW | 105–113 % | 558 / 554 mW | 11–13 % |
| nicht warten (`nowait=1`) | 929 / 1097 / 1102 mW | 82–87 % | 536 / 544 mW | 7 % |

- Firefox: im Mittel 1066 gegen 1043 mW, der Unterschied (2 %) liegt in der Streuung. Lastspitzen 3 % weniger. Sicher ist nur die
  geringere CPU-Last (rund ein Viertel eines Kerns bei Firefox).
- Der kleine Cluster wechselt auf r940 nur 10 bis 15-mal je Sekunde, auf r939 rund 400-mal. **Vermutung, nicht geprüft:** r940
  begrenzt die Wechsel auf einen je 750 µs (`rate_limit_us`, Vorgabe des Kernels); das Messskript der Nacht setzte auf r939 die
  Grenze fürs Heruntertakten auf 0, die Vergleichsbasis „warten wie bisher“ war dann unruhiger als der geflashte Kernel.
- **Messfallen:** Das 15-s-Video friert in Firefox beim Neubeginn ein (unten); wie weit das die Zahlen von r939 verfälscht hat, ist
  offen. Beendet man Firefox wiederholt per `timeout`, zeigt es beim Start nur noch den Absturzdialog (im Testprofil abgeschaltet mit
  `toolkit.startup.max_resumed_crashes=-1`).

**Neuer Befund, unabhängig vom Takt: Firefox friert bei Videos in Schleife ein.** Beginnt das Video von vorn (`loop`), gibt der
V4L2-Decoder nach dem Leeren noch 4 Bilder aus, dann steht das Bild auf Bild 0, während die Zeit weiterläuft. 2 von 2 Läufen, mit
`nowait` 0 und 1 gleich. **Geklärt am 22.12.:** Fehler in `gs101-mfc` (Puffernummern mit Lücken), Korrektur für Kernel r332:
`docs/video/2026-12-22-mfc-treiber.md`.

## Offen

1. CPU-Leerlauf (SICD) und Kerne aus/an im Dauertest, Funk mit WLAN (am Arbeitsplatz kein eingerichtetes Netz).
2. Vergleich mit `rate_limit_us=0`: erklärt das den Gewinn von r939?

Notschalter: `echo 0 > /sys/module/clk_acpm/parameters/nowait`, dauerhaft `clk_acpm.nowait=0`.
