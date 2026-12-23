# Automatische Helligkeit wie Android (E.4 Schritt 4)

Stand 2026-12-16, Gerät r57 und Kernel r307. Helligkeit vom Nutzer bestätigt, Sonnenmodus noch nicht in der Sonne geprüft.

## Wie Android es macht

Quellen: `framework-res__oriole__auto_generated_rro_vendor.apk` und `/vendor/etc/displayconfig/display_id_….xml` aus dem
Stock-Image (gelesen mit `tools/licht/arsc.py`), dazu `AutomaticBrightnessController.java`, `HysteresisLevels.java` und
`BrightnessMappingStrategy.java` aus AOSP (`android-16.0.0_r1`; gegen Android 17 nicht geprüft).

| Teil | Wert |
|---|---|
| Sensor | `com.google.sensor.auto_brightness` (USF-Typ 0x30), nicht der rohe Lichtsensor |
| Kurve | 21 Stützstellen von 0 Lux = 5,1 Nits bis 20000 Lux = 900 Nits, monoton kubisch verbunden |
| Panel | 2 bis 500 Nits im Normalbereich, darüber Sonnenmodus (HBM) bis 800 Nits ab 10000 Lux, höchstens 5 von 30 Minuten |
| Schwellen | je nach Umgebung 22 bis 519 % heller (mindestens 10 Lux) oder 28 bis 68 % dunkler (mindestens 2 Lux) |
| Wartezeit | 1 s heller, 4 s dunkler; gewichtetes Mittel über 5 s und über 50 ms müssen beide jenseits der Schwelle liegen |
| Vorgabe | eingeschaltet (`def_screen_brightness_automatic_mode`) |

## Umsetzung

- **`tools/usf/licht.py`:** Androids Regler (Mittelwerte, Schwellen, Wartezeiten) als eigene Klasse, gegen die AOSP-Quelle
  geprüft. Läuft im Dienst `oriole-sensoren`, der das Ergebnis als `LightLevel` an `net.hadess.SensorProxy` meldet.
- **KWin 6.8** regelt selbst: Es fordert den Sensor nur bei eingeschaltetem Display an, schlägt die Helligkeit in einer Kurve
  nach und lernt, wenn man den Regler bewegt. Nach jeder Änderung wartet es 2 s und nimmt dann den aktuellen Wert. Der
  Dienst kündigt einen Wechsel deshalb 2 s vorher an und nimmt ihn zurück, falls er ausfällt.
- **`oriole-helligkeit-vorgabe`** läuft vor KWin (Drop-in für `plasma-kwin_wayland.service`). KWins eigene Vorgabe ist „immer
  100 %“; das Skript ersetzt sie einmalig durch Androids Kurve und schaltet die automatische Helligkeit ein. Eine gelernte
  Kurve oder ein späteres Ausschalten fasst es nicht mehr an.
- **Umrechnung:** 2 bis 500 Nits linear auf Panelstufe 4 bis 2047, KWins Prozentwert ist Stufe / 2047. Geraden statt Androids
  Kubik weichen höchstens 2,3 % ab.

## Ergebnis am Gerät (2026-12-16, 11:50)

| Umgebung | Panelstufe | Soll aus der Kurve | Dauer |
|---|---|---|---|
| 7 Lux (Schreibtisch) | 114 | 114 | – |
| Sensor zugehalten, 1,7 Lux | 61 | 61 | 4 s |
| angeleuchtet, 37 Lux | 198 | 198 | 2 bis 3 s |
| angeleuchtet, 65 Lux | 237 | 237 | 2 s |

KWin blendet in etwa einer Sekunde über. Lage- und Lichtsensor gehen mit dem Display aus und wieder an, im Schlaf laufen sie
also nicht. Nicht geprüft: der Helligkeitsregler bei laufender Automatik und helles Tageslicht.

## Sonnenmodus (HBM), Kernel ab r306, Gerät ab r57

- **Android:** ab 10000 Lux, nur mit automatischer Helligkeit, nur bei 90 Hz, höchstens 300 s in jeder halben Stunde und
  eingeschaltet nur mit mindestens 60 s Rest (`displayconfig`, `HighBrightnessModeController.java`). Im Panel setzt er die
  HBM-Bits in 0x53 (0xE0) und nutzt die Stufen 2048 bis 4095 für 550 bis 800 Nits; beim Wechsel blendet das Panel 5 s über
  (`panel-samsung-s6e3fc3.c`, `BrightnessController.cpp`).
- **Panel-Treiber** (Patch 0191): Datei `sonne` am DSI-Gerät (`/sys/bus/mipi-dsi/devices/1c2c0000.dsi.0/sonne`), schreiben
  0 oder 2048 bis 4095, lesen „Stufe Restsekunden“. Zeitgrenze, 90 Hz und „nur bei voller Helligkeit“ prüft der Kernel, weil
  sie das Panel schützen. Ein Ablaufmodell mit zufälligem Ein und Aus kam nie über 300 s je halbe Stunde.
- **`oriole-sensoren`** fordert ihn ab 10000 Lux an und alle 30 s erneut, solange es hell bleibt. KWin steht ab 6417 Lux ohnehin
  auf 100 %. Regelt der Nutzer herunter, endet der Sonnenmodus von selbst.
- **Geprüft am Gerät:** An, Aus, Herunterregeln und Zeitbuchung über die Datei `sonne`. Nicht geprüft: das Bild in der Sonne.
- **Nicht übernommen:** Androids Drosselung der Helligkeit bei Wärme.

## Abweichungen von Android

- Heller wird es nach 2 statt 1 s, weil KWins Wartezeit fest ist. Dunkler stimmt mit 4 s.
- Nach dem Einschalten des Displays setzt Android die Helligkeit sofort, KWin erst nach 2 s.
- Änderungen unter 20 % übergeht KWin (Android: 10 % heller, 20 % dunkler).
- Aus dem Regler lernt KWin nur an der einen Stelle, Android verschiebt die ganze Kurve.
- Beim allerersten Anmelden gibt es noch keine KWin-Einstellungen; die Kurve kommt dann erst bei der zweiten Anmeldung.

## Zurück

Automatische Helligkeit in KWin aus: `kscreen-doctor` bzw. Bildschirmeinstellungen. Startwert wiederherstellen:
`autoBrightnessCurve` in `~/.config/kwinoutputconfig.json` löschen und neu anmelden.
