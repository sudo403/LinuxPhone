# Kopfhörer und USB-Geräte am USB-C-Anschluss (2026-12-17, Kernel r314)

Das Handy gibt 5 V mit bis zu 900 mA aus und kann USB-Host sein. Geprüft am x1, ein echtes USB-Gerät fehlt noch.

## So macht es Android

Die 5 V kommen nicht aus dem Lader allein (`max77759_usecase.c`, `gs101-raviole-usecases.dtsi`): Lastschalter im Schutzbaustein
MAX20339 schließen (über `EXT_BST_EN` im USB-C-Baustein), der Lader hebt VBUS in Betriebsart 0xA an, dann übernimmt ein externer
Spannungswandler (GPIO 5 des MAX77759, Spannungswahl und Betriebsart an GPIO 3 und 4 des S2MPG10), der Lader geht auf 0.

## Umsetzung

- `drivers/regulator/max20339-otg.c` (Regler `usb-otg-vbus`), `gpio-s2mpg11.c` auch für den S2MPG10, `EXT_BST_EN` in `tcpci_maxim_core.c`.
- Der Lader darf die 5 V nicht abschalten, wenn das Ende des Ladens verspätet gemeldet wird (`charger_set_mode`).
- Rolle Host hält das Handy wach wie Androids Wachsperre `dwc3-otg`; der Einschlafdienst versucht es dann gar nicht erst.
- Abweichungen: Androids GPIO-Anbieter für den MAX20339 und dessen Interrupt (nur Protokoll) fehlen. Strombegrenzung am Akku (BCL) fehlt.

## Prüfung ohne USB-Gerät

| Test | Ergebnis |
|---|---|
| Rollentausch beim Strom mit dem x1 (`echo source > /sys/class/typec/port0/power_role`) | x1 meldet 5 V/900 mA vom Handy, Lader in Betriebsart 0, Rücktausch in Ordnung |
| Rolle Host von Hand (`/sys/class/usb_role/*/role`) | xHCI mit USB 2 und USB 3, Wachsperre aktiv, danach Netz zum x1 wieder da |
| Laden, USB-Netz, Tiefschlaf danach | unverändert |

**Offen:** USB-C-Kopfhörer oder Adapter mit eigenem Wandler (Pixel 6 kann keine analogen), Stick, Hub, Umschalten des Tons auf den Kopfhörer.
