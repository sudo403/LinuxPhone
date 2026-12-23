# Sensoren am AoC (E.4) – Protokoll, Werkzeug und erste Messwerte

Stand 2026-12-16. Schritt 1 (Protokoll, 2026-12-15) und Schritt 2 (erster Versuch am Handy, 2026-12-16) sind erledigt:
**37 Sensoren antworten, Ergebnis in Abschnitt 6.** Als Nächstes kommt ein Dienst, der die Registry beim Start lädt.
Grundlage und Stufenplan: [Vorarbeit vom 24.11.](../vorarbeit/2026-11-24-usf-registry-sensoren.md). Wo sich beide
widersprechen, gilt dieses Dokument.

## Ergebnis

- **Protokoll vollständig** für alles, was wir brauchen: Registry laden, Sensorliste, Sensor starten und stoppen, Messwerte.
  Belegt aus `libusf.so`, die neben dem Client auch den Server-Code der Firmware enthält, mit Gegenprobe im Maschinencode
  der Firmware (gleiche Sprungtabelle der Anfragen).
- **Werkzeug fertig:** `tools/usf/usf.py` (nur Python, keine Fremdpakete).
- **Geprüft gegen Googles eigenen Server:** Der USF-Server aus `libusf.so` läuft unter `qemu-aarch64` auf dem Rechner. 19
  Prüfungen bestehen: Die Anfrage nach einem Server und die Zerlegung großer Nachrichten sind Byte für Byte gleich wie
  bei Googles Client, und Googles Registry enthält nach `laden` genau die Werte aus dem oriole-Skript.
- **Der Touch ist beim ersten Versuch nicht gefährdet**, solange `/dev/ftm5` und `/tbn` fehlen (Abschnitt 2).
- **Am Handy geprüft (2026-12-16):** Registry laden, Sensorliste und Messwerte. Stapel-Nachrichten (Art 4) und der Kanal mit
  Wecken kamen dabei nicht vor, sie sind nur gegen einen Ersatz getestet.

## 1. Berichtigungen zur Vorarbeit

| Vorarbeit | Richtig |
|---|---|
| Registry in Stufe 0 zeilenweise per `usf_reg_edit set` | Nur als ganzes Skript (Anfrage 0x18). Der Skriptleser legt einen neuen Knoten erst an, wenn alle seine Werte gelesen sind; zeilenweise gäbe es den Knoten vor seinen Werten |
| Passende `.reg`-Datei selbst auswählen | Der AoC wertet die Filterzeilen aus. Das HAL schickt alle Dateien samt Gerätekennung, unpassende werden übergangen |
| `StartSamplingReq` mit 15 Feldern, Feld 5 = Wecken | 17 Felder, Feld 5 = **nicht** wecken |
| Meldemodus ohne Werte | 1 fortlaufend, 2 bei Änderung, 3 einmalig; 0 lehnt der AoC ab |
| Anmeldung am Ereignis-Kanal evtl. nötig | Nur für Direktkanäle (gemeinsamer Speicher), nicht für normale Messwerte |
| Ob `sensor_test` in der Konsole existiert, offen | Steht in derselben Befehlstabelle wie `usf_reg_edit`, das am Gerät läuft |
| UUID `8bb8…c541` unklar | Zeitserver |
| Unterste 16 Bit im Messwert-Kopf = Sensor | Sensor-**Typ**, nicht die Nummer |

## 2. Touch: was der AoC ohne `/dev/ftm5` und `/tbn` tut

- **Geräte:** Nach „Registry geladen“ fragt der AoC jeden eingebauten Treiber nach seinem Registry-Pfad (`FUN_78041fda`).
  Fehlt der Knoten, legt er kein Gerät an; sonst eines je Unterknoten. Ohne `/dev/ftm5` wird `spi0` nie geöffnet.
- **Bus-Übergabe:** Fehlt `/tbn`, kehrt die Einrichtung sofort zurück (`FUN_7806c198`). Erst mit `tbn_mode=1` öffnet der AoC
  die Leitungen `gpio39`/`gpio90` und meldet den Interrupt an.
- `usf.py laden` lässt beide Knoten weg und setzt `/vsc single_tap_enable=0`, `long_press_enable=0`. Das ist eine bewusste
  Abweichung von Android, bis die Bus-Übergabe (TBN) im Kernel portiert ist (Stufe 4).

## 3. Nachrichten

Alles sind FlatBuffers. Texte sind Bytevektoren **mit** abschließender Null. Eine Nachricht hat höchstens **1012 Byte**
(`EfwTransportClient`, 0x3f4), größere werden zerlegt.

| Schicht | Felder |
|---|---|
| Hülle | 0 Art (1 Anfrage, 2 Antwort, 3 Fragment, 4 Stapel, 5 Ereignis, 9 Messwerte), 1 Inhalt |
| Anfrage | 0 Kennung, 1 laufende Nummer, 2 Server-Nummer, 3 Daten |
| Antwort | 0 Kennung, 1 laufende Nummer, 2 Fehler (0 = gut), 3 Daten |
| Fragment | 0 fest 1, 1 Gesamtgröße, 2 Ort, 3 Daten; nur lückenlos und der Reihe nach |
| Stapel | 0 Vektor von Tabellen, darin 0 = eine vollständige Nachricht |

| Kennung | Anfrage | Daten | Antwort |
|---|---|---|---|
| 1 | Echo | 0 Bytes | 0 Bytes |
| 3 | Server suchen (an Nummer 1) | 0 UUID | 0 Nummer |
| 5 | Sensorliste | – | 0 Vektor von Nummern |
| 4 | Sensor-Info (an den Sensor) | – | siehe unten |
| 8 | Sensor starten | siehe unten | 0 Abo-Nummer |
| 9 | Sensor stoppen | 0 Abo-Nummer | – |
| 10 | neu einstellen | 0 Abo, 1 Periode, 2 Latenz, 3 passiv, 4 „passiv“ übernehmen | – |
| 0x0b / 0x19 | Zeit abgleichen / lesen | 0, 1 Zeiten in ns / – | – / 0 Zeit |
| 0x0e | Puffer leeren (alle Abos dieses Kunden am Sensor) | 0 Kennung für die Fertigmeldung | – |
| 0x15 | Registry lesen | 0 Pfad | 0 Werte (je 0 Name, 1 Wert), 1 Unterknoten (je 0 Name) |
| 0x16 | Registry setzen | 0 Pfad, 1 Werte | – |
| 0x17 | Registry löschen | 0 Pfad, 1 Name | – |
| 0x18 | Skript laden | 0 Text, 1 CDT, 2 MLB | – |
| 0x1b | Registry als Skript | 0 Pfad | 0 Text |

Server: Registry `d76a14cc…82c0`, Sensoren `6b31cbf0…fc4d`, Zeit `8bb81b18…c541`.

**Sensor-Info:** 0 Name, 1 Typ, 2 Messbereich (float), 3 kleinste Periode ns, 4/5 FIFO-Größe, 6 größte Periode ns, 7 Hersteller,
8 Ratenumrechnung möglich, 9 Auflösung (float), 10 Registry-Pfad, 11 laufende Nummer je Typ, 12 kleinste Periode ohne
Begrenzung, 13 versteckt (Android zeigt ihn nicht).

**Sensor starten:** 0 Modus, 1 Periode ns, 2 Latenz ns, 3 Ratenumrechnung (`src`), 4 passiv, 5 nicht wecken, 6 Ereignis-Kanal
(0 = dieser), 7 und 8 nur für Direktkanäle (Kennung, Android-Typ), 9 Aufbereitung (−1 roh, 0 Werk, 1 Umgebung, 2 Laufzeit, 3 alles = Vorgabe), 10 Kunde,
11 Zeitstempel in Android-Zeit, 12 stromsparender Speicher, 13 `include_bias`, 14 Periode nicht begrenzen. Bedeutung
von 15 und 16 offen; Android lässt sie auf der Vorgabe (1 und 0).

Wie Android setzt `usf.py` bei fortlaufenden Sensoren `src`, wenn der Sensor es kann. „Nicht wecken“ wählt zugleich den
Kanal `…usf.non_wake_up`.

**Messwerte (Art 9, kein FlatBuffer):** `u32` Format (1), `u32` Kunde, `u32` Abo, `u32` Kopf = Breite << 26 | Anzahl << 16 | Typ;
je Messwert `u64` (Bits 0–59 Zeit in ns, 60–63 Genauigkeit) und Breite × `float`. Androids HAL übernimmt die Zahlen
unverändert, sie sind also schon in Android-Einheiten (m/s², rad/s, µT, hPa, Lux). Genauigkeit: 0 = hoch, 1 = unbrauchbar,
2 = niedrig, 3 = mittel.

**Gerätekennung:** CDT = `product << 16 | stage << 12 | major << 8 | minor << 4 | variant` aus `/chosen/plat/*` (je 4 Byte, höchstes
zuerst); MLB = Zahl hinter „MLB“ in `/chosen/config/pcbcfg`.

**Ablauf beim HAL:** Server suchen, Skripte laden (`/vendor/etc/sensors/registry`, darin `append`, dann `persist`, dann
`/data/…`), `/ loaded=1`, Zeit abgleichen, Sensorliste. Steht `loaded` schon, lädt Android nicht noch einmal.

Typnummern und Meldemodus je Typ stehen in `tools/usf/usf.py` (`TYPEN`, `BEI_AENDERUNG_TYPEN`, `EINMALIG_TYPEN`), abgeschrieben
aus Androids HAL.

## 4. Werkzeuge

| Datei | Zweck |
|---|---|
| `tools/usf/usf.py` | Registry prüfen, laden, lesen; Sensoren auflisten; messen. Aufruf: `usf.py --help` |
| `tools/usf/flach.py` | FlatBuffers schreiben und lesen |
| `tools/usf/test_usf.py` | Prüfungen; ohne Googles Server laufen 10 von 19 |
| `tools/usf/abgleich/abgleich.sh` | alle Prüfungen gegen Googles Server unter `qemu-aarch64` |
| `tools/aoc-fw-rea/usf-vorbereiten.sh` | füllt `quellen/usf-rea/` aus dem Stock-Abbild, mit `rea` samt Ghidra-Lauf |
| `tools/aoc-fw-rea/zeig.py`, `fw.py`, `such.py`, `reltab.py` | im Dekompilat von Bibliothek und Firmware nachschlagen |

Für spätere REA an der Firmware: Der Code läuft an `0x7800d000`, nicht an `0x9800d000`. `mkelf.py` ist berichtigt; Ghidra
erkennt damit 7249 statt 4505 Funktionen.

## 5. Schritt 2: erster Versuch am Handy (mit dem Nutzer)

Alles wirkt nur im Arbeitsspeicher des AoC. Ein Neustart stellt den alten Zustand her.

1. **Nur lesen, am Kabel:**
   - `usf.py` und `flach.py` sowie `quellen/usf-rea/registry/sensors/registry/` nach `/var/tmp/usf/` kopieren.
   - `sudo python3 usf.py pruefen registry` → genau ein oriole-Skript passt (erwartet `oriole_dvt.reg`).
   - `persist` sichern: `sudo dd if=/dev/disk/by-partlabel/persist of=/var/tmp/persist.img bs=1M`, nach `stock/persist/`
     holen. Dann nur lesend einhängen (`mount -o ro,noload`) und `sensors/registry/` herauskopieren (Werkskalibrierung).
2. **Vorbereiten:** `sudo systemctl disable oriole-aoc-registry.service`, neu starten, Kabel stecken lassen. Danach
   `sudo modprobe -a aoc_channel_dev aoc_char_dev aoc_control_dev`.
3. **Laden:** `sudo python3 usf.py stand` (erwartet: nicht geladen), dann
   `sudo python3 usf.py laden registry registry/append persist-registry --fertig`.
4. **Messen:** `sudo python3 usf.py sensoren`, dann `sudo python3 usf.py messen accelerometer`. Flach auf dem Tisch
   sollte eine Achse etwa 9,8 zeigen. Danach Licht und Näherung.
5. **Prüfen:** Touch, Ton, WLAN in Ordnung? Danach deep: schaltet MIF im Schlaf noch ab, wie hoch ist der Strom
   (`tools/odpm/odpm.py`, Schienen L6S und L7S)?
6. **Zurück:** `sudo systemctl enable oriole-aoc-registry.service`, neu starten.

**Abbrechen bei:** Touch-Ausfall, Neustart oder Absturz des AoC, MIF bleibt im Schlaf an.

## 6. Ergebnis von Schritt 2 (2026-12-16, Kernel r303, Gerät r54)

- **Gerät:** CDT 0x36100 (Serie). `oriole_dvt.reg` passt als einziges Skript. `persist` enthält Werkskalibrierungen für
  Beschleunigung, Gyroskop, Barometer, Licht, Näherung und Rücklicht; gesichert unter `stock/persist/`.
- **Laden:** Skripte und `/ loaded=1` etwa 40 s nach dem Start, danach sofort 37 Sensoren statt 15. Die 30 s Wartezeit des
  bisherigen Dienstes waren nicht nötig. Wie früh es geht, ist nicht ausprobiert.
- **Messwerte:**

| Sensor | Ergebnis |
|---|---|
| Beschleunigung (LSM6DSR) | flach 9,76 m/s² auf z; quer ±10 auf x, beide Richtungen |
| Gyroskop (LSM6DSR) | in Ruhe unter 0,003 rad/s |
| Luftdruck (ICP10101) | 998,8 hPa |
| Licht (TMD3719) | erster Wert = Lux: 0,9 bei abgedecktem Rand, 28 beim Anleuchten |
| Näherung (TMD3719) | erster Wert in cm: 5 = frei, 0 = nah; dreimal Hand davor, dreimal erkannt |
| Kompass (MMC5603) | liefert Werte, nicht kalibriert |
| Gerätelage (errechnet) | nur ein Wert (0); die Querlagen dauerten je etwa 1 s. Mit längeren Lagen nachprüfen |

- **Schlaf:** deep 600 s am Kabel, USB-Domäne aus: MIF schaltet ab, 2 mAh = 11 mA (14.12. im selben Aufbau 23 mA). Ein mAh
  entspricht hier 6 mA, belegt ist also nur „nicht schlechter“. Sensoren messen nach dem Aufwachen weiter.
- **Touch:** wie in Abschnitt 2 vorhergesagt startet nur der FTM5-Verwalter, ohne Gerät. Touch, WLAN und Soundkarte in
  Ordnung; der Nutzer hat nichts Auffälliges gemeldet.
- **AoC-Protokoll** (`/dev/acd-logging`): nur fehlende Werte mit Vorgabe. Die Meldungen „finger in the jar“ stehen dort auch
  schon vor dem Laden der Registry.
- **Kanaltreiber:** `write()` und `read()` zählen 4 Byte Kanalnummer mit; `usf.py` berücksichtigt das.
- **Zustand danach:** Der alte Dienst `oriole-aoc-registry` ist wieder eingeschaltet. Bis zum nächsten Neustart bleibt die
  volle Registry geladen, danach gilt wieder nur die Marke.

**Für weitere Mitschnitte:** nie Touch-Koordinaten aufzeichnen, sie verraten die PIN. Es reicht, Berührungen zu zählen.

## 7. Ergebnis von Schritt 3: Startdienst und Bildschirmdrehung (2026-12-16, Gerät r55)

- **Pakete:** `firmware-google-oriole-sensors` r0 (Skripte aus dem Stock-Image) und Gerät r55. Quelle des Dienstes ist
  `tools/usf/`; im Gerätepaket heißen `usf.py` und `flach.py` `sensoren-usf.py` und `sensoren-flach.py`.
- **`oriole-sensoren-vorbereiten`** wartet auf den AoC, lädt die Kanaltreiber und kopiert einmalig die Werkskalibrierung
  aus `persist` (nur lesend eingehängt) nach `/var/lib/oriole/sensoren`.
- **`oriole-sensoren`** lädt die Skripte wie Androids Sensor-HAL, setzt `/ loaded=1` und bedient danach
  `net.hadess.SensorProxy`. Er ersetzt `oriole-aoc-registry`. Fehlen die Skripte, setzt er wie dieser nur die Marke. Nach
  einem Neustart stehen alle acht Skripte 18 s nach dem Kernelstart, 0,4 s nach dem Start des Dienstes; kürzere
  Wartezeiten als in Schritt 2 schaden nicht.
- **Lage:** kommt aus dem AoC-Sensor „Device Orientation“ (Nummer 54), den auch Android benutzt. Linux rechnet nichts und
  bekommt nur Änderungen.
- **An und aus:** KWin und der Anmeldebildschirm fordern den Sensor beim Einschalten des Displays an und geben ihn beim
  Ausschalten frei, wie Android. Im Schlaf läuft er nicht.
- **Schlaf:** deep 600 s am Kabel, USB-Domäne aus: gültig, MIF-Aus +1. Die Schlafphase selbst brauchte 2 mAh (etwa 12 mA),
  das ganze Messfenster mit den Wachzeiten davor und danach 4 mAh (23 mA). Ein mAh entspricht hier 6 mA.
- **Berechtigung:** Der Dienst fragt polkit wie `iio-sensor-proxy` (`net.hadess.SensorProxy.claim-sensor`); D-Bus- und
  polkit-Regeln stammen aus diesem Paket. Dessen Dienst startet nie, weil es keinen IIO-Sensor gibt.
- **Licht:** ab Gerät r56 angebunden, siehe [Automatische Helligkeit](2026-12-16-automatische-helligkeit.md). Näherung
  ab Gerät r59, siehe Abschnitt 9.
- **Drehtest des Nutzers (11:35, Plasma Mobile):** aufrecht, links quer, kopfüber, rechts quer, aufrecht; die Lage stimmt
  jedes Mal, KWin zieht das Bild in höchstens einer Sekunde nach. In Schritt 2 fehlten die Querlagen nur, weil sie zu
  kurz gehalten waren. KWin dreht auch kopfüber; Android tut das auf Telefonen in der Vorgabe nicht.
- **Prüfungen:** `tools/usf/abgleich/abgleich.sh` (Protokoll und Dienst gegen Googles Server in qemu).

## 8. Nächste Schritte

1. Näherung: erledigt, siehe Abschnitt 9. Helligkeit: [eigene Seite](2026-12-16-automatische-helligkeit.md).
2. Stromverbrauch mit laufendem Lagesensor bei eingeschaltetem Display und ein Nachtlauf ohne Kabel.

## 9. Näherung: Bildschirm am Ohr aus (2026-12-17, Gerät r59)

- **Wie Android:** Der Sensor läuft nur im Gespräch über den Hörer. Nah (unter 5 cm) schaltet den Bildschirm sofort aus, fern nach
  250 ms wieder an (`DisplayPowerProximityStateController`). Beim Umschalten auf den Lautsprecher geht er sofort an, nach dem
  Auflegen erst, wenn das Handy vom Ohr weg ist. Quelle: Androids Verhalten aus dem AOSP-Quelltext bekannt, am Stock-Image nicht
  nachgeprüft.
- **Sensor:** TMD3719, Nummer 23, Typ 3. Die Sondertypen für Gespräche (0x45) und AOD (0x44) gibt es auf dem Pixel 6 nicht.
- **`oriole-sensoren`** bietet ihn als `ProximityNear` an, schon entprellt. Phosh wertet ihn im Gespräch selbst aus (dort nicht geprüft).
- **`oriole-ohr`** (Paket `modem-google-oriole` r6, nur unter Plasma): verfolgt `oriole-gespraech` und schaltet über KWins
  `org_kde_kwin_dpms`. Die Einschalttaste am Ohr hat Vorrang.
- **KWin 6.8** fordert den Sensor selbst an, aber nur bei dunklem Bildschirm, um Doppeltippen in der Tasche zu ignorieren. Er liefe dann
  auch im Schlaf. `/etc/xdg/kwinrc` schaltet das ab (`DoubleTapWakeup=false`); Doppeltippen weckt hier ohnehin nicht. Geprüft: Bei
  dunklem Bildschirm bleibt der Sensor aus.
- **Abweichung:** Androids Sensor weckt das Handy, unserer nicht. Nach dem Auflegen bleibt es deshalb bis zu 15 s wach und wartet auf
  „fern“. Danach schaltet die Einschalttaste ein.
- **Test mit dem Nutzer (vorgetäuschtes Gespräch, Plasma Mobile):** siebenmal abgedeckt, siebenmal aus und wieder an. Mit einem echten
  Anruf noch nicht geprüft.
