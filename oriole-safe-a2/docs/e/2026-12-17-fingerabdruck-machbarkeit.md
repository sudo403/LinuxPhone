# Fingerabdruck: Machbarkeit neu bewertet (2026-12-17)

> Umgesetzt am selben Tag, siehe [Fingerabdruck](2026-12-17-fingerabdruck.md).

**Ergebnis: wahrscheinlich machbar, kommt als Nächstes.** Der Befund „nicht machbar“ vom [18. Oktober](2026-10-18-e-spike.md) ist überholt.
Damals gab es weder Trusty im Kernel noch Erfahrung mit Android-Programmen in einer abgeschotteten Umgebung. Beides ist seit dem AoC, GPS
und Modem vorhanden. Geprüft wurden nur Quellen, das Stock-Abbild und (nur lesend) das Handy. Am Sensor wurde noch nichts versucht.

## So macht es Android

Der Sensor (Goodix, unter dem Display) hängt am SPI-Bus der abgeschotteten Trusty-Umgebung. Linux sieht die Bilder nie. Bilder auswerten und
vergleichen erledigt Googles und Goodix' signiertes Programm in Trusty. Außerhalb davon laufen nur Steuerung und Beleuchtung:

| Teil | Aufgabe | Bei uns |
|---|---|---|
| Trusty-Treiber | Verbindung zu Trusty, `/dev/trusty-ipc-dev0` | ✅ läuft dauernd, der AoC braucht ihn |
| `gf_spi` (GPL, rund 1200 Zeilen) | Reset gpp4-3, Interrupt gpa9-2, `/dev/goodix_fp`, Meldungen über Netlink | fehlt, Quelle liegt in `quellen/soc-gs/drivers/input/fingerprint` |
| L27M (`UDFPS_AVDD`) | Strom für den Sensor | bekannt, bei uns aus |
| `g6.app` (11 MB, signiert) | das Programm in Trusty, geladen über `trusty_apploader` | liegt im Stock-Abbild |
| `storageproxyd` | verschlüsselter Speicher für Trusty (Dateien und RPMB im UFS) | liegt im Stock-Abbild, braucht `/dev/sg*` (`CHR_DEV_SG`, im Kernel aus) |
| `gatekeeper-service.trusty` | bestätigt eine PIN und stellt die Freigabe zum Anlernen aus | liegt im Stock-Abbild |
| `fingerprint-service.goodix` | Androids Fingerabdruckdienst (AIDL über Binder) | liegt im Stock-Abbild, Binder ist vorhanden |
| LHBM | heller Fleck im Display unter dem Finger | Befehle stehen in Googles Panel-Treiber (GPL), bei uns weggelassen |
| Kalibrierung | vermutlich aus der Partition `mfg_data` | Partition ist vorhanden |

## Weg

Wie bei GPS und Modem: Androids Programme laufen unverändert in einer abgeschotteten Umgebung, ein eigener Dienst verbindet sie mit Linux.
Auf der Linux-Seite übernimmt er die Schnittstelle von `fprintd` (auf dem Handy schon installiert), damit Sperrbildschirm und PAM ohne
Änderung damit arbeiten können.

1. **F.0 Sicherung:** `persist` und `mfg_data` sichern, klären, was `storageproxyd` schreibt (siehe Risiken).
2. **F.1 Kernel:** `gf_spi` portieren, L27M, `CHR_DEV_SG`. Nur im RAM.
3. **F.2 Trusty:** `storageproxyd` und `trusty_apploader` starten. Frage: Nimmt Trusty `g6.app` an?
4. **F.3 Sensor:** Fingerabdruckdienst starten. Frage: Findet er den Sensor und die Kalibrierung?
5. **F.4 Licht:** LHBM im Panel-Treiber, Punkt über dem Sensor, nur bei 90 Hz wie Android.
6. **F.5 Anlernen:** PIN über Gatekeeper, Finger anlernen und erkennen.
7. **F.6 Alltag:** Dienst mit `fprintd`-Schnittstelle, Sperrbildschirm, Schlaf.

Die Entscheidung fällt bei F.2 und F.3. Scheitern diese Schritte, ist der Rest hinfällig.

## Risiken und offene Fragen

- **RPMB und `persist/ss` sind empfindlich:** Trusty schützt seinen Speicher mit einem Zähler im UFS, der sich nicht zurückdrehen lässt. Schreibt
  Trusty in eine Kopie von `persist/ss`, kann das Original danach veraltet sein, auch für eine Rückkehr zu Android. Deshalb nichts starten, was
  schreibt, bevor das geklärt ist, und vorher den Nutzer fragen.
- **Entsperrter Bootloader:** Ob Trusty in diesem Zustand alles freigibt, ist bei uns nicht geprüft.
- **Keine Analyse von Trusty selbst.** Benutzt wird nur Androids vorgesehene Schnittstelle, es wird nichts umgangen.
- Der Fingerabdruckdienst erwartet weitere Android-Dienste (Display, Power, Thermal, Sensoren). Welche davon Pflicht sind, ist offen.
- `g6.app` und die Dienste dürfen nicht weitergegeben werden. Nachbauer holen sie wie bei GPS und Modem aus dem Factory-Image.
