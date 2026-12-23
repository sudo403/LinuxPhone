# Telefonie: Machbarkeitsprüfung

Stand 2026-12-16. Nur Quellen, Stock-Image und lesende Blicke aufs Handy; das Modem wurde nicht angefasst.

**Ergebnis: wahrscheinlich machbar, aber das größte Einzelvorhaben des Projekts.** Die frühere Einschätzung „sehr wahrscheinlich
nicht machbar“ stammte aus der Zeit vor WLAN-PCIe, GPS und AoC. Die Bausteine, an denen es damals gescheitert wäre, haben wir
inzwischen. Ein fertiger Linux-Treiber für dieses Modem war bei der Suche nicht zu finden.

Kennzeichnung: **[B]** belegt aus Quelle oder Gerät, **[V]** Vermutung.

## Was im Handy steckt [B]

- Modem **Samsung Exynos 5123** („s5123“), eigener Chip mit eigener Firmware (`modem.bin` in `modem_a`, 200 MB).
- Verbunden über **PCIe-Kanal 0** (0x11920000, gleicher Baustein wie Kanal 1, an dem unser WLAN hängt) und 8 GPIOs. Den ersten
  Startcode bekommt es über **SPI 9** (2,1 MHz), alles Weitere über PCIe.
- Vier feste Speicherbereiche im RAM: 0xe8000000 (28 MB), 0xee000000 (4 MB), 0xf0000000 (8 MB), 0xf6200000 (4 KB).
- Die eigenen Daten des Geräts (IMEI, Funkabgleich) liegen in `efs`, `efs_backup` und `modem_userdata`. **Sie sind nicht
  ersetzbar.**

## Schicht für Schicht

| Schicht | Vorlage | Was wir schon haben | Einschätzung |
|---|---|---|---|
| Kerneltreiber `cpif` | Googles Quelle, Zweig `android-gs-raviole-6.1-android16`, öffentlich. Benötigt werden etwa 16 000 Zeilen | – | viel Portierarbeit, kein Rätsel [B] |
| PCIe-Kanal 0 | derselbe Treiber und dieselben PHY-Werte wie Kanal 1 | Kanal 1 läuft samt Schlaf | überschaubar [B]; Energiedomäne HSI1 fasst Linux bisher nicht an [B] |
| Modem starten | `cbd` (Stock), braucht nur libc, liblog, libcutils, libz, libjson | Android-Umgebung in einer Chroot wie beim GPS | gute Aussichten [B/V] |
| Dateidienst fürs Modem | `rfsd` (Stock), liest und schreibt `/mnt/vendor/efs` | ebenso | nur mit einer Kopie der EFS-Daten betreiben |
| Befehle an das Modem | **Weg 1:** AT-Befehle über `/dev/umts_router` (Kanal 0x15). **Weg 2:** `libsitril.so` bietet die alte RIL-Schnittstelle (`RIL_Init`), ansprechbar mit einem kleinen eigenen Programm wie beim GPS | `gnss-bridge` als Muster, Binder und SELinux-Dummy im Kernel | Weg 1 einfacher, Umfang unbekannt [V]; Weg 2 vollständig, weil Android ihn nutzt [B] |
| Oberfläche | ModemManager über D-Bus (Plasma-Wähler, Calls, Chatty) | ModemManager, Calls und Chatty installiert, `plasma-dialer` verfügbar | eigener Dienst mit ModemManager-Schnittstelle, gleiche Idee wie `oriole-sensoren` [V] |
| Mobile Daten | `cpif` legt `rmnet`-Netzwerkgeräte an | – | nach dem Start des Modems einfach [V] |
| Gesprächston | läuft vom Modem direkt zum AoC, Linux schaltet nur Wege (`Voice Call …`, `aoc_alsa_voice.c`) | AoC-Treiber mit Gesprächskanälen auf der Soundkarte (PCM 18 bis 22, 29) | machbar, aber viel Feinarbeit [V] |
| Schlaf | Modem schläft selbst, weckt über GPIO `gpa8-4` | deep mit Weckquellen | Androids Rechenwert: 2 mA zusätzlich [B] |

Zu Weg 1: Dass das Modem auf `/dev/umts_router` AT-Befehle annimmt, zeigt ein Beitrag im GrapheneOS-Forum (`AT+CFUN`,
`AT+GOOGSETNV`). Welche Befehle die Firmware des Pixel 6 freigibt, weiß man erst, wenn es läuft.

## Was schiefgehen kann

1. **Verlust von IMEI oder Funkabgleich.** `rfsd` schreibt in `efs`. Gegenmittel: vorher alle Partitionen sichern, die Dienste nur
   mit Kopien starten, die echten Partitionen höchstens lesend einhängen.
2. **Hänger beim Einschalten von HSI1/PCIe 0**, wie früher bei anderen Domänen. Gegenmittel: RAM-Start mit Rettungsmarke.
3. **Speicherkonflikt:** Unser CMA-Bereich für das Display (0xf0800000, 128 MB) überdeckt 0xf6200000. Er muss vorher umziehen.
4. **S2MPU vor PCIe 0** könnte Speicherzugriffe sperren. Bei WLAN war das kein Problem [V].
5. **VoLTE:** In Netzen ohne 2G/3G-Sprache braucht jedes Gespräch IMS. Das steckt in Modem und RIL, hängt aber an
   Netzbetreiber-Einstellungen. Gespräche können also scheitern, obwohl SMS und Daten gehen [V].
6. **Notrufe** sind bis zum Schluss nicht zuverlässig. Das Handy darf nicht das einzige Telefon sein.

## Vorschlag: in Stufen, mit Abbruchpunkten

| Stufe | Ziel | Abbruch, wenn |
|---|---|---|
| M.0 | EFS, EFS-Backup, Modem-Userdata und Modem-Partition sichern und prüfen | – |
| M.1 | HSI1 und PCIe 0 einschalten, Modem bekommt Strom, meldet sich im Boot-ROM | der Chip antwortet auch mit Androids Ablauf nicht |
| M.2 | `cpif` portieren, `cbd` lädt die Firmware, Modem meldet „online“, erste Antwort auf `AT` | die Firmware verlangt eine Prüfung, die nur Android liefert |
| M.3 | SIM, Netzanmeldung, SMS, mobile Daten | – |
| M.4 | Dienst mit ModemManager-Schnittstelle, Anzeige in der Oberfläche | – |
| M.5 | Anrufe mit Ton, Näherungssensor | nur Sprache fällt aus, Daten bleiben |
| M.6 | Schlaf mit Modem, Wecken bei Anruf, Stromverbrauch | – |

Nach M.2 ist die große Unsicherheit weg. Bis dahin braucht es keine SIM-Karte.

## Quellen

- Kerneltreiber: `https://android.googlesource.com/kernel/google-modules/radio/samsung/s5300` (Kopie `quellen/modem-rea/cpif`)
- Stock-Dienste: `/vendor/bin/{cbd,rfsd}`, `/vendor/lib64/libsitril.so` (Kopie `quellen/modem-rea/vendor`)
- Gerätebaum: Stock-`dtbo.img` (Overlay 0x20304), `vendor_boot.img`
- AT-Befehle: <https://discuss.grapheneos.org/d/28966-granting-root-access-to-adb-shell-only/13>
- Diagnosewerkzeug mit Unterstützung für dieses Modem: <https://github.com/fgsect/scat/wiki/Devices>
- Aufbau und Sicherheit des Modems: <https://i.blackhat.com/BH-US-23/Presentations/US-23-Karimi-Over-the-Air-Under-the-Radar.pdf>
