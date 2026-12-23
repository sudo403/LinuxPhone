# Vergleich: TheNoswad/pixel6-mainline-nura

Gelesen am 2026-12-16 (README, HARDWARE.md, Dateiliste; nichts davon ausprobiert). Quelle:
<https://github.com/TheNoswad/pixel6-mainline-nura>, Stand 2026-10-16, GPL-3.0, Kernel von
[M8](https://github.com/m8l8th814n-eng/gs101-mainline). Dasselbe Handy, ebenfalls postmarketOS und mit Claude gebaut.

| Bereich | Dort | Hier |
|---|---|---|
| Anrufe (VoLTE) mit Ton | **geht** (Verizon, T-Mobile US), erst 2,5–3 min nach dem Start | fehlt |
| SMS, mobile Daten | geht, in den USA geprüft | geht, mit Telekom Deutschland geprüft |
| MMS | geht | fehlt |
| Tiefschlaf | **geht nicht**, etwa 600 mA im Leerlauf | **geht**, 11,9 mA im Tiefschlaf (gemessen ohne Modem) |
| Hauptkamera hinten | geht nicht | geht, mit Autofokus |
| Front- und Ultraweitkamera | ruckelige Vorschau, Farben nicht abgestimmt | Androids Abstimmung |
| Bluetooth-Headset | Musik und Anrufe geprüft | gekoppelt, einzeln noch nicht geprüft |
| GPS | eigener Treiber ohne Broadcom-Programme, nur Kaltstart | Broadcom-Programme in Chroot, mit SUPL |
| Hörmuschel für Anrufe, Echounterdrückung | vorhanden | nicht eingerichtet |
| Vulkan, Waydroid, Gamepads, U-Boot | vorhanden | fehlt |

## Was davon für uns nützlich ist

1. **Anrufe:** `temp/modemmanager/0003-plugin-shannon.patch` (IMS-Anmeldung über SIT), `main/aoc-voiced` (hält den Sprachpfad im
   AoC offen), UCM-Profil „Voice Call“ und ihr `callaudiod`. Zeigt, dass VoLTE mit diesem Modem unter Linux geht.
2. **MMS:** die Änderungen an `mmsd-tng` und der Anbieterliste.
3. **GPS ohne Broadcom-Programme:** `main/bcm4776-gnssd`.
4. **Bluetooth-Freisprechen:** ihr `bootmac` und die Einstellungen.

Übernommener Code bleibt GPL-3.0 bzw. GPL-2.0 und braucht die Nennung der Urheber (TheNoswad, M8, ninelore).
