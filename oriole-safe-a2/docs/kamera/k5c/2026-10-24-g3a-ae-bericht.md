# libg3a.so → libgcam_ae.so: Wie Googles 3A die gcam-Belichtungsregelung aufruft

Stand 2026-10-24, statische Analyse (Ghidra 12.1.2, llvm-objdump). Ziel: Androids Belichtung der
Frontkamera (IMX355, AWB-Name „medusa“) im pmOS-Port nachbauen und `libgcam_ae.so` selbst aufrufen.

**Adressen:** „VA“ = virtuelle Adresse in der Datei (= llvm-objdump), „G“ = Ghidra-Adresse = VA + 0x100000.
Keine RTTI in libg3a → Klassennamen stammen aus Log-Texten (`"%s: %s:%d] %s: …"` mit Tag, Quelldatei,
Zeile, Funktion). **[V]** markiert Vermutungen, alles andere ist im Code belegt.

Artefakte:
- Ghidra-Projekt `/mnt/daten/pixel6/rea/projekte/g3a/g3a.gpr` (voll analysiert), Dekompilate
  `projekte/g3a/dec1 … dec13/` (Dateiname = G-Adresse).
- Hilfsskripte `/mnt/daten/pixel6/rea/skripte-g3a/`: `annot.py` (Disassembly mit Strings),
  `xrefs.py`/`funcs_ref.py` (adrp/add-Querverweise), `bigoff.py` (Zugriffe auf große Struktur-Offsets),
  `carve_gabc.py` (eingebettete gABC-Abstimmungen ausschneiden).
- Dekodierte Abstimmungen `projekte/g3a/tuning/` (`gabc_front_*.txt`, Deskriptoren `g3a_full.fds`, Schema `g3a_all.txt`).

---

## 1. Kurzfassung

1. Alle vier Importe laufen über **eine Hüllklasse** (vtable VA 0x990fe8, Objekt 0x28 Byte, ctor VA 0x644360).
   Die Hülle hängt an jeden Aufruf ein `int` aus dem eigenen Objekt (+8) an.
2. **ProcessAeStats** wird nur aus `GcamAeAdapter::GetGcamAeExposures` (VA 0x6abce0) aufgerufen, Kette:
   `DefaultABC::ExecuteAlgo` → `SceneAnalysis::Execute` → `GcamAeAdapter::Execute` → `RunGcamAlgorithm` →
   `GetGcamAeExposures` → Hülle → PLT. Nur wenn `gcam_ae_enabled` (Sitzungsentscheidung) gilt.
3. **RunFactorizeTet** wird nur aus `GcamMotionExposureFactorizer::FactorizeTet` (VA 0x6962b0) aufgerufen, das
   `GcamAeAdapter::FactorizeExposure` (Stufe „Photo motion exposure factorization“) in
   `SensitivityDistribution::DistributeSensitivity` nutzt.
4. **Statistik:** ISP-„AE stats“, Raster **64×48** (Zellen = Crop/64 × Crop/48, gerade), je Bayer-Kanal
   Summe/Anzahl/Sättigungs-Summe/Sättigungs-Anzahl als planare Ebenen; Standard **nach LSC** (vor LSC nur per
   `persist.vendor.camera.gabc.enable_pre_lsc_ae_stats`). AWB-Gains (RGGB) und CCM gehen als eigene Argumente mit.
5. **Ergebnis:** gcam liefert kurze/lange/Porträt-TET. Der **Sensor bekommt die „low/gcam“-TES** (≈ gefilterte
   kurze TET, über ein P-Regelglied angenähert), die Differenz zur hellen Darstellung wird als **drc_gain**
   (mid/low, Front-Abstimmung max. 4×) und **dark_boost_ratio** (high/mid) digital im ISP/Tonemapping ausgeglichen.
6. Belichtungszeit/Gain: TES über **ES-Tabelle (kTimeFirst)** + Bewegungs-Faktorisierung (RunFactorizeTet) +
   Flicker/Video-Stufen; Bildrate = min(max_fps, 1/(Belichtung + Overhead)), geklemmt auf den Android-Bereich
   (ohne Angabe **15–60 fps**), `frame_duration = 1e9/fps`.
7. libg3a enthält **eingebettete gABC-Abstimmungen** für die Front (`gabc_front_photozsl`,
   `placeholder_gabc_front_photopreview3p`, `gabc_front_30fps1080video`, `…timelapse`) und AWB-Abstimmungen
   `ghawb_tuning_medusa_*`. gcam selbst hat **keine** Abstimmung von libg3a – libgcam_ae wählt intern per
   `make/device/sensor_id/ux_mode/night_factor` (dort eingebettet: `google_oriole_front.binarypb`).

---

## 2. Aufrufstellen (Frage 1)

### 2.1 PLT/GOT und Hüllklasse

| Import (libgcam_ae) | GOT-Slot | PLT | einziger Aufruf (Tail-Call) | Hüllmethode (vtable-Offset) |
|---|---|---|---|---|
| `GetMotionMeteringStatsConfig` | 0x99c6d8 | 0x977d90 | VA 0x644430 `b` | VA 0x644420 (+0x10) |
| `EstimateMotion` | 0x99c6e0 | 0x977da0 | VA 0x644454 `b` | VA 0x644440 (+0x18) |
| `RunFactorizeTet` | 0x99c6e8 | 0x977db0 | VA 0x644488 `b` | VA 0x644460 (+0x20) |
| `ProcessAeStats` | 0x99c6f0 | 0x977dc0 | VA 0x644538 `bl` | VA 0x644490 (+0x28) |

vtable (Adresspunkt VA 0x990fe8): `[0]` dtor 0x644390, `[1]` deleting dtor 0x6443c0 (`delete 0x28`),
dann die vier Methoden oben. Ctor VA 0x644360 `(this, int id, bool a, bool b)`: `+0x08 = id`, `+0x10/+0x18 = 0`,
`+0x20 = a`, `+0x21 = b`. Die Hülle reicht **`id` (this+8) als `int`-Parameter** an alle vier Funktionen.

Konstruktionsstellen (ctor-Aufrufe): `TuscanyFaceUnlockABC::Init` VA 0x63fd10, unbenannte ABC VA 0x662290,
`DefaultABC::Init` VA 0x66cc2c, `GhdrABC::Init` VA 0x67558c (jeweils `id = optional<int> aus der ABC-Konfiguration,
sonst 0`, z. B. Default: `this+0x53dfb8`, gültig-Flag `+0x53dfbc`), sowie die Fabrik VA 0x695ce0 (`id = 0`) für die
Bewegungs-Faktorisierung. **[V]** `id` = Instanz-/Kamera-Kennung für den Zustandscache in libgcam_ae.

### 2.2 Indirekte Aufrufe (blr) und umgebende Funktionen

| Aufruf | Stelle (VA) | Funktion (VA / G) | Name (Beleg) |
|---|---|---|---|
| ProcessAeStats | 0x6aca40 (`ldr x8,[x8,#0x28]`) | 0x6abce0 / 0x7abce0 | `GcamAeAdapter::GetGcamAeExposures` (gcam_ae_adapter.cc, Logs „ProcessAeStats-Input/-Output“) |
| GetMotionMeteringStatsConfig | 0x6ac1b8 | dto. | nur wenn `motion_stats_crop_window`-Flag (+0x1c) gesetzt |
| EstimateMotion | 0x6ab830 (`+0x18`) | 0x6ab630 | `GcamAeAdapter::BoundedFlowMotion` |
| GetMotionMeteringStatsConfig | 0x6ab888 | dto. | |
| RunFactorizeTet | 0x696418 (`blr x9`, `+0x20`) | 0x6962b0 | `FactorizeTet`, gcam_motion_exposure_factorizer.cc („Failed to run RunFactorizeTet: %d“) |

Aufrufketten:
- **ProcessAeStats:** `DefaultABC::ExecuteAlgo` VA 0x670c20 (ebenso Tuscany 0x642540, 0x665a30, Ghdr 0x679b30)
  → `SceneAnalysis::Execute` VA 0x6bc8c0 → StatusOr-Hülle VA 0x6c6a60 („GcamAe failure.“) →
  `GcamAeAdapter::Execute` VA 0x6aa870 → `RunGcamAlgorithm` VA 0x6ab000 → `GetGcamAeExposures` VA 0x6abce0.
- **EstimateMotion:** `SceneAnalysis::Execute` (Zweig **gcam aus**, Tuning-Flag gesetzt, `core+0x1d8b4 == 0`) →
  `GcamAeAdapter::BoundedFlowMotion`. Bei gcam an misst ProcessAeStats die Bewegung selbst.
- **RunFactorizeTet:** `SensitivityDistribution::Execute` VA 0x6e7be0 → `DistributeSensitivity` VA 0x6ea040 →
  `GcamAeAdapter::FactorizeExposure` VA 0x6ad070 → (vcall 0x6ad700 auf `adapter+0x10`) Verteiler VA 0x695ec0
  (vtable 0x991220) → `GcamMotionExposureFactorizer::FactorizeTet` VA 0x6962b0 (vtable 0x991240) → Hülle.
  Der Verteiler wählt `StandaloneMotionExposureFactorizer` (VA 0x696ff0, nutzt
  `google_3a::motion_metering::FactorizeMotionTet`, nicht libgcam_ae), wenn `core+0x2cf56 && in.long_ef_enable`,
  sonst die gcam-Variante.

GcamAeAdapter (ctor VA 0x6aa2a0, Log „vendor = %s, device = %s“, „session_type = %d, gcam_ae_type = %d“):
`+0x00 session_type`, `+0x04 gcam_ae_type`, `+0x08` gcam-Hülle, `+0x10` Faktorisierer, `+0x50/+0x68` std::string
make/device, `+0x80…0x88` EF-Schalter (Property-Override), `+0x98…` motion_stats_crop_window, `+0xcc…+0x100`
letzte ProcessAeStatsOutput, `+0x104…+0x177` MotionMeteringStatsConfigResult, `+0x178` Ergebnisblock.

---

## 3. Argumente von ProcessAeStats (Frage 2)

Signatur (aus dem Symbol): `ProcessAeStats(const SensorInfo&, float×9, long, const float*, const float*,
const HalWeightedNormalizedRect*, int, const HalFaceInfo*, int, HalUxMode, int, const HalAeStats*, bool,
const MotionMeteringStatsConfigResult*, const MotionMeteringStatsData*, const SegmentationMask*, ProcessAeStatsOutput*)`.

Die Hülle VA 0x644490 liest alles aus einem Eingabeblock `in` (in `GetGcamAeExposures` auf dem Stack gebaut):

| # | Parameter | Quelle in libg3a | Beleg / Anmerkung |
|---|---|---|---|
| 1 | `SensorInfo&` | `in+0x00` → Aufbau VA 0x696660 (s. 3.1) | |
| 2 | float f1 | `in+0x08` = s0 von `Execute` = **mid-TES** der letzten Sensitivitätsanpassung (`*(float*)(sensitivity_adjustment_mid_result+4)`) | Aufruf in SceneAnalysis G 0x7bc8c0 Z.1584; **[V]** libgcam_ae-Feld `viewfinder_display_tet` (String vorhanden) |
| 3 | float f2 | `in+0x0c` = **konstant 24.0** (0x41c00000) | **[V]** z. B. `frame_readout_time_ms` (String „Inputs: sensor_id=%d, frame_readout_time_ms=…“) |
| 4 | float f3 | `max_hdr_ratio_override` = `core+0x1d9d4` (live_hdr_info[0], ohne Vendor-Tag **0**); wenn `core+0x2ca53` gesetzt: Produkt zweier NBV-Tabellen aus der Abstimmung | Log „ProcessAeStats-Input, max_hdr_ratio_override …“, „nbv: … max_hdr_ratio_override“ |
| 5 | float f4 | `manual_short_tet` = live_hdr_info[1] (ohne Tag 0) | gespeichert ×min_AG, übergeben ÷min_AG |
| 6 | float f5 | `manual_long_tet` = live_hdr_info[2] (ohne Tag 0) | dto. |
| 7 | float f6 | live_hdr_info[5] (`core+0x1d9e8`÷min_AG, ohne Tag 0) | **[V]** manual_portrait_tet |
| 8 | float f7 | `night_factor` = live_hdr_info[3] (`core+0x1d9e0`, **ohne Tag −1.0**) | Defaults VA 0x26e00 = (0,0,0,−1) |
| 9 | float f8 | Belichtungszeit des Statistik-Frames [ms] = `bayer_input+0x3c` (float ns)·1000/1e9 | |
| 10 | float f9 | Gain des Statistik-Frames = `(bayer_input+0x40)·(+0x44)·(+0x48) / min_analog_gain` | **[V]** analog·digital·ISP-Gain; libgcam_ae-String „gain_applied_so_far“ |
| 11 | long | `core+0x2c840`, falls gültig (`+0x2c848`), sonst 0 | **[V]** Sensor-Zeitstempel ns (libgcam_ae: „Motion trace … timestamp ns“) |
| 12 | `const float*` | `core+0x1d93c`: **4 WB-Gains** des Frames (FrameSynchronizedInputs, Standard 1,1,1,1) | libgcam_ae: „wb_gains_in_rggb_order[%d]“ |
| 13 | `const float*` | `core+0x1d918`: **3×3-CCM** (Standard Einheitsmatrix, VA 0x7eb34) | Parser VA 0x5c71c8 |
| 14/15 | Rechtecke, Anzahl | Vektor aus `PopulateRoiInformation` → `GetMeteringRoi` VA 0x6966c0 | 20 Byte je Eintrag, s. 3.3 |
| 16/17 | Gesichter, Anzahl | `SetFaceRoi` VA 0x6af6c0 | 20 Byte, max. 10, s. 3.3 |
| 18 | `HalUxMode` | `GetHalUxMode` VA 0x696870, s. 3.4 | |
| 19 | int | Hülle `this+8` (`id`) | s. 2.1 |
| 20 | `HalAeStats*` | Aufbau VA 0x6af5f0 aus dem Bayer-Statistikobjekt (`*(bayer_input+0x98)`) | s. 3.2 |
| 21 | bool | `motion_metering_enable` (Adapter +0x86, Property-Override +0x87/+0x88) | Log „ReadEfPropertyOverride …“ |
| 22 | `MotionMeteringStatsConfigResult*` | Adapter `+0x104` (0x74 Byte), kopiert aus `core+0x5008`-Bewegungsstatistik (VA 0x6af5e0, max. 19 Einträge), wenn `core+0x1d058` | |
| 23 | `MotionMeteringStatsData*` | 16 Byte `{core+0x5008, roi_geändert ? NULL : *(core+0x1d008)}` (VA 0x696910) | **[V]** aktuelle/vorige Bewegungsstatistik |
| 24 | `SegmentationMask*` | Block aus VA 0x696930 (Masken bei `core+0x1c10/0x1c88/0x1d00`), nur wenn gültig (Byte +0x10), sonst NULL | |
| 25 | `ProcessAeStatsOutput*` | Stack-Puffer, danach Kopie nach Adapter `+0xcc` | s. 4.1 |

`bayer_input` = Datenobjekt Nr. 0x13 des Algorithmus-Datenspeichers (`FUN_7359a0(store,0x13)`): `+0x00` frame_id
(muss > `core+0x1db14` „process_delay“ sein, sonst „bayer input is invalid“), `+0x3c` Belichtung ns, `+0x40…+0x48`
Gains, `+0x98` Zeiger auf die Bayer-Statistik.

### 3.1 SensorInfo (VA 0x696660, 0x24 Byte)

| Offset | Inhalt | Quelle |
|---|---|---|
| +0x00 | `const char* make` | `android::base::GetProperty("ro.product.vendor.manufacturer", "Google")` |
| +0x08 | `const char* device` | `GetProperty("ro.hardware", "coral")` → auf dem Pixel 6 „oriole“ |
| +0x10 | `int sensor_id` | `core+0x1da08` = Sitzungskonfiguration `+0x2f0` (ae_engine VA 0x35992c) |
| +0x14 | float | `max_analog_gain / min_analog_gain` (`core+0x1dccc / core+0x1dcc8`) |
| +0x18 | float | konstant **−1.0** |
| +0x1c | float | `min_analog_gain · core+0x1dc50` (Sitzungskonfiguration `+0x2f4`; **[V]** ISO bei 1×/Basis-ISO) |
| +0x20 | float | **f-Zahl** `core+0x1dc4c` (Sitzung `+0x198`, Standard 1.73; Log „focal_number = “) |

Die Grenzwerte stammen aus `ae_input_parser_lyric.cc` VA 0x5ca380 und sind belegt durch das Log in
`ConfigureAePriority` (VA 0x6b1338: „sensor_limit: min … max … min_total_gain … max_total_gain“):
`core+0x1dcb8/c0` = min/max Belichtung ns, `core+0x1dcc8/cc` = **min/max analog gain**, `core+0x1dcd0/d4` =
min/max digital gain. **Alle TETs an/von gcam sind durch `min_analog_gain` normiert** (ein- ÷, aus ×). Für den
IMX355 mit min. Analog-Gain 1.0 spielt das keine Rolle.

libgcam_ae selbst (nur nachgeschlagen): „ERROR: Failed to get AE tuning for camera, make '%s', device '%s',
sensor_id %d, ux_mode %s, night_factor %.2f“, eingebettet `google_oriole_front.binarypb` → die gcam-Abstimmung
wird über **make/device/sensor_id/ux_mode/night_factor** gewählt. Für einen eigenen Aufruf müssen also „Google“,
„oriole“ und die richtige `sensor_id` der Front übergeben werden (Wert offen, s. 7).

### 3.2 HalAeStats und Hardware-Statistik (VA 0x6af5f0)

Quelle: Bayer-Statistikobjekt `src`. Auswahl des Puffers: `src[6] != 0` → Zeiger `src+0x40` (**vor LSC**), sonst
`src+0x48` (**nach LSC**). Gültigkeit (VA 0x6b0a50): `src[6]==0xff` ungültig; `src[6]==1` → gültig, wenn
`src+0x40 != 0` und `src[0]`; sonst `src+0x48 != 0` und `src[5]`. Vor-LSC nur mit
`persist.vendor.camera.gabc.enable_pre_lsc_ae_stats` (Sitzungsparser VA 0x6d6940, Log „Pre-LSC AE stats status“).
Debug-Proto bestätigt: `GcamAeStatsType {PRE_LSC_STATS, POST_LSC_STATS}`.

| HalAeStats-Offset | Inhalt |
|---|---|
| +0x00 uint32 | `max(src+0x1c, +0x20, +0x24, +0x28)` – **[V]** `white_level_for_stats` (= größte Sättigungsschwelle der 4 Kanäle; libgcam_ae prüft „white_level_for_stats must be > 0“) |
| +0x04 8 Byte | `src+0x08` – **[V]** Rastergröße (64, 48) oder Zellgröße |
| +0x10 … +0x88 | **16 Zeiger** in den Puffer: `+0x0000, +0x3000, +0x6000, +0x9000` (4× int32-Ebenen), `+0xC000, +0xD800, +0xF000, +0x10800` (4× uint16), `+0x12000, +0x1B000, +0x15000, +0x18000` (4× int32, man beachte die Vertauschung), `+0x1E000, +0x1F800, +0x21000, +0x22800` (4× uint16) |

Raster (Ausgabeparser VA 0x5d1c40, Log „AE stats config as Image[…], Cell[…], Grid[…], XY[…], dark=1,
saturation=32767“): **Grid 64×48** (Konstante VA 0x28448), Bildbereich = Crop/„ISPFE raw input“, Zellgröße =
`(w/64)&~1 × (h/48)&~1`, bei kleinem Crop (< 384×288) Raster = Crop/6. 0x3000 Byte = 3072 Zellen × 4 Byte,
0x1800 = 3072 × 2 Byte → passt exakt zu 64×48.

Kanalbedeutung aus dem Debug-Proto `gabc_full_debug_data.ChannelRowStats`/`SpatialStats`: je Kanal
`r/gr/gb/b_sum`, `…_count`, `…_sat_sum`, `…_sat_count` (+ dark_count, wird **nicht** übergeben) und
Offsets in der Reihenfolge **r, b, gr, gb**. Damit: Ebenen 1–4 Summen, 5–8 Pixelzahlen, 9–12 Summen gesättigter
Pixel, 13–16 Anzahl gesättigter Pixel. **[V]** exakte Kanalzuordnung je Zeiger (RGGB vs. R-B-Gr-Gb) offen.
Statistik liegt im **Bayer-Bereich je Kanal, ohne WB** – WB-Gains und CCM werden separat übergeben **[V]**.
Bittiefe steht im Proto-Feld `SpatialStats.bit_depth` (Wert nicht statisch ermittelt).

### 3.3 Messrechtecke und Gesichter

- `HalWeightedNormalizedRect` (20 Byte) = `{x0, x1, y0, y1, weight}` normiert (Log „Metering ROI[%d]: (x0,y0),
  (x1,y1), weight“). `GetMeteringRoi` VA 0x6966c0: wenn Touch-/Mess-ROI gültig (`core+0x4f60`), dieses ROI mit
  Gewicht aus der Konfiguration; **immer** zusätzlich das Vollbild `{0,1,0,1}` mit Gewicht 1.0 (VA 0x278c0).
- `HalFaceInfo` (20 Byte) = `{pos_x, pos_y, size, familiarity(uint32), …}` (Log „GCAMFaceRoi: pos_x, pos_y, size,
  familiarity“): Mittelpunkt normiert, `size = ((w·cw)+(h·ch))/2 / max(cw,ch)` relativ zum Crop, Gesichter außerhalb
  des Crops verworfen, max. 10. Zweite Liste („Gcam skin area faces“) geht nicht an ProcessAeStats.

### 3.4 UX-Modus (VA 0x696870)

`ux = f(mode=core+0x1d8b8, a = (core+0x1d9d1 == 0), p11 = core+0x2cf5b, b, tuning_flag)`:
- `a` gesetzt → `b ? 1 : 5` (`b` = Byte aus SceneAnalysis, `param_1+0x174`, bzw. bei FactorizeTet `in+0x22`).
- sonst: P11 → 7; Tuning-Flag → 1; `mode` 1→1, 3→3, 5→4, 0x16/0x17→5, 0x1a→4, 0x1b→1, sonst 0.

Die Namen der `HalUxMode`-Werte stehen in libgcam_ae (anderer Agent). **[V]** Vorschau läuft mit 1 oder 5.

### 3.5 Wann gcam überhaupt rechnet

`gcam_ae_enabled_status` (`core+0x1d9c8`, VA 0x6c89d0, Log „AeInputParserLyric: gcam_ae_enabled_status = {},
reason = {}“): Overrides über Sitzungs-Flags (Gründe 9/2) bzw. Per-Frame-Wert (3); `scenario_mode == 6` → aus (4);
sonst **an, wenn `operation_mode == 1`** (Stream-Modus 0/1 = Foto) und Sitzung `+0x2ec ∈ {0,6}` (7; mit `+0x375`
gilt `!+0x374`, 5); sonst aus (8). `operation_mode` hängt nur am StreamMode, nicht an 1P/3P
(VA 0x5ca1c0, Log „scenario_mode … is_camera_app_1p … operation_mode … sensor_mode … hdr_mode“).
→ **[V]** In der Foto-Vorschau läuft gcam auch für Dritt-Apps, in Video-Streams nicht. Ist gcam aus, regelt gABC
rein über Luma-Ziele (BV-Tabellen, s. 6).

Außerdem kann ProcessAeStats pro Frame übersprungen werden: Bei unverändertem `brightness_bias`/
`people_brightness_bias`, letztem Rückgabewert 0 und Skip-Flag wird die vorige Ausgabe (Adapter +0xcc)
wiederverwendet (G 0x7abce0 Z.370; SceneAnalysis-String „GcamAeSkpped - Previous tet“).

---

## 4. Was mit dem Ergebnis passiert (Frage 3)

### 4.1 ProcessAeStatsOutput → interne Struktur (VA 0x6aff80, 0x6b0010, 0x6afb30)

Belegt durch die Registerbelegung des Logs „ProcessAeStats-Output“ (VA 0x6acc7c…0x6acd2c):

| out[i] (float) | Bedeutung (Log-Name) |
|---|---|
| 0 | short_exposure (kurze TET) – auch als „post-LTM-gain“-TET weitergereicht |
| 1 | long_exposure |
| 2 | final portrait tet |
| 3 | ideal_short_exposure |
| 4 | ideal_long_exposure |
| 5 | ideal portrait tet |
| 6 | predicted_brightness |
| 7 | log_scene_brightness |
| 8 | pure_fraction_of_pixels |
| 9 | weighted_fraction_of_pixels |
| 10 | motion_magnitude_pixels |
| 11 | metering_interval_ms |
| 12 | filtered_motion_speed_pixels_per_ms |
| 13 | safe_underexposure |

`GetGcamAeExposures` liefert in Adapter `+0x178`: `[1]=short`, `[2]=long` (Sonderfall „P11“: Kappe
`330·1000/min_fps`), `[3]=final portrait`, `[4]=out[0]`. Die StatusOr-Hülle VA 0x6c6a60 multipliziert alle vier
mit `min_analog_gain` → SceneAnalysis `gcam_result+0x14…+0x20` (short, long, portrait, post_ltm).
Fehler: „gcam AE failed with return code = %d“.

### 4.2 TET-Kette in SceneAnalysis::Execute (VA 0x6bc8c0)

Die Kette ist im Debug-Enum `TetAdjustReason` benannt (FINAL_TET, TEMPORAL_FILTERING, LONG_TET_CAPPING,
AF_LUMA_CAP, DISPLAY_FEEDBACK_COMPENSATION, LIVE_HDR, FLICKER_COMPENSATION, CAPTURE_TET_FILTERING) und wird
über `FUN_7c0cd0(debug, {reason, short, long, portrait})` mitprotokolliert:

1. **FINAL_TET** – gcam-Ergebnis.
2. **DISPLAY_FEEDBACK_COMPENSATION** (Bedingung: Flag aus VA 0x6c6b70 und `core+0x1da1c == 0`; **[V]**
   konvergiert/ohne Sperre): kurze TET aus Display-Helligkeit angepasst (VA 0x6c5430).
3. **LONG_TET_CAPPING** – alle TETs auf `max_long_tes` (Abstimmung bzw. `core+0x2cd9c`) gekappt, Porträt
   proportional (Log „Capping short, long, tf_portrait TETs“).
4. **TEMPORAL_FILTERING** – zwei Varianten:
   - `GcamAETemporalFilter` (VA 0x6c2d60 → `FaceAwareFilter` VA 0x6c4000), wenn `core+0x2cf50` und (Live-HDR
     oder Modus ∈ {2,5,10,11,12}): **EMA im log2-Raum**, getrennt für Short/Long/Portrait/PostLtmGain.
     `neu = 2^(log2(alt) + α·Δ)`, Δ = log2(Ziel)−log2(alt). Standardparameter (ohne Abstimmung, VA 0x126c50…):
     α base 0.1, stealth 0.03 (konvergiert), lock 0.002, travel 0.1; **warmup α=0.35 für die ersten 15 Frames**;
     „urgent“ bei Δ < −0.2 EV (nach 2 Frames), linear bis α=0.35 bei −0.8 EV; Totzone betreten |Δ|<0.05,
     verlassen |Δ|>0.12, Richtungswechsel → Totzone; Lux-Änderung > 0.15 → base.
   - sonst `SceneAnalysisUtils` (VA 0x6c7f00): **lineares Mischen** `(1−α)·alt + α·neu` mit
     α = `GetTetSpeedAdjust` (VA 0x6c7990, Grenzen aus `tet_speed_adjustment`: Front lowest_speed 0.3,
     tet_diff 0.05–0.15, luma_diff 0.06–0.12, gyro 0.1–0.5) × `CalculateTemporalFilterSpeedFactor` (VA 0x6c6730,
     Rampe über `max(neu/alt, alt/neu)` zwischen `1.03^n_min` und `1.03^n_max`); Halten innerhalb ±Toleranz.
5. **LIVE_HDR** (wenn Live-HDR aktiv, VA 0x6c81d0).
6. **AF_LUMA_CAP** – Kappe durch AF-Wunschbelichtung („desired_exposure_time: {} filtered: {}“).

Ergebnis: `tf_short/tf_long/tf_portrait/tf_post_ltm`. Daraus berechnet gABC `gcam_under_exposure
(gcam_gain·drc_gain)` (VA 0x6c8100, min(…, Kappe) ≥ 1) und `gcam_target` (VA 0x6c83c0) – Log
„short_tes … gcam_tes … tf_short_tes … gcam_under_exposure … gcam_target … converged“. **[V]** Die gcam-TETs werden
so in ein Luma-Ziel übersetzt, das die normale gABC-Konvergenz anfährt.

### 4.3 Konvergenz pro Bild (PhotoSensitivityAdjust::SensitivityAdjust, VA 0x6dbef0)

Luma-basierter P-Regler je „exposure_sensitivity_type“ (low/mid/high/gcam): Fehler `x = target_luma/luma`
(Luma ≥ 1), konvergiert wenn `|x−1| < tolerance·ratio`; Schritt `x^(kp·speed)` mit Verzögerungs-Kompensation
(`kp_base_frame_delay` = 3 Frames, Wurzel `x^(1/delay)` über die TES-Historie), Mindestschritt ±2 % (0.98/1.02),
Gewichtung der Historie `es_weight = [1,0,0,0]`, Flicker-Kappe setzt „converged“. Abstimmung Front:
`kp_gain` **0.7** (photozsl) / **0.43** (photopreview3p) / 0.5 (Video), `tolerance` 0.03, `initial_es` 16.6,
`speed_control_tuning` photozsl: bright_region {0.15, 0.8, target 2.5}, expected_converge_frame 3,
max_expected_speed_adjust 2; dark_region {0.4, 0.8, target 0}, 3 Frames. 3P-Vorschau: bright {0.35, 0.8, 1},
25 Frames; dark {0.4, 0.8, 1}, 150 Frames, max 1.5; steady_converge {0.45, kp-Faktor 0.15, Speed 2} (photozsl
{0.1, 1, 1}).
Log: „exposure_sensitivity: %f, luma, target_luma, error, curr_error, converged … final speed“.

### 4.4 Welche TES an den Sensor geht, was an den ISP

`SensitivityDistribution::Execute` VA 0x6e7be0 bekommt die Ergebnisse gcam (0xd), low (0xa), mid (0xb),
high (0xc). Bei `hdr_mode == 0` (Front ist kein HDR-Sensor) wird die **gcam-/low-TES verteilt**
(Zweig `puVar23 = puVar34`); der Testpfad belegt das Verhältnis: „Manual AE test control: **low and gcam tes**: %f,
mid tes, high tes“ mit `mid = low·drc_gain`, `high = mid·dark_boost`, `drc_gain = mid/low` (`+0x70`),
`dark_boost_ratio = high/mid` (`+0x80`).

- **Sensor:** low/gcam-TES → Belichtungszeit + Gain (4.5).
- **ISP/Tonemapping:** `drc_gain` (Kappe aus `max_dynamic_range_compression`, Front **4.0** für alle BV, plus
  thermische Kappe) und `dark_boost_ratio` als digitale Verstärkungen, ausgegeben in `RunAlgoOutput` VA 0x64c870
  (Log „ultrahdr_enable status: %d, drc_gain: %f, dark_boost_ratio: %f, is_camera_app_1p“) und im Debug-Proto
  `ExposureResult {low/mid/high exposure_time/gain/sensitivity, post_stats_gain, ife_ccm_gain, drc_gain,
  dark_boost_ratio}`. Kurze/lange/Porträt/Post-LTM-TET gehen außerdem als „live_hdr_info“ (final_short/long/
  portrait/post_ltm_gain_tet, max_hdrplus_long_short_ratio) an die Kamera-App. **[V]** Der LTM-Übersetzer in
  liblyric_hwl liest drc_gain/dark_boost; der genaue Lyric-Metadatenschlüssel ist hier nicht verfolgt.

### 4.5 TES → Belichtungszeit/Gain (DistributeSensitivity VA 0x6ea040)

Stufen (Debug-Spur „DistributeSensitivity()“ + Stufenname):
1. **„Tuning exposure factorization“** – ES-Tabelle (`es_lookup_tuning`, `DistributeTesByTuningEntries`
   VA 0x6f6bc0): Stützpunkte (gain, exposure_ms), `kTimeFirst` = innerhalb eines Segments erst Zeit, dann Gain.
2. **„GcamAeAdapter::FactorizeExposure()“** (nur Foto, `allow_factorization`, `ef_enable`) – Motion-Tradeoff-Gain
   (Multi-Kamera), dann **RunFactorizeTet** (s. 4.6), DR-aware-Dämpfung („DR-aware motion EF attenuation“,
   VA 0x6ace10), AF-EF (VA 0x6b0040), Projekt-11-Klammern.
3. „SmoothEFForProject11“, „Adjust exposure factorization ratio“, **„Video exposure factorization“**,
   „Launch with short exposure time latency optimization“, **„Banding cancellation“** (Flicker),
   DSG-Klemme („In DSG special mode, clamped_gain“).
4. Log „**Final distributed exposures**: exposure_time(ms), gain, sensitivity, camera_id, total_ef_ratio“.

Ausgabe an Lyric (`ae_output_parser_lyric.cc` VA 0x5d3f20): **ExposureConfig** `exposure_time_ns`,
`total_gain`, optional `preferred_analog_gain`/`preferred_digital_gain`, „enable post sensor gain“,
`frame_duration = 1e9/frame_rate` (wenn Modus 0). Aufteilung analog/digital entweder durch Lyric (nur
Gesamt-Gain) oder `SensorGainControl::MotionConvergeDatabaseDistribute` VA 0x6fb520 („sensor_analog_gain,
isp_digital_gain, output_exp_time_ms“). Sicherheitslog bei > 2.5 s ohne manuellen Modus.

### 4.6 RunFactorizeTet-Argumente (Hülle VA 0x644460, Aufruf VA 0x6963d0…0x696418)

| Parameter | Wert |
|---|---|
| SensorInfo | wie 3.1 |
| HalUxMode | wie 3.4 (`b` = `in+0x22`) |
| int | Hülle `id` (Fabrik: 0) |
| f1 | `in[1]·in[2]` = exposure_ms·gain der Tuning-ES-Stufe (= TET) |
| f2 | `in[0]` = zu verteilende TES (`param_2+0x48`; in Modi 5/10/11/12 mit Verhältnis skaliert) |
| f3 | min. Belichtung ms = erster ES-Tabelleneintrag (Front 0.013 ms) |
| f4 | max. Belichtung ms aus `GetExposureRange` VA 0x6b05d0: `min(1000/min_fps, letzter ES-Eintrag, 33.33)`; liegt die aktuelle Belichtung schon über 33.33 ms, Grenze 42 ms (bzw. 66.66 ms bei `core+0x1db30==2 && operation_mode==1`) |
| bool 1 | `motion_metering_enable` (`in+0x21`) |
| bool 2 | `long_ef_enable` (`in+0x20`, Adapter +0x83/+0x84) |
| f5 | `night_factor` (`core+0x1d9e0`, ohne Vendor-Tag −1) |
| `ExposureFactorizationOverrides*` | 6 floats aus `core+0x1d9ec` (min/max_exposure_time_ms, max_motion_blur_frac_diag, max_gain_to_limit_blur, gain_at_max_exposure_time, max_overall_gain), sonst Nullen (VA 0x6969f0) |
| `float* exp_ms`, `float* gain` | Adapter `+0x1c0`, `+0x1c4` |

Der vom Verteiler geschriebene Wert `out+8` = `tet_scale_ratio` aus der Abstimmung (`motion_metering.tet_model`).

### 4.7 Bildraten-Politik (Vorschau)

- fps-Bereich aus `ANDROID_CONTROL_AE_TARGET_FPS_RANGE` (`core+0x1db1c` min, `+0x1db18` max); **ohne Angabe
  [15, 60]** (VA 0x28750); Override-Properties `vendor.camera.gabc.fps_range_*`.
- `CalculateBaseFrameRate` VA 0x64bad0: HDR-Modus 0/3/4 → `min(max_fps, 1/(Belichtung_s + overhead_ms·0.001))`
  (`overhead` = Sensormodus `+0x44`); andere Modi → min_fps.
- `CalculateFrameRate` VA 0x64bd00: AFPS-Vorschlag (min), Step-fps {60,30,24,20,15} nur mit Video-Flag,
  100-Hz-Rolling-Band → 50/25 fps, am Ende **Klemme auf [min_fps, max_fps]**.
- Max. TES durch min_fps: `CapMaxEsWithFps` VA 0x6e3200: `max_es = min(Tabellen-Max, gain·ratio·1000/min_fps)`.
- Front-Abstimmung: Foto/ZSL letzter ES-Punkt 110×/**200 ms**, **3P-Vorschau 110×/66.7 ms** (≈15 fps im
  Dunkeln), Video 135×/41.7 ms.

---

## 5. Eingebettete Abstimmung für die Front (Frage 4)

libg3a enthält serialisierte `gabc.GABCTuningStructure`-Blobs (Schema `gABC/tuning/gabc_tuning_definition.proto`,
aus libg3a extrahiert): Front `gabc_front_photozsl` (VA 0x92480), `placeholder_gabc_front_photopreview3p`
(0x93477), `gabc_front_30fps1080video` (0x94481), `placeholder_gabc_front_30fps1080video` (0x95468),
`gabc_front_timelapse` (0x9645b); dazu rear_normal/rear_wide. Auswahl per `TuningKey` (Position FRONT,
Usecase z. B. `PHOTO_PREVIEW_3RD_PARTY = 13` → **[V]** `photopreview3p` für Dritt-Apps, ZSL/1P → `photozsl`).
„medusa“ kommt nur in den AWB-Abstimmungen vor (`ghawb_tuning_medusa_{snapshot,video,nightsight,portrait}_*`;
analog `sandworm` = Hauptkamera, `nagual`).

Front-Werte (`gabc_front_photozsl`, 3P identisch außer Konvergenz und ES-Maximum):
- `generic_tuning`: rgb2y 0.299/0.587/0.114, **luma_depth 10**, **brightness_target 200**,
  **fixed_brightness_target 184**, f_number 2.0, **iso100_gain 2.51**, Medianfilter 3, ev_normalization 6.
- `scene_analysis_tuning.bv_luma_table` (10-Bit-Luma-Ziel über BV): ≤ −3.90 → **155**, −0.78 … 6.03 → **220**,
  ≥ 7.30 → **230** (Gesicht/Touch gleich, Gewicht 0.7); `max_dynamic_range_compression` **4.0** (alle BV);
  `max_under_exposure_cap` 24; Histogramm-Ziele high_high 775, high_low 580 (10 Bit).
- `es_lookup_tuning` (kTimeFirst): (1×, 0.013 ms) → (4.604×, 11.1 ms) → (8.831×, 16.7 ms) → (14.386×, 25 ms) →
  (26.343×, 33.3 ms) → (110×, 200 ms | 3P: 66.7 ms); `max_brightness_value` 14.59.
- `sensitivity_adjust_tuning.camera_convergence`: kp 0.7 (3P 0.43), tolerance 0.03, kp_base_frame_delay 3,
  reference_fps 30, oscillation_prevent an.
- `motion_metering.tet_model`: min 0.001 ms, max 66.667 ms, max_motion_blur_pix 2, max_gain_to_limit_exposure 8,
  gain_at_max_exposure 40, max_overall_gain 102; bounded_flow 16 breit, Aggregation 85. Perzentil.
- `flicker_cancellation`: is_fps_priority_final true, Toleranz 0.9.

Diese Werte steuern die **gABC**-Regelung (Luma-Ziel, Konvergenz, ES-Verteilung, Bildrate). gcam
(ProcessAeStats) bekommt sie nicht – dessen Helligkeitsziel kommt aus libgcam_ae (`google_oriole_front.binarypb`).
Externe Override-Pfade existieren nur zum Debuggen (`/data/vendor/camera/3a_tuning/`, `gabc_dynamic_tuning`).

---

## 6. Ablauf vom Statistik-Eingang bis zu Sensor/ISP (Zusammenfassung)

```
Lyric Frame (AE-Stats 64×48 post-LSC, Frame-Metadaten ET/Gains, FrameSynchronizedInputs WB+CCM, Gesichter, ROI)
  └ ae_input_parser_lyric (Sitzung: Sensorgrenzen, f-Zahl, sensor_id; gcam_ae_enabled; fps-Bereich; live_hdr_info)
DefaultABC::ExecuteAlgo (VA 0x670c20)
  ├ Bewegung (BoundedFlow/LowFrequency), SpatialAnalysis, SpatialRoiAnalysis, WeightedHistogram, HistogramAnalysis
  ├ SceneAnalysis::Execute
  │   ├ gcam an:  GcamAeAdapter::Execute → ProcessAeStats → short/long/portrait/postLTM ×min_AG
  │   │           → Display-Kompensation → Long-TET-Kappe → Zeitfilter → Live-HDR → AF-Kappe
  │   │           → gcam_target / gcam_under_exposure (drc)
  │   └ gcam aus: [EstimateMotion] + gABC-Ziele aus bv_luma_table/Histogramm
  ├ SensitivityAdjust (P-Regler je low/mid/high/gcam, kp, Verzögerung 3)
  ├ SensitivityDistribution: low/gcam-TES → ES-Tabelle → FactorizeExposure → RunFactorizeTet → Video/Flicker/…
  │                          → exposure_time, gain;  mid/low = drc_gain, high/mid = dark_boost (ISP)
  └ RunAlgoOutput / ae_output_parser: ExposureConfig(ET ns, total_gain, preferred AG/DG, frame_duration=1e9/fps),
                                       AE-Stats-Konfiguration für den nächsten Frame
```

Für den eigenen Aufruf (libcamera) heißt das minimal: SensorInfo {"Google", "oriole", sensor_id, maxAG/minAG,
−1, minAG·cfg[0x2f4], 2.0 bzw. 1.73}; f1 = aktuelle Sucher-TET, f2 = 24, f3…f7 = 0,0,0,0,−1 (keine live_hdr_info),
f8/f9 = ET (ms) und Gesamtgain des Statistik-Frames; WB-Gains RGGB + CCM des Frames; Vollbild-Rechteck mit
Gewicht 1; keine Gesichter; HalAeStats aus 64×48 Kanal-Summen/Zählern/Sättigung (nach LSC); motion off, Bewegungs-
und Maskenzeiger leer **[V]**. Ergebnis: kurze TET (gefiltert, gekappt) an den Sensor, `long/short` (≤ 4) als
digitale DRC-Verstärkung im Tonemapping; Aufteilung per RunFactorizeTet oder eigener ES-Tabelle.

---

## 7. Offene Punkte

1. **Semantik f1/f2 und der `int`-Parameter** – f1 = mid-TES, f2 = 24.0, int = Hüllen-id; die Namen müssen aus
   libgcam_ae (ProcessAeStats-Prolog/Dump-Strings) bestätigt werden.
2. **HalUxMode-Namen** und welcher Wert in der Front-Vorschau tatsächlich anliegt (hängt an `core+0x1d9d1`,
   `core+0x1d8b8` und einem SceneAnalysis-Flag).
3. **`sensor_id` der Front** (Sitzungsfeld +0x2f0) – nötig, damit libgcam_ae `google_oriole_front` wählt.
4. **Kanalreihenfolge der 16 Statistik-Ebenen** und Bedeutung von `HalAeStats+0x04` (Rastergröße?) sowie
   Bittiefe/Sättigungsschwelle (Konfiguration 32767) – Abgleich mit der Statistik-Erzeugung in liblyric_hwl.
5. **Lyric-Ausgabeschlüssel für drc_gain/dark_boost** (LTM-Übersetzer in liblyric_hwl) nicht verfolgt.
6. Herkunft der Zeitfilter-Parameter für den linearen SceneAnalysisUtils-Filter (Tuning-Objekt `+0x118`/`+0x1e0`)
   und genaue Formel von `gcam_target` – nur qualitativ.
7. Ob in Androids Front-Vorschau mit Dritt-Apps wirklich `photopreview3p` und gcam aktiv ist, ließe sich nur per
   logcat auf Stock-Android belegen (Tags `GABC-GcamAeAdapter` „ProcessAeStats-Input/-Output“,
   „AeInputParserLyric: gcam_ae_enabled_status“, „Final distributed exposures“, „Exposure Config …“).
