# Lautstärke und Sprachaufbereitung im Gespräch (M.5)

Stand 2026-12-17, `modem-google-oriole` r7, `klang-google-oriole` r1, Kernel r313 und Gerät r59 unverändert. **Vom Nutzer am 2026-12-22 bestätigt**, siehe Nachtrag.

## Befund

Unter Android läuft die Sprache durch ein eigenes Modul im AoC (Fortemedia): Echo- und Geräuschunterdrückung, Klang und Lautstärke. Bei uns
war es nie geladen. Drei Dinge fehlten:

1. **`Audio DSP Mode = Telephony`.** Erst dieser Mixerwert lädt das Modul. Ohne ihn lehnt der AoC jeden Befehl dafür mit −1 ab.
2. **Die Abstimmung** für Hörer und Lautsprecher (`HANDSET.dat`, `HANDSFREE.dat`) samt Lautstärketabelle.
3. **Die Lautstärkestufe.** Die Tasten ändern unter Android nur sie, nicht Modem, Verstärker oder `Voice Call Rx Volume` (Attrappe).

## So macht es Android (REA 2026-12-17)

`audio_fortemedia_aoc.so` (`update_voice_call`, `send_rx_tuning`) und `audio.platform.aoc.so`. Ziel ist Block 19 (`ABLOCK_MODEM`),
Komponente 3 (Fortemedia). Einzelwerte gehen mit 0x00d1, Blöcke mit 0x00d2 über `/dev/acd-audio_bulk_tx`.

| Schritt | Inhalt |
|---|---|
| Rechenleistung | Komponente 31, Schlüssel 0 (voll), am Ende Schlüssel 1, wenn weniger reicht |
| Gesprächsdaten | 32 Byte: Bandbreite bei 0x12, Mikrofonzahl bei 0x18 (Hörer 2, Lautsprecher 3) |
| Abstimmung Senden, Empfangen | Kopf `u16 2, u16 Länge+12, u32 0x10, u32 Länge`, 3588 und 628 Byte |
| Lautstärketabelle | Kopf `u16 0, u16 Länge+20, u32 0x11, u32 Länge+8, u32 7, u32 392`, 7 × 392 Byte |
| Stufe | Schlüssel 0x12, Wert 0…6 (`ro.config.vc_call_vol_steps=7`) |

- Parameter 0x8081 der Tabelle ist die Verstärkung: Hörer 12, 20, 32, 53, 87, 142, 256, Lautsprecher 17, 25, 36, 51, 73, 116, 256
  (256 = 0 dB), also 3 bis 7 dB je Stufe. Beim Lautsprecher ändern sich ab Stufe 5 auch Klangwerte.
- **Bandbreite:** Das Modem meldet sie mit 0x0A0C, Byte 8: 0 = 8 kHz, 1 = 16 kHz, 8 = 32 kHz, 9 = 48 kHz.

## Messung ohne Anruf

Androids Weg für Internettelefonie (PCM 16) läuft durch dasselbe Modul. Sprache mit −9 dBFS Spitze, Mikrofon des Handys, A-bewertet:

| Weg | bisher (ohne Modul) | Stufe 1 | Stufe 5 (Vorgabe) | Stufe 7 |
|---|---|---|---|---|
| Lautsprecher im Gespräch | −48,6 | −58,0 | −45,8 | **−40,2** |
| Hörer | −55,7 | −78,6 | −68,6 | −59,5 |

Der Lautsprecher wird also bis zu 8 dB lauter als am 2026-12-16. Der Hörer bleibt in der höchsten Stufe etwa 4 dB unter dem bisherigen Wert;
das ist Androids Grenze. Die Werte des Hörers sind nur grob, das Mikrofon sitzt am anderen Ende.

## Umsetzung

- `tools/audio/sprache/sprache.py` sendet, `fvsam.c` holt die Daten beim Paketbau mit Fortemedias eigenem Parser (qemu) aus den `.dat`-Dateien.
- `gespraech.py`: lädt das Modul, stimmt bei Gesprächsbeginn, Wechsel des Ausgangs und neuer Bandbreite ab (dabei kurz stumm).
- **Tasten:** Im Gespräch fängt der Dienst das Tastengerät ab, sonst wanderte die Musiklautstärke mit. Die Einschalttaste hängt am selben Gerät
  und geht über `uinput` weiter. Gedrückt halten wiederholt. Jeder Ausgang merkt sich seine Stufe (`/var/lib/oriole-gespraech/stufen.json`).
- `oriole-modem` gibt die Bandbreite als `AudioFormat` des Anrufs weiter, `oriole-callaudio` zeigt den Lautstärkebalken (Plasma, Phosh).
- **Prüfen ohne Anruf:** `tools/modem/lautstaerke-probe.py` (2026-12-17 bestanden: Stufen, Halten, Ausgang, Bandbreite, Aufräumen).
- **Zurück:** auf dem Handy `sudo apk add --allow-untrusted ~/kt/r59/modem-google-oriole-1-r6.apk ~/kt/r59/klang-google-oriole-1-r0.apk`.

## Nachtrag 2026-12-22 (Issue #1)

**Der Lautsprecher war seit dem Neuaufsetzen vom 2026-12-19 zu leise**, auch beim Freisprechen: Verstärkung 10 statt 17 (rund 6,5 dB), ohne
Werkskalibrierung, bei allen 38 Starts.

- Ursache: `oriole-audio` kopiert `persist/audio/speaker.cal` einmalig nach `/var/lib/oriole`. Diese Kopie war weg, und das neue Kopieren
  scheiterte, weil der Fingerabdruck-Dienst `persist` da schon schreibbar eingehängt hatte. Vibration und Sensoren hatten dafür schon einen
  Ausweichweg, der Ton nicht.
- Behoben in `oriole-audio` 1.0.1 (liest dann mit `debugfs`, schreibt nichts auf `persist`). Am Handy unter derselben Bedingung geprüft.
- Prüfen: `journalctl -b -u oriole-audio | tail -2` muss „factory calibration applied, gain 17“ zeigen.
- Die Messwerte oben stammen von vorher, mit Kalibrierung, und gelten weiter.

**Echtes Gespräch vom 2026-12-21, 17:35** (ankommend, 19 s, Hörer, `oriole-modem` 1.1.0), aus dem Journal: Modem meldet 16 kHz, das Sprachmodul
nimmt die Abstimmung ohne Fehler an, Bildschirm am Ohr aus und beim Wegnehmen wieder an. Tasten und Lautsprecher wurden dabei nicht benutzt.

**Mit vorgetäuschtem Gespräch auf r334 bestanden:** alle Stufen, Halten, Lautsprecher, 32 kHz, Aufräumen (`volume-probe.py`).

**Abschluss von #1 (2026-12-22):**

| Punkt | Beleg |
|---|---|
| Tasten am Hörer, alle 7 Stufen | Mitschnitt beim Wählen, 12:00 |
| Bildschirm am Ohr aus, beim Wegnehmen an | Mitschnitt, zweimal; dazu das Gespräch vom 21.12. |
| Tasten auf Lautsprecher, kein Echo, Auflegen durch die Gegenseite am Ohr | Urteil des Nutzers ([…]), **ohne Mitschnitt** |

Die beiden mitgeschriebenen Anrufe wurden nicht angenommen. Taucht bei den Punkten der letzten Zeile doch etwas auf, zuerst mit
`call-watch.py` mitschreiben.

**Prüfen mit echtem Gespräch:** `tools/probes/call-watch.py` (Repo `oriole-modem`) auf dem Handy als normaler Benutzer starten, dann telefonieren. Es
hört nur mit, wählt nie, speichert keine Rufnummern und nennt am Ende, was gesehen wurde.

## Offen

- Vor der ersten Meldung des Modems gilt 16 kHz. Android wartet stattdessen mit der Abstimmung.
- Lautstärketaste beim Klingeln stellt seit Modem r9 den Klingelton ab; mit echtem Anruf noch nicht geprüft.
