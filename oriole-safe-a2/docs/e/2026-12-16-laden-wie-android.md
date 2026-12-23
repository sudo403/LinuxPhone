# Laden wie Android

Stand 2026-12-16, Kernel r307 (geflasht 17:05). Vorarbeit: [USB/HSI0-Restpunkte, Abschnitte a und e](../vorarbeit/2026-11-24-usb-bc12-hsi0-rest.md).

## Was bis r303 falsch war

| Befund | Folge |
|---|---|
| Der Mainline-Lader lädt fest mit 4,30 V und 2,27 A. | Der Akku wird nur zu etwa 85 % voll, dann meldet der Chip „fertig“. Gemessen am 2026-12-16. |
| Keine Temperaturgrenzen. | 2,27 A auch bei Frost oder über 45 °C. Android lädt dann langsamer oder gar nicht. |
| Ein Kabel mit USB-A-Stecker ergibt 0 mA, der Lader bleibt aus. | Kein Laden an alten Netzteilen, am Auto, an den meisten Rechnern. |
| USB-PD ist im Gerätebaum abgeschaltet. | Höchstens 5 V/3 A, an vielen Netzteilen nur 5 V/1,5 A. |
| Das USB-Gadget meldet 2 mA Bedarf. | Ein Rechner gibt den Strom nie frei. |
| Der Sicherheits-Zeitgeber des Chips läuft. | An schwachen Netzteilen bricht das Laden nach Stunden ab. |
| Dem Akku fehlt die Verknüpfung zum Lader. | Die Oberfläche rät den Ladezustand („lädt“, 14,9 Tage bis voll). |

## Wie Android lädt

Quellen: Gerätebaum der Stock-dtbo (`google,battery`), `google_battery.c`, `google_bms.c`, `google_charger.c` und
`max77759_charger.c` aus `kernel/google-modules/bms` (Zweig `android-gs-raviole-6.1-android16`, der Stock-Kernel ist 6.1.162),
`bc_max77759.c` und `usb_psy.c` aus `kernel/google-modules/soc/gs`.

**Stufen:** Der Akku wird bis 4,20 V, dann bis 4,30 V, dann bis 4,45 V geladen, jede Stufe mit kleinerem Höchststrom (mA):

| Akku | bis 4,20 V | bis 4,30 V | bis 4,45 V |
|---|---|---|---|
| unter 0 °C | 0 | 0 | 0 |
| 0 bis 10 °C | 1360 | 450 | 0 |
| 10 bis 20 °C | 2260 | 1360 | 1360 |
| 20 bis 42 °C | 4520 | 3160 | 2260 |
| 42 bis 46 °C | 3620 | 2260 | 2260 |
| 46 bis 48 °C | 2260 | 2260 | 0 |
| 48 bis 55 °C | 1360 | 0 | 0 |
| ab 55 °C | 0 | 0 | 0 |

**Alterung:** Ab 250 Ladezyklen sinkt die Endspannung, alle 100 Zyklen um 10 mV. Dieser Akku hat 479 Zyklen, also 4,42 V.

**Netzteile:** Typ-C-Angabe oder USB-PD gehen vor. Ohne beides entscheidet die BC1.2-Erkennung des Chips:

| Quelle | Strom |
|---|---|
| Ladegerät (DCP), Rechner mit Ladeanschluss (CDP) | 500 mA, nach 3 s 1500 mA |
| Rechner (SDP) | 100 mA, nach der USB-Anmeldung 500 mA, bei USB 3 900 mA |
| Rechner ohne Anmeldung nach 5 s (Ladekabel ohne Datenleitungen) | 1500 mA |

Der letzte Fall gilt nur, wenn sich seit dem Anstecken noch nie ein Rechner gemeldet hat (Patch 0192). Sonst spränge die Grenze
nach jedem Aufwachen kurz auf 1500 mA; so am Gerät gesehen mit r304.

## Umsetzung (Kernel r304 bis r307)

- **`max77759_msc.c`** (Patch 0189): Androids Ladealgorithmus als reine Rechenlogik. `tools/lader/abgleich/abgleich.sh` schneidet
  Googles `msc_logic()` aus der Quelle und lässt beide gegeneinander laufen: 60 000 simulierte Ladevorgänge, 13,5 Millionen
  Schritte, keine Abweichung. Eine Gegenprobe mit eingebautem Fehler fällt sofort auf.
- **`max77759_charger.c`** (0189): wendet das Ergebnis an, Takt 30 s, im Auslauf 2 s. Ohne Akkuwerte wird nicht geladen. Ist der
  Akku voll oder zu warm, versorgt der Chip das Handy weiter aus dem Netzteil (Modus 4). Nachgeladen wird ab 95 % bzw. 5 %
  unter dem erreichten Stand. Bis der Messchip die Zyklenzahl liefert (etwa 18 s nach dem Start), gilt der größte
  Alterungsabzug (0193). Im Systemschlaf wacht das Handy beim Laden alle 30 s auf und prüft die Temperatur.
- **`maxim_bc12.c`** (0188): BC1.2-Erkennung, Netzteil-Objekt `usb` wie bei Android.
- **Gerätebaum** (0190): Ladetabelle, Verknüpfung zum Messchip, USB-PD an, `usb-psy-name`.
- **Config:** `USB_GADGET_VBUS_DRAW=500`.
- **Anzeige:** Der Akku kennt jetzt „lädt“, „voll“ und „lädt nicht“.

**Nachsehen:** `sudo cat /sys/kernel/debug/max77759-lader/stand`, Kernelmeldungen mit „Laden:“ und „BC1.2:“.
Mitschnitt für Kabeltests: `scripts/lade-mitschnitt.py`.

**Zurück (Kernel-Zeile):** `max77759_lader.msc=0` = fest 4,30 V/2,27 A wie bis r303, `max77759_lader.aafv=0` = ohne Alterung,
`tcpci_maxim.bc12=0` = ohne BC1.2. USB-PD lässt sich nur im Gerätebaum abschalten (`pd-disable`).

## Ergebnis am Laptop (2026-12-16, RAM-Start)

| Prüfung | Ergebnis |
|---|---|
| USB-PD am Laptop (C auf C) | 5 V/3 A ausgehandelt, bis r303 1,5 A |
| BC1.2 | Laptop als SDP erkannt, nach der USB-Anmeldung 500 mA |
| Laden | von 85 auf 100 %, Ziel 4,42 V, am Ende 227 mA, dann „voll“ und 0 mA; 25 bis 27 °C |
| Nach „voll“ | Modus 4, Akku ruht, Oberfläche zeigt „voll geladen“ |
| Schlaf | deep 4 von 4; beim Laden wacht das Handy nach 30 s auf |

Noch nicht geprüft: USB-A-Netzteile, 9 V, Kälte und Wärme, hoher Ladestrom bei leerem Akku.

## Abweichungen von Android

- Der Alterungsabzug ist immer an. Auf dem Pixel 6 ist er dort eine Einstellung; ob sie ab Werk an ist, ist nicht geklärt.
- CDP beginnt wie DCP mit 500 mA; Android gibt erst nach 3 s überhaupt Strom frei.
- Kein Direktladen mit PPS (`pca9468`): An Googles 30-W-Netzteil lädt das Handy mit 9 V/2,2 A, unter Android schneller.
- Keine Drosselung nach Gehäusetemperatur und keine Überwachung der Steckertemperatur, nur nach Akkutemperatur.
- Kein adaptives Laden über Nacht, kein Akkuschutz bei dauerndem Kabel (Battery Defender).
- Ladegeräte ohne Daten halten die USB-Domäne weiter wach (Vorarbeit, Schritt A3).
