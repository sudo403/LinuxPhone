# Lautsprecher zu leise: zwei Ursachen, behoben (E.2)

Stand 2026-12-17, Gerät r58 + `klang-google-oriole` r0, Kernel r313 unverändert. Anlass: Der Nutzer fand den Lautsprecher allgemein sehr leise.

## Ursachen

1. **Die Klangabstimmung fehlte.** Androids Lautsprecher klingt über „Waves MaxxAudio“, ein Modul in der AoC-Firmware (Block 16
   `ABLOCK_SPEAKER`, Komponente 2 `ASP_ID_WAVES`). Es hebt leise Stellen, Bässe und Höhen an und begrenzt Spitzen. Ohne
   Koeffizienten tut es nichts. Unter Android schickt sie `audio_waves_aoc.so`, bei uns tat das niemand.
2. **Der rechte Kanal fehlte.** Beide Verstärker spielten den linken. Android gibt dem unteren den rechten (`R ASPRX1 Slot Position` 1),
   der Mainline-Treiber kennt diese Einstellung nicht. Zudem stand `TDM_0_RX Format` auf S16_LE: Die Verstärker rechneten mit
   16 Bit breiten Plätzen, der AoC sendet 32 Bit breite. Ein Ton nur rechts war nicht zu hören (−100 dB).

## Messung

Mit dem Mikrofon des Handys, gleiche Stelle, auf 0,1 dB wiederholbar (`tools/audio/pegel-messen.sh`).

| Signal | vorher | nachher |
|---|---|---|
| Rauschen −36 dBFS, A-bewertet | −47,9 | −40,7 (+7,2 dB) |
| Rauschen −26 dBFS | −37,9 | −32,5 (+5,4 dB) |
| Rauschen −18 dBFS | −29,9 | −28,3 (+1,6 dB) |
| davon 100–300 Hz bei −26 dBFS | −65,9 | −53,9 (+12 dB) |
| Sprache, normal / voll ausgesteuert | −39,8 / −33,8 | −34,1 / −30,5 (+5,7 / +3,3 dB) |
| Gitarre, normal / voll ausgesteuert | −39,6 / −37,0 | −33,1 / −32,2 (+6,5 / +4,8 dB) |
| Ton nur rechts (1400 Hz) | −100 | −51 |

Nach Kaltstart und nach deep (ein voller Zyklus; ein zweiter Versuch brach wegen eines Weckereignisses ab) dieselben Werte.

## So macht es Android (REA 2026-12-17)

- `audio_waves_aoc.so` (Plattform-Konfiguration `Sink=SPK:1`, also Instanz 1) lädt `libmahalcontroller.so` mit `waves_preset.mps` und
  `waves_config.ini`. Folge je Lautsprecher-Start: `ma_wait_for_flush`, `ma_on_dsp_wakeup`, `ma_set_data` (6 Bypass, 0 Lautstärke als
  double, 1 Drehung, 0x100 {Ausgabegerät, Audiomodus}), `ma_flush`. Die Bibliothek rechnet und ruft mit 11184 Byte zurück.
- Senden (`aoc_tuning_set_get_bulk_data`): Daten auf 0x4000 aufgefüllt nach `/dev/acd-audio_bulk_tx`, dann
  `CMD_AUDIO_OUTPUT_SET_GET_PARAM_BULK` (0x00d5, 26 Byte) nach `/dev/acd-audio_output_tuning`, Status bei Byte 6.
- Der AoC meldet als Fassung 3.3.1213280 vom 28.05.2021, dieselbe wie die Bibliothek.
- Die Koeffizienten hängen ab von Lautstärke, Drehung (0 = 180, 90 und 270 verschieden) und Betriebsart: Lautsprecher mit Modus 0/1 =
  Musik, Gespräch und Hörer = „Speaker Safe“.
- **Der AoC vergisst sie beim Schließen des Kanals.** Im Leerlauf gesendet gelten sie für die nächste Wiedergabe.

## Umsetzung

- `tools/audio/waves/waves.c`: lässt Waves' eigene Bibliothek in einer 8 MB großen bionic-Umgebung rechnen (ohne Rechte, ohne Geräte).
- `tools/audio/waves/oriole-klang` (Dienst `oriole-klang`): merkt per inotify, wenn PCM 0 (PulseAudio) oder PCM 4 (Gespräch) geöffnet
  wird, und sendet. Folgt dem Lautstärkeregler von PulseAudio.
- `oriole-audio` (Gerät r58): `TDM_0_RX` S32_LE/Four, unten `ASPRX2`, DRE an wie Android (Pegel unverändert).
- Paketquellen: `scripts/export-klang.sh <Androids /vendor>`. Das Paket enthält Googles und Waves' Dateien und bleibt privat.
- **Zurück:** `systemctl disable --now oriole-klang` (ohne Abstimmung); ganz zurück mit Gerät r57 (`~/kt/r57`).

## Offen

- **Gespräch am Lautsprecher:** Die Gesprächsabstimmung wird jetzt gesendet, mit einem echten Anruf ist sie nicht geprüft. Den größeren
  Anteil bringt das [Sprachmodul](../telefonie/2026-12-17-gespraechslautstaerke.md). Befund am
  Verstärker: Der DSP mittelt seine beiden Eingänge. Liegt die Sprache nur in Slot 0, kostet das 6 dB, bei Android ebenso. Reicht die
  Lautstärke nicht, bringt `R DSP RX2 Source = ASPRX1` diese 6 dB (Abweichung von Android).
- **Die Messung ist nur innerhalb desselben Starts vergleichbar:** Am selben Platz maß Kernel r314 nach drei Starts −28,6, −28,6 und −22,9 dB (A, −26 dBFS), r316
  bis r318 lagen zwischen −25,9 und −21,6. Die Schwankung gab es also schon vorher, ihre Ursache ist offen. Unterschiede unter etwa 7 dB zwischen zwei
  Starts nicht als Wirkung einer Änderung werten.

## Nachtrag 2026-12-17 nachmittags: Drehung und Stromgrenze

- **Drehung:** `oriole-klang` (Klang r2) liest die Bildschirmdrehung aus `wl_output.geometry` der laufenden Oberfläche und gibt sie wie Androids
  AudioService weiter. Gemessen mit je einem Verstärker und einem Ton nur links bzw. rechts: Bei 270 tauschen die Koeffizienten die
  Kanäle, bei 0, 90 und 180 nicht. `wl_output.transform` 90 (linke Kante oben) ist Androids `ROTATION_270`. Umschalten mit einem virtuellen KWin
  geprüft, am Handy in der Hand noch nicht. Die Gesprächsabstimmung hängt nicht von der Drehung ab.
- **Boost-Spitzenstrom, Platzwahl, 24 Bit:** Regler „Boost Peak Current Limit“ und „ASPRX1/2 Slot Position“ wie in Googles Treiber (Kernel
  r316). `oriole-audio` setzt 1,70 A oben und 1,90 A unten, im Gespräch gelten 3,50 A. r316 und r317 verloren den Wert bei jedem Aufwachen des
  Verstärkers (`cs35l41_init_boost()` im Runtime-Resume), behoben in r318.
- **Messfallen:** `aplay -D hw:0,0` spielt über den AoC nicht hörbar, immer `paplay` benutzen. Das Lesen aller Register eines Verstärkers über
  `/sys/kernel/debug/regmap/spi3.*/registers` bringt seinen DSP durcheinander („Failed to set mailbox cmd 2“), danach bleibt er bis zum Neuladen
  stumm. Die Aufnahme ist Stereo aus zwei verschiedenen Mikrofonen (links unten, rechts hinten), beim Vergleich beide Kanäle ansehen.
