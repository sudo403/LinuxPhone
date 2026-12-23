# Mikrofon (E.2b) – Stand und Plan

Stand 2026-12-15 15:35. Ziel: Aufnahme über die eingebauten Mikrofone wie Android (Pegel, Aufbereitung im AoC-DSP),
nutzbar für Programme über PulseAudio.

## Befunde
- **Rohaufnahme läuft:** Route `EP1 TX Mixer INTERNAL_MIC_TX = 1` (Androids Pfad `audio-recordC`, `mixer_paths.xml`),
  dann PCM 8 (EP1 capture, S16/S24/S32, 1–4 Kanäle, 8–96 kHz) – ohne Route scheitert das Öffnen mit EINVAL.
  Sprachprobe (48 kHz, mono, 16 bit): Grundrauschen RMS ≈ 7, Sprache bis RMS 235/Spitze 971 (≈ −30 dBFS), ≈ 30 dB Abstand;
  vom Nutzer über den Lautsprecher (20-fach verstärkt, über PulseAudio) gehört. Voreinstellung der Karte:
  `BUILDIN MIC ID CAPTURE LIST` = 0,-1,-1,-1, `Audio Capture Mic Source` = Builtin_MIC, `MIC Record Soft Gain (dB)` = 0.
- **Mikrofon-Versorgung:** L20M_DMICS ist always-on (Android-DT ebenso), die Treibermeldung „unsupported dmic power list,
  err = -22“ ist harmlos (Android-DT hat für gs101 auch keine `dmic_power_list`).
- **Androids Konfiguration** (Stock-Vendor `etc/audio_platform_configuration.xml`, `mixer_paths.xml`): Normale Aufnahme
  `UC_AUDIO_RECORD` = PCM 8, Perioden 20 ms × 4. Eingangsfälle mit Tuning-IDs: Handy-Mikrofon 62/63/64 (1/2/3 Mikrofone),
  Camcorder 70–75; Mikrofone builtin_mic_1 (unten), builtin_mic_2 (hinten), builtin_mic_3 (oben).
- **HAL** (`audio.platform.aoc.so`, Ghidra-Dekompilat auf zweitrechner `/mnt/daten/pixel6/rea-mic/aus/`):
  `get_capture_cfg`/`get_single_capture_cfg` sammeln je Eingangsgerät eine Backend-Konfiguration; die Aufbereitung
  schickt `aoc_send_tuning` über **`/dev/acd-audio_input_tuning`** (Daten aus `/vendor/etc/aoc/` – `recording.gatf`,
  `HANDSET.dat`, `HANDSFREE.dat`, `HEADSET.dat`, `BLUETOOTH.dat`, `mcps.dat`; `AocTuning::loadTuningFile`,
  `generateCaptureSubmode`, `searchTuningData`). Die Mikrofon-ID-Liste setzt der HAL nicht selbst.
- **Nebenbefund Ton nach dem Start:** `oriole-audio` prüfte `…/19000000.aoc/firmware` unmittelbar nach `modprobe`,
  der AoC-Treiber war 50 ms später fertig → Firmware nie geladen, keine Karte, PulseAudio ohne Ausgang. Direkte
  Wiedergabe über `hw:0,0` erreicht den Lautsprecher nicht, nur über PulseAudio (wie in E.2).

## Plan
1. **Gerät r49:** `oriole-audio` wartet bis 10 s auf den AoC-Treiber; Mikrofon-Quelle in PulseAudio auf PCM 8.
2. **Route nur während der Aufnahme** (wie die Wiedergabe ab r217): prüfen, ob `EP1 TX Mixer INTERNAL_MIC_TX` sofort
   bindet und Strom kostet; falls ja, im Treiber erst beim Start des Aufnahme-Streams binden.
3. **REA Tuning:** Format von `recording.gatf`/`*.dat`, Schlüssel (`generateTuningKey`, Submode Aufnahme), Kopf und
   Ablauf auf `/dev/acd-audio_input_tuning`; danach ein Dienst, der beim Aufnahmestart Androids Tuning 62 sendet.
4. Abnahme: Pegel und Klang gegen eine Android-Aufnahme (gleiche Stelle, gleicher Abstand).

## Nachtrag 15:45 – Schritte 1/2 erledigt (Gerät r49), Tuning-Weg im HAL
- **Gerät r49** (pmaports-Patch 0266): `oriole-audio` wartet bis 10 s auf `…/19000000.aoc/firmware`, setzt
  `EP1 TX Mixer INTERNAL_MIC_TX = 1`; PulseAudio-Profil `google-oriole-aoc.conf` (udev `PULSE_PROFILE_SET`):
  Sink `lautsprecher` (PCM 0), Quelle `mikrofon` (PCM 8, Standard), 48 kHz (`daemon.conf.d/90-oriole-48k.conf`).
  Neustart: Karte kommt von selbst. **Route kostet nichts:** Setzen schickt keinen AoC-Befehl (`aoc_path_put` nur
  Auswahl); beim Öffnen von PCM 8 folgen `mic_input_source`, `[input] 0x00d0`, Trigger `0x0125`, beim Schließen
  `0x00eb`, `be_shutdown INTERNAL_MIC_TX`, `0x00d1` – kein Kernel-Umbau wie bei der Wiedergabe (r217) nötig.
- **Tuning (REA `audio.platform.aoc.so`):**
  - Dateien: `/vendor/etc/aoc/recording.gatf` (Googles Format, RIFF-artig: `tunc`, `vern`, `tung`, `etag` …) für
    Aufnahme/Wiedergabe; `HANDSET/HANDSFREE/HEADSET/BLUETOOTH.dat` („FV_SAM“, Fortemedia-Sprachmodul, Telefonie).
  - `AocTuning::generateTuningKey`: Eingang (`usecase+8 == 0`, nur TX) → `0x3000000000000000 | (tuning_id & 0x3fff) << 46`
    (Ausgang 0x2…, Telefonie 0x1…); `generateCaptureSubmode` = 0. Normale Aufnahme Handy-Mikrofon: tuning_id 62.
  - `aoc_send_tuning` → `getAocTuningData(key)` → `aoc_tuning_set_bulk_offline_modules(ctrl, handle, block_ids[4], 4,
    data, len, flag)`; Block-IDs je Schnittstelle aus der Tabelle `DAT_0011e0c4` (je 0x88 Byte), für die Aufnahme laut
    Konfiguration `BE_HW_TX_INTF_0` = 134, 128, 137. Kanal: `/dev/acd-audio_input_tuning` (Ausgang
    `/dev/acd-audio_output_tuning`, Massendaten `acd-audio_input_bulk_tx/rx`).
  - Offen: `.gatf`-Blockformat (`parseSingleFile`, `searchTuningData`) und Kopf/Ablauf auf dem Tuning-Kanal
    (`init_aoc_tuning_ctrl`, `__aoc_tuning_set_bulk_data`, „control header“).

## Nachtrag 16:30 – Tuning nachgebaut, AoC lehnt ab (−1)
- **Format vollständig:** `recording.gatf` = `tunc { vern(1), tung × 7 { etag (32 B), keys (u64), data } }`; Tuning-IDs
  62/63/64 (Handy 1/2/3 Mikrofone, je 2892 B), 70–75 (Camcorder, je 43876 B). Daten von 62: Kopf (2, 2884), dann
  **Block 137** mit Komponenten 14 (96 B), 7 (2236 B), 8 (512 B) – geht genau auf.
- **Protokoll vollständig** (HAL + GPL `aoc-interface-gs101.h`): je Komponente Daten auf 0x1400 B aufgefüllt nach
  `/dev/acd-audio_input_bulk_tx` (Ring „Down 1×5120 B“), dann `CMD_AUDIO_INPUT_SET_PARAMETER_BULK` (0x00ea, 22 B:
  `CONTAINER_HDR{type 0, cntr, len 0x16}`, id, reply, block, component, tx_offset 0, tx_address 0, tx_size) nach
  `/dev/acd-audio_input_tuning`, Antwort gleiche ID, Status bei Byte 6. Werkzeug `tools/audio/oriole-mic-tuning`.
- **Ergebnis:** AoC antwortet für alle drei Komponenten mit Status **−1** und holt die Daten nie ab
  (`audio_input_bulk_tx … Rx:0`). Geprüft: ohne Stream, mit laufendem Stream, in der Lücke zwischen prepare
  (0x00e0, 0x00e9, 0x00d0) und Start (`tools/audio/aoc-prep-test.py`), `Audio DSP Mode` Ambient/Record,
  `BUILDIN MIC ID CAPTURE LIST` 0,-1,-1,-1 (Kernelvorgabe, Maske 1) bzw. -1,-1,-1,-1 (Androids `mixer_paths.xml`,
  Maske 0 → AoC wählt selbst; Aufnahme läuft weiter). Block-Liste stimmt (Tabelle `DAT_0011e0c4` wird zur Laufzeit
  aus `hw_intf` gefüllt: TX_INTF_0 = 134, 128, 137).
- **Lesende Probe** `CMD_AUDIO_INPUT_GET_PARAMETER` (0x00eb, `tools/audio/aoc-blockprobe.py`) bei laufender Aufnahme,
  Schlüssel 0: nur Block 136 (Komponenten 0, 30 – Aufnahmepegel wie im Kerneltreiber) antwortet 0; alle anderen −1,
  auch Block 139 (PDM, existiert sicher) – Schlüssel 0 ist dort ungültig, Probe also nicht eindeutig.
- **Nebenbefund:** Androids `mixer_paths.xml` setzt `BUILDIN MIC ID CAPTURE LIST` auf -1,-1,-1,-1; unser Treiber
  startet mit 0,-1,-1,-1 → für Gerät r50 übernehmen (Androids Grundzustand).
- **Nächster Schritt:** herausfinden, was Block 137 anlegt – Startablauf einer Aufnahme im primären HAL
  (Plattform-Tabelle unter `*(adev+0x3f8)`, Basis noch unbekannt; `aoc_send_tuning` = Index 0x22) bzw. welche
  Kategorie/Backend-Konfiguration der Aufnahme-Usecase hat (Kategorie 2 = „ignore uc“).

## Nachtrag 16:55 – Ursache gefunden: kein Tuning bei Android, sondern Pfad „handset-mic“ + Pegel nach dem Start
- **Android schickt bei einer normalen Aufnahme kein Tuning:** Plattform-Tabelle im primären HAL ab Versatz 0x948
  (Basis aus `set_ultrasonic_prox_detection` = Index 0x21 bei +0xa50 abgeleitet; +0x9d0/+0x9d8 = report_scenario_state/
  update_dsp_mode passen). Alle Aufrufe zugeordnet: get_capture_cfg, set_dsp_route, set_codec_route, set_route_ctrl,
  uc_latency, set_ec, uc_vol, scenario, dsp_mode, camcorder_module_load, Mikrofon-Abfragen, voice_vol, sidetone,
  ultrasonic, mic_field_dimension – **`aoc_send_tuning` (+0xa58) und Laufzeit-Tuning werden nie aufgerufen**, auch nicht
  im Maschinencode (einziger `#0xa58`-Treffer ist ein PLT-Eintrag). `common_event_handle` meldet nur AoC bereit/nicht.
  `.gatf` dient Abstimmwerkzeugen; die −1-Antworten des AoC sind damit erklärt (Block 137 nicht im normalen Weg).
- **Androids Einstellung** (`mixer_paths.xml`, Codec-Pfad des Eingabegeräts): `handset-mic` = `Mic Spatial Module Enable 1`,
  `BUILDIN MIC ID CAPTURE LIST 0,1,2,-1` (alle drei Mikrofone), `MIC DC Blocker 1`; `handset-mic-post` =
  **`MIC Record Soft Gain (dB) 22`** (speaker-mic ebenso 22, camcorder 0, unprocessed 5, voice-* 0 mit HW-Gain 130 cB).
- **Pegel wirkt nur im laufenden Stream:** vorher gesetzt kein Effekt (Spitzen 971 → 2100 nur durch drei Mikrofone/
  Raumverarbeitung), während der Aufnahme gesetzt RMS 8 → 75 (+19 dB). Grund: Aufnahmeblock 136 (Treiber
  `aoc_mic_record_gain_set`, Komponente 30, Schlüssel 16) entsteht erst mit dem Stream – daher Androids „-post“-Pfad.
- **Umsetzung:** Kernel r301 (Patch 0185): Steuerung merkt sich den Wert, nach jedem erfolgreichen Aufnahmestart sendet
  der Treiber ihn erneut. Gerät r50: `oriole-audio` setzt `handset-mic`-Werte und 22 dB.

## Nachtrag abends – r302/r51, Stereo, Messung mit dem x1; Berichtigungen
- **Berichtigung Tuning:** Bei `Mic Spatial Module Enable = 1` und laufender Aufnahme nimmt der AoC Tuning 62 an (Block 137,
  Komponenten 14/7/8, Status 0). Block 137 gehört also zur Raumverarbeitung; die −1 kamen, weil sie in den früheren
  Versuchen aus war. Damit ist die Erklärung im Nachtrag 16:55 („Block 137 nicht im normalen Weg“) falsch, und „Android
  schickt kein Tuning“ ist **nicht belegt**: gefunden wurde nur kein Aufruf im primären HAL (Dekompilat + Suche nach
  `#0xa58`); ein anderer Weg ist offen. Mit Tuning Spitze 7513 statt ~3500, für den Nutzer weiter verzerrt.
- **Stottern über PulseAudio:** MMAP-Zugriff auf den Aufnahmekanal (Treiber liefert nur über `.copy`); mit `mmap=0` laut Nutzer
  weg. Kernel r302 (Patch 0186) bietet MMAP für die Aufnahme nicht mehr an → RW, 4 × 960 Frames. Kurze Lücke am Start bleibt.
- **Kanäle:** `setup_general_input` (primärer HAL) lädt eine pcm_config mit 2 Kanälen, 48 kHz, S16. PulseAudio-Profil auf
  Stereo gestellt (nur von Hand auf dem Handy, noch nicht im Paket). Beide Kanäle sind identisch. Sprache danach Spitze 20975 (mit
  lautem Geräusch), laut Nutzer […] – Mono war also nicht (allein) die Ursache.
- **Messung** (`tools/audio/toene.py`, `klirr.py`): x1-Lautsprecher → Handy-Mikrofon: 440 Hz 1,6–2,4 %, 1 kHz 0,7 % Klirr
  (inkl. x1-Lautsprecher). Handy-Lautsprecher → x1-Mikrofon: 440 Hz 17–26 %, 1 kHz 5 %, unabhängig vom Mikrofonbetrieb, nur
  scharfe Obertöne (keine Aussetzer). Verdacht: die gehörte Verzerrung entsteht bei der Wiedergabe. Nicht bewiesen: frühere
  Proben klangen über denselben Lautsprecher gut; Gegenprobe = Aufnahme am x1 anhören.
- **Zustand:** r302 läuft nur im RAM, geflasht ist r300; im Dateisystem liegen die r302-Module. Deep-Test für r302 fehlt.

## Nachtrag 2026-12-17 – Startlücke geklärt, Kanäle
- Die Lücke am Anfang sind 79 bis 83 ms digitale Stille aus dem AoC, gleich lang bei 960er und 480er Perioden, mit und ohne PulseAudio: So lange laufen
  die Mikrofone an. Treiber und Firmware sind Googles, dieselbe Stille ist unter Android zu erwarten (dort nicht gemessen). Keine Änderung.
- Berichtigung: Die beiden Kanäle sind **nicht** gleich. Mit der Auswahl `0,1,2` liefert links das untere (0) und rechts das hintere Mikrofon (1).

## Nachtrag 16:55 (Uhr des Handys) – Mikrofon bestätigt, r302 + Gerät r52 geflasht; Lautsprecher-DSP
- **Mikrofon:** Nutzer hört die Aufnahme am x1 ab – Verzerrung kommt vom Handy-Lautsprecher, nicht von der Aufnahme. r302: deep 3/3, geflasht 16:51
  (`stock/haupt-r302/`, Rückweg `stock/haupt-r300/` + Paket r300). Gerät r52: Stereo-Profil. Offen: Startlücke (~0,1 s),
  Tuning 62 (siehe Berichtigung), Aufnahme nach einem Neustart aus einer App heraus.
- **Lautsprecher:** `L/R PCM Source` stand seit E.2 auf der Treibervorgabe ASP – Ton lief an der geladenen CSPL-Firmware vorbei. Android
  (`mixer_paths.xml`): DSP, `DSP RX2 Source` ASPRX1. A/B mit x1 (je 2×, Verstärkung 10): 1 kHz 4,9 → 1,5 %, 440 Hz 18–20 → 15–17 %
  Klirr, Pegel −3 dB. In Gerät r52 übernommen. Weitere Abweichungen: TDM_0_RX S32_LE/Four (wir S16_LE/Two), AMP PCM Gain 17 (wir
  10), Boost-Spitzenstrom 1,70/1,90 A (Steuerung fehlt im Treiber), CSPL-Kalibrierung (`CAL_R` = 0).
- WLAN-Warnungen „State of device not saved“ und „dhd_rpm_state_t blocked“ stehen seit 14.12. auf allen Kerneln im Journal (nicht r302).

## Nachtrag 20:03 – Lautsprecher mit Werkskalibrierung, eigener Abstimmung und Verstärkung 17 (r303, Gerät r54, geflasht)
- **Android (`audio_spk_35l41.so`, `cs35l41_apply_calibration_thread`):** je Verstärker `CAL_R/STATUS/CHECKSUM/AMBIENT` aus
  `/persist/audio/speaker.cal` (6 × u32; oben 5,59 Ω, unten 6,64 Ω, `amp_pcm_gain` 17) in die CSPL-Firmware, **vor** der ersten
  Wiedergabe; `CAL_SET_STATUS` 2 = übernommen, 1 = Ersatzwerte. Unten gehört die eigene Abstimmung `R-…prot.bin` (`o6_bottom_retune`);
  bis r302 liefen beide mit der oberen.
- **Handtest (x1-Mikrofon):** Klirr 440 Hz ~16 → ~2 %, 200 Hz ~4 %, 1 kHz 0,9–2,8 % bei Verstärkung 10–17; Pegel 1 kHz 10 → 17: +6,5 dB.
- **Gerät r53 scheiterte beim Start** (Umweg über den Firmware-Suchpfad): PulseAudio öffnete PCM 0 0,3 s nach dem ersten Verstärker,
  R lud noch mit dem alten Pfad, die DSPs starteten ohne Kalibrierung.
- **Lösung:** Kernel r303 (Patch 0187) `cirrus,subsystem-id = "google-oriole"` – der Mainline-Treiber fragt dann
  `cirrus/cs35l41-dsp1-spk-prot-google-oriole-{l,r}.bin` an (Firmware-Paket Audio r2: Verweise). Gerät r54: Karte trägt
  `PULSE_IGNORE=1`, bis `oriole-audio` fertig ist (Marke `/run/oriole-audio-bereit`, dann `change`-Ereignis). Verstärkung 17 nur bei
  `CAL_SET_STATUS` 2 beider Verstärker und vorhandener `subsystem-id`, sonst 10.
- **Abnahme:** RAM-Start und Start aus dem Flash „Werkskalibrierung übernommen, Verstärkung 17“; deep 3/3, danach Status 2 und
  `CAL_R_SELECTED` richtig. Abbilder `stock/haupt-r303/`, Rückweg `stock/haupt-r302/` + Paket r302. Urteil des Nutzers zur Lautstärke offen.
- **Bekannt:** `oriole-audio` von Hand neu starten, während Ton läuft → Stille-Probe bekommt das PCM nicht, Verstärkung fällt evtl. auf 10.
- **Reste gegen Android:** TDM_0_RX S32_LE/Four, Waves-Abstimmung im AoC (beides erledigt 2026-12-17: `2026-12-17-lautsprecher-waves.md`), Boost-Spitzenstrom 1,70/1,90 A.
