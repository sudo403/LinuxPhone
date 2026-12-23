# libgcam_ae.so – ABI der exportierten Funktionen (Pixel 6, Frontkamera IMX355)

Stand 2026-10-24. Statische Analyse mit Ghidra 12.1.2 (Projekt
`/mnt/daten/pixel6/rea/projekte/gcam_ae/`), objdump und Querprüfung gegen den
Aufrufer in `libg3a.so`. Die Bibliothek wurde **nicht** ausgeführt.

- Datei: `/mnt/daten/pixel6/rea/hal/libgcam_ae.so`, sha256 `bd9cba6b…c134a9`,
  Paketkennung im Binärcode: `gcam_ae_package_20220608-00_RC00`.
- **Adressen:** „G:" = Ghidra-Adresse (= Datei-vaddr + 0x100000), „v:" = vaddr/Dateioffset
  (Segment 1/2 sind 1:1 abgebildet).
- Eigene Skripte/Ergebnisse: `/mnt/daten/pixel6/rea/skripte-ae/`
  (`AeSigs.java` = Strukturen/Signaturen aus `spec.txt` anlegen + dekompilieren;
  `spec.txt` = alle unten genannten Typen; `out/final/*.c` = Dekompilate der vier Exporte
  mit diesen Typen; `out/v*/`, `out/str*/` = Hilfsfunktionen).
- „Beleg" = Adresse + Offset/Konstante/Log-Text. **Vermutung** ist ausdrücklich markiert.

---

## 0. Kurzfassung

| Export | G: | Rückgabe |
|---|---|---|
| `ProcessAeStats` | 0x2b76a0 | `int` Fehlercode, 0 = OK |
| `RunFactorizeTet` | 0x2bcd9c | `int`, 0 = OK, 1 = Tuning nicht gefunden |
| `GetMotionMeteringStatsConfig` | 0x2bd270 | `bool`, true = OK |
| `EstimateMotion` | 0x2bd870 | `bool`, true = OK |

`G:0x39b980` ist **kein zweites RunFactorizeTet**, sondern der PLT-Stub in `.plt`
(v:0x29b980: `adrp x16,0x2a3000; ldr x17,[x16,#0x4e0]; br x17`, JUMP_SLOT v:0x2a34e0 →
v:0x1bcd9c). ProcessAeStats ruft RunFactorizeTet darüber auf (Symbol ist interponierbar).

- **TET** = Belichtungszeit [ms] × Gesamtverstärkung (analog × digital). Belege:
  `raw image TET = exposure_time_ms * gain` (ProcessAeStats, `fVar32 = f7*f8`, Log 0x375),
  FactorizeTet-Log „Factorize capture TET %.2f -> %.2f ms, %.2fx overall gain" mit
  TET = Zeit × Verstärkung (G:0x2fdbd8). `device_min_tet` ist fest 0,04 (0x3d23d70a, G:0x2bfd90).
- **Abstimmung:** keine Dateien von der Platte. Gerät = MD5(`lower(make)+"|"+lower(device)`),
  Oriole = Index 9 der Gerätecode-Tabelle; Frontkamera = `sensor_id` 1 (Vermutung, s. §4).
  Gemeinsame AE-Lerndatenbank `start_release.dat` ist eingebettet (v:0x26ab0, 0x1623f0 Byte).
  `google_oriole_front.binarypb` ist das **Chromatische-Aberration-Modell**, nicht AE.
- **Minimalaufruf:** Rects/Faces = NULL/0, Bewegung aus (`false`, NULL, NULL), Maske NULL – alles
  zulässig. Keine Init-Funktion; globale Caches mit Mutex, lazily 1 Worker-Thread
  (+ Halide-Threadpool), keine Android-Properties außer Zeitzone (unkritisch).

---

## 1. `ProcessAeStats` – Parameter

Mangled: `_ZN4gcam2ae6driver14ProcessAeStatsERKNS1_10SensorInfoEffffffffflPKfS6_PKNS1_25HalWeightedNormalizedRectEiPKNS1_11HalFaceInfoEiNS1_9HalUxModeEiPKNS1_10HalAeStatsEbPKNS1_31MotionMeteringStatsConfigResultEPKNS1_23MotionMeteringStatsDataEPKNS1_16SegmentationMaskEPNS1_20ProcessAeStatsOutputE`

Registerbelegung (AAPCS64, aus dem Prolog v:0x1b76a0 abgelesen: Rahmen 0xa0+0xf80,
Stapelargumente ab `[sp,#0x1020]`):

| # | Typ | Name (Beleg) | Ort | Bedeutung / Prüfung |
|---|---|---|---|---|
| 1 | `const SensorInfo&` | `si` | x0 | s. §2.1 |
| 2 | float | `viewfinder_display_tet` | s0 | Log „viewfinder_display_tet = %f" (Zeile 0x370). Begrenzt den Shot-TET-Bereich: `shot_max ≤ 32·vf_tet`, `shot_min ≥ vf_tet / max_underexposure`. **Muss > 0 sein** (sonst shot_max → 0). |
| 3 | float | `max_underexposure` | s1 | Log „max_underexposure = %f" (0x371). Divisor für shot_min (`device_min_tet = max(0.04, vf_tet/max_underexposure)`). **libg3a übergibt fest 24.0** (`mov w9,#0x41c00000; str w9,[sp,#0x1ec]`, libg3a v:0x6ac8ec). |
| 4 | float | `max_hdr_ratio_override` | s2 | landet in AeOptions+0x0c; FinalizeAe (G:0x2e4028) nutzt ihn bei > 0: „AE: Overriding max_hdr_ratio (%.3f)". 0 = Tuning-Wert. libg3a-Log „max_hdr_ratio_override". |
| 5 | float | `manual_short_tet` | s3 | AeOptions+0x14; FinalizeAe wendet short/long-Override an, wenn **beide** > 0 („AE: short TET override …"). 0 = automatisch. |
| 6 | float | `manual_long_tet` | s4 | AeOptions+0x18, wie oben. |
| 7 | float | `manual_portrait_tet` | s5 | Log „Portrait AE result: … manual_portrait_tet = %f" (f5). Sind f3,f4,f5 alle > 0, schreibt ProcessAeStats sie **direkt** nach out[0/4/8] (v:0x1b9a94–0x1b9ad8). |
| 8 | float | `night_factor` | s6 | Log „night_factor = %f"; Tuning-Lookup-Argument (Fehlermeldung „… night_factor %.2f"). 0 = aus; > 0 → Nicht-ZSL-Pfad und Mischung von shot_max (s. §1.2). Bereich 0…1 (Vermutung). |
| 9 | float | `exposure_time_ms` | s7 | Belichtungszeit des Bildes, zu dem die Statistik gehört. Log „raw image exp time = %f ms"; **> 0** sonst Rückgabe 10. |
| 10 | float | `gain_applied_so_far` | Stack+0x00 | Gesamtverstärkung dieses Bildes (analog×digital). Log „raw image gain = %fx"; **≥ 1** sonst 11. |
| 11 | long | `timestamp_ns` | x1 | Nur für Bewegungsmessung (ns, `/1e9` in ExecuteMotionMetering G:0x2c0334; Reset bei ≥ 1 s Abstand). < 1 → synthetisiert aus `frame_readout_time_ms` (G:0x2c0060). |
| 12 | const float* | `wb_gains_in_rggb_order[4]` | x2 | Log „wb_gains_in_rggb_order[%d] must be > 0" (Rückgabe 12) / „should be >= 1.0" (Warnung). Reihenfolge R, Gr, Gb, B. |
| 13 | const float* | `rgb2rgb[9]` | x3 | 3×3-Farbmatrix (Kamera-RGB → Ausgabe-RGB), **zeilenweise**. Zusammen mit den WB-Gains als `gcam::AwbInfo` kopiert (wb[4] @+0, rgb2rgb[9] @+0x10, method @+0x34 = 0); Beleg: AwbInfo-Ausgabe G:0x315554 „wb_gains …"/„rgb2rgb %.9g %.9g %.9g" ×3 Zeilen. |
| 14 | const HalWeightedNormalizedRect* | `weighted_metering_areas` | x4 | darf NULL sein, wenn Anzahl 0 (sonst Rückgabe 14). |
| 15 | int | `weighted_metering_area_count` | w5 | Log „%d weighted_metering_areas:". |
| 16 | const HalFaceInfo* | `faces` | x6 | darf NULL sein, wenn Anzahl 0 (sonst Rückgabe 15). |
| 17 | int | `face_count` | w7 | Log „face count: %d". |
| 18 | HalUxMode (int) | `ux_mode` | Stack+0x08 | s. §1.1 |
| 19 | int | `log_level` | Stack+0x10 | `>0`: Info-Logs („ProcessAeStats debug info:" …), `>1`: ausführliche Dumps (Statistikbild, Masken). Wird auch als `verbose` an Tuning-Lookup gereicht (`cmp w23,#0; cset w5,gt`). libg3a reicht hier sein Member `[this+8]` durch. |
| 20 | const HalAeStats* | `stats` | Stack+0x18 | **Pflicht**, NULL → Rückgabe 1 („HalAeStats was nullptr."). s. §2.2 |
| 21 | bool | `motion_metering_enable` | Stack+0x20 | true → Bewegungsmessung (Ausgabe 0x28–0x30, globaler Bewegungszustand je `sensor_id`). Name aus libg3a-Log „motion_metering_enable = %d". false → Ausgaben −1/1/−1. |
| 22 | const MotionMeteringStatsConfigResult* | `mm_cfg` | Stack+0x28 | nur bei 21 = true; NULL erlaubt → Bewegung aus AE-Statistik (G:0x2c0194). |
| 23 | const MotionMeteringStatsData* | `mm_data` | Stack+0x30 | wie 22. |
| 24 | const SegmentationMask* | `seg` | Stack+0x38 | **in diesem Build nur für Debug-Logs** (log_level>0) und „mask_valid = %d" gelesen (einzige Ladung `ldr x20,[sp,#0x1058]` v:0x1ba30c). NULL erlaubt, ohne Einfluss auf das Ergebnis. |
| 25 | ProcessAeStatsOutput* | `out` | Stack+0x40 | **Pflicht** (NULL → 3). s. §2.6 |

Stapelslots je 8 Byte (Linux-AAPCS64), `bool` im niedrigsten Byte (gelesen per `ldrb … [x8,#0xfff]` mit x8 = sp+0x41 → sp+0x1040).

Querprüfung mit dem echten Aufrufer: libg3a-Wrapper `GABC::…ProcessAeStats` (libg3a v:0x644490,
vtable v:0x990fe8 Slot 0x28) baut genau diese Belegung aus seiner Eingabestruktur
(`ldp s0,s1,[x1,#8]`, `ldp s2,s3/s4,s6,[x9]`, `ldr s5,[x9,#0x14]`, Rects/Faces als
`std::vector` mit Elementgröße 20 (`*0xcccccccd>>…`), `w2=[x0+8]` als log_level, Motion-Block
`{bool; Config@+4 (0x74 B); Data@+0x78}`, Ausgabe = x2).

### 1.1 HalUxMode (G:0x302a30, UxMode→Text)

| Wert | Text | Wirkung in ProcessAeStats/Factorize |
|---|---|---|
| 0 | `invalid` | TetModel-Tuning: „Invalid ux_mode!" (Default-Modell) |
| 1 | `hdr_plus_on` | ZSL; TetModel „payload burst" (1/3/6); temporal binning möglich |
| 2 | `hdr_plus_enhanced` | Nicht-ZSL-Pfad (max_post_capture_gain_non_zsl), Re-Run mit RunFactorizeTet |
| 3 | `portrait` | wie 1 |
| 4 | `see_in_the_dark` | Nicht-ZSL, Night-Sight-Tuning (`FUN_002d27f0`) |
| 5 | `third_party` | ZSL, keine temporal binning-Neuberechnung; eigenes Motion-TetModel (0.064/8/20) |
| 6 | `motion` | wie 1 |

Für eine Vorschau „wie die Google-Kamera" ist 1 naheliegend, für Fremd-Apps nutzt Android 5
(**Vermutung**, nur aus den Namen).

### 1.2 Ablauf / Formeln (Belege in G:0x2b76a0)

1. Kopie `HalAeStats` (0x90 Byte), Pflichtprüfungen (Rückgabecodes s. §1.3).
2. `GetAeTuning` (G:0x2bfd90) über globalen `DeviceTuningCache` (call_once v:0x2a7610/0x2a7608):
   `device_min_tet=0.04`, `device_max_tet = max_exposure_time_ms·max_overall_gain`,
   `max_hdr_ratio` (std::function `CaptureTuning::max_hdr_ratio(UxMode)`), `sensitivity`,
   `highlight/shadow_saturation`, `max_post_capture_gain_zsl/non_zsl`, `max_exposure_time_ms`.
   Ist `sensitivity ≤ 0`, wird `min_iso / f_number²` verwendet (Log „Estimated sensitivity …").
3. Shot-TET-Bereich: `cap = min(raw_tet·max_post_capture_gain_{zsl|non_zsl}, max_overall_gain·exposure_time_ms)`,
   `shot_max = min(cap, 32·vf_tet)`; bei Nicht-ZSL (`ux∈{2,4}` oder `night_factor>0`)
   `shot_max = nf·cap + (1−nf)·shot_max` (nf≤0 → 1); dann auf `[device_min, device_max]` geklemmt.
   `shot_min = min(max(device_min, vf_tet/max_underexposure), shot_max)`.
4. `AeHelper::Run` (G:0x2e320c → ComputeInitialAeResult G:0x2e3a5c → FinalizeAe G:0x2e4028),
   Rückgabe 17 bei Fehler. Optionen-Block (sp+0x230): `{int 0; int ux_mode; u8 relighting_expected=1; u8 1; float max_hdr_ratio_override; float night_factor; float manual_short; float manual_long; int 0; AwbInfo; float raw_tet@+0x58; vector<Rect>@+0x60; vector<Face>@+0x78}`.
5. Ausgaben schreiben, `safe_underexposure` (s. §2.6).
6. Optional Bewegungsmessung (Arg 21).
7. Ohne manuelle short/long-TETs: Nicht-ZSL → Re-Run mit `RunFactorizeTet(…, final_short, final_long, 0, max_exposure_time_ms, true, true, night_factor, NULL)` (Codes 102/103); ZSL mit `ux∈{1,3,6}` und `final_short ≥ frame_readout_time_ms·2·max_analog_gain` → „temporal binning" mit `max_exposure 66 ms` (Codes 202–204). Beide Pfade überschreiben out[0]/out[4].

ProcessAeStats hat **keinen eigenen Zeitglättungszustand** für die AE (nur Tuning-Cache und
Bewegungszustand); Konvergenz/Glättung macht der Aufrufer (libg3a).

### 1.3 Rückgabecodes (Zuweisungen an w20 in v:0x1b76a0…)

0 OK · 1 Stats NULL / make oder device fehlt / Sensitivität nicht bestimmbar · 3 out NULL ·
4 h_num 0 · 5 v_num 0 · 10 exposure_time ≤ 0 · 11 gain < 1 · 12 WB-Gain ≤ 0 ·
13 white_level ≤ 0 · 14 rects NULL bei count>0 · 15 faces NULL bei count>0 ·
16 Trainingsdaten nicht „stripped" · 17 AeHelper::Run · 18 Tuning nicht gefunden **oder**
`max_analog_gain < 1` · 102/103 Nicht-ZSL-Re-Run · 202/203/204 Temporal-Binning-Re-Run.

---

## 2. Strukturen (C, aarch64)

```c
#include <stdint.h>
#include <stdbool.h>

/* gcam::ae::driver::SensorInfo – nur per Referenz übergeben.
 * Belegte Felder bis 0x24; tatsächliche Größe unbekannt (≥ 0x24, vermutlich 0x28). */
typedef struct {
    const char *make;              /* 0x00 z.B. "Google" (wird klein geschrieben gehasht), != NULL/"" */
    const char *device;            /* 0x08 z.B. "oriole" (ro.product.device), != NULL/""          */
    int32_t     sensor_id;         /* 0x10 GCam-Sensor-ID 0..12 (>12 → „Invalid sensor ID")      */
    float       max_analog_gain;   /* 0x14 >= 1, sonst Rückgabe 18                                 */
    float       frame_readout_time_ms; /* 0x18 Log „frame_readout_time_ms" (EstimateMotion);
                                          <=0 → 33.33 im Temporal-binning-Test                    */
    float       min_iso;           /* 0x1c nur falls Tuning-Sensitivität <= 0                       */
    float       f_number;          /* 0x20 dto. (sensitivity = min_iso / f_number^2)              */
    uint32_t    _pad24;            /* 0x24 (unbenutzt, Annahme)                                    */
} SensorInfo;                      /* Belege: G:0x2b76a0 [x20,#0x0/0x8/0x10/0x14/0x18/0x1c/0x20] */

/* gcam::ae::driver::HalAeStats – 0x90 Byte (Kopie v:0x1b76f4…0x1b7744).
 * Gitter bg_region_h_num × bg_region_v_num, zeilenweise, Index = y*h_num + x,
 * KEIN eigener Stride. Je Region und Bayer-Kanal zwei disjunkte Pixelmengen A und B:
 *   Mittelwert(Kanal) = (sum_A + sum_B) / (cnt_A + cnt_B)          (G:0x2bb8f0, G:0x2e9314)
 *   Region „überwiegend B", wenn cnt_B > cnt_A in irgendeinem Kanal  (G:0x2e9314)
 *   safe_underexposure nutzt nur „cnt_B != 0" je Kanal               (v:0x1b9b08)
 * → A = nicht gesättigt, B = gesättigt/abgeschnitten (Vermutung, sehr wahrscheinlich).
 * ACHTUNG: Reihenfolge der B-Summen ist R, B, Gr, Gb (nicht RGGB)! */
typedef struct {
    int32_t         white_level_for_stats; /* 0x00 > 0 (sonst 13); Vollaussteuerung der Werte  */
    uint32_t        bg_region_h_num;       /* 0x04 > 0 (sonst 4)                              */
    uint32_t        bg_region_v_num;       /* 0x08 > 0 (sonst 5)                              */
    uint32_t        _pad0c;                /* 0x0c                                            */
    const uint32_t *sum_r;                 /* 0x10  Menge A: Summen                           */
    const uint32_t *sum_gr;                /* 0x18                                            */
    const uint32_t *sum_gb;                /* 0x20                                            */
    const uint32_t *sum_b;                 /* 0x28                                            */
    const uint16_t *cnt_r;                 /* 0x30  Menge A: Pixelzahlen                      */
    const uint16_t *cnt_gr;                /* 0x38                                            */
    const uint16_t *cnt_gb;                /* 0x40                                            */
    const uint16_t *cnt_b;                 /* 0x48                                            */
    const uint32_t *sat_sum_r;             /* 0x50  Menge B: Summen  (R)                      */
    const uint32_t *sat_sum_b;             /* 0x58                    (B !)                   */
    const uint32_t *sat_sum_gr;            /* 0x60                    (Gr)                    */
    const uint32_t *sat_sum_gb;            /* 0x68                    (Gb)                    */
    const uint16_t *sat_cnt_r;             /* 0x70  Menge B: Pixelzahlen (RGGB)               */
    const uint16_t *sat_cnt_gr;            /* 0x78                                            */
    const uint16_t *sat_cnt_gb;            /* 0x80                                            */
    const uint16_t *sat_cnt_b;             /* 0x88                                            */
} HalAeStats;

/* Gewichteter Messbereich, normierte Koordinaten – 0x14 Byte.
 * Feldreihenfolge x0, x1, y0, y1 (!) laut Ausgabe G:0x327e64 („weight/x0/x1/y0/y1"). */
typedef struct {
    float x0;      /* 0x00 */
    float x1;      /* 0x04 */
    float y0;      /* 0x08 */
    float y1;      /* 0x0c */
    float weight;  /* 0x10 */
} HalWeightedNormalizedRect;

/* Gesicht – 0x14 Byte (Stride 20: v:0x1b8ac4 `add x29,x29,#0x14`; libg3a /20). */
typedef struct {
    float    x;       /* 0x00 Log „face %zu: x/y/size = %f/%f/%f"                     */
    float    y;       /* 0x04                                                          */
    float    size;    /* 0x08                                                          */
    uint32_t unk0c;   /* 0x0c unbekannt, 8 Byte werden roh nach intern +0x10 kopiert  */
    uint32_t unk10;   /* 0x10 (intern: +0x0c = 1.0f gesetzt, +0x18 = -1)              */
} HalFaceInfo;

/* Segmentierungsmaske – nur Debug (s. Arg 24). */
typedef struct {
    const uint8_t *data;   /* 0x00 zeilenweise, Stride = width, Wert/255 */
    int32_t        width;  /* 0x08 */
    int32_t        height; /* 0x0c */
} SegmentationMask;

/* Ergebnis – exakt 0x38 Byte (libg3a kopiert 2×q + 1×x: v:0x6aca5c…0x6aca94).
 * Feldnamen aus libg3a-Log „ProcessAeStats-Output, …" + Kopierfunktion libg3a v:0x6aff80. */
typedef struct {
    float final_short_tet;              /* 0x00 nach Klemmung/HDR-Grenzen/Overrides        */
    float final_long_tet;               /* 0x04                                            */
    float final_portrait_tet;           /* 0x08                                            */
    float ideal_short_tet;              /* 0x0c ungeklemmter Wunsch                        */
    float ideal_long_tet;               /* 0x10                                            */
    float ideal_portrait_tet;           /* 0x14 (= ideal_long * Faktor, G:0x2e3a5c)        */
    float predicted_image_brightness;   /* 0x18 init −1                                    */
    float log_scene_brightness;         /* 0x1c log2-Maß, init −999 (0xc479c000)           */
    float pure_fraction_of_pixels;      /* 0x20 [0,1], ungewichtet   (G:0x2e6ffc)           */
    float weighted_fraction_of_pixels;  /* 0x24 [0,1], messgewichtet; steuert HDR-Kompression
                                           (G:0x30405c: (x−0.32)/0.1)                      */
    float motion_magnitude_pix;         /* 0x28 −1 ohne Bewegungsmessung                   */
    float metering_interval_ms;         /* 0x2c  1.0 ohne Bewegungsmessung                 */
    float filtered_motion_speed_pix_per_ms; /* 0x30 −1 ohne Bewegungsmessung               */
    float safe_underexposure;           /* 0x34 min WB-Gain der Kanäle mit sat_cnt≠0, ≥1;
                                           +INF wenn kein Kanal gesättigt                  */
} ProcessAeStatsOutput;

/* Optionale Overrides für RunFactorizeTet – 0x18 Byte; jedes Feld wirkt nur bei > 0
 * (G:0x2bcd9c, v:0x1bd098…0x1bd110 und 0x1bd198…0x1bd1c4). Namen aus dem Log von
 * GenerateTetModelFromMotion (G:0x2fbbe4). */
typedef struct {
    float min_exposure_time_ms;        /* 0x00 ersetzt Arg min_exposure_time_ms           */
    float max_exposure_time_ms;        /* 0x04 ersetzt Arg max_exposure_time_ms           */
    float max_motion_blur_rel;         /* 0x08 ×hypot(64,48)=80 → max_motion_blur_pix
                                          (Einheit „Anteil der 64×48-Diagonale", Vermutung) */
    float max_gain_to_limit_exposure;  /* 0x0c Default 51 (12 bei id 8/9, 8 bei ux 5)     */
    float gain_at_max_exposure;        /* 0x10 Default = Tuning-max_overall_gain (25/20)  */
    float max_overall_gain;            /* 0x14 auch Obergrenze der Faktorisierung         */
} ExposureFactorizationOverrides;

/* ---- Bewegungs-API (für den Minimalaufruf nicht nötig) ---- */
typedef struct {            /* GetMotionMeteringStatsConfig Eingabe, 0x18 Byte          */
    int32_t image_width, image_height;   /* 0x00/0x04 */
    int32_t x0, y0;                      /* 0x08/0x0c Crop-Ursprung (Sensororientierung) */
    int32_t crop_width, crop_height;     /* 0x10/0x14 Breite ≥ Höhe erwartet             */
} RegionOfInterest;         /* Log „Input ROI: (x0, y0)=…, image size=%dx%d, crop size=%dx%d" */

typedef struct {            /* gewünschte ISP-Konfiguration, 0x70 Byte (Vermutung zur Größe) */
    int32_t roi_x0, roi_y0, grid_width, grid_height, downscale; /* 0x00…0x10 */
    float   luma_coeffs_rggb[4];                                /* 0x14 */
    float   filter_coeffs[19];                                  /* 0x24 */
} MotionMeteringStatsConfigRequest;  /* Log „Output config: roi …, grid size=%dx%d, downscale=%d, luma coeffs rggb=[…], filter_coeffs=[%s]" */

typedef struct {            /* tatsächlich angewandte ISP-Konfiguration, 0x74 Byte      */
    int32_t roi_x0, roi_y0;              /* 0x00/0x04 ≥ 0 */
    int32_t grid_width, grid_height;     /* 0x08/0x0c ≥ 1 */
    int32_t downscale;                   /* 0x10 ≥ 1 */
    int32_t luma_coeffs_rggb[4];         /* 0x14 Festkomma, mind. einer > 0 */
    int32_t filter_shift;                /* 0x24 ≥ 0 */
    int32_t filter_coeffs[19];           /* 0x28 Festkomma (>> filter_shift) */
} MotionMeteringStatsConfigResult;  /* Prüfungen v:0x1b9e78…; libg3a-Block {bool;Result@+4;Data@+0x78} */

typedef struct {
    const int16_t *data;     /* 0x00 Bewegungsstatistik-Bild (Weißwert 0x7fff übergeben) */
    int32_t        width;    /* 0x08 ≥ 1 */
    int32_t        height;   /* 0x0c ≥ 1 */
} MotionMeteringStatsData;

typedef struct {
    float *motion_map;       /* 0x00 vom Aufrufer, 16×12 floats, Zeilenstride 16 (Konstante v:0x17dd8) */
    float  value08;          /* 0x08 Skalar (Bedeutung unbekannt) */
} MotionEstimationOutput;
```

### 2.1 Woher die Werte kommen / Datenformat der Statistik (für libcamera)

- Gitterbreite/-höhe = `bg_region_h_num/v_num` aus HalAeStats. „stats_width" aus den
  Log-Texten gehört **nicht** hierher, sondern zur Bewegungs-ISP-Konfiguration
  (G:0x308a04, aufgerufen von GetMotionMeteringStatsConfig).
- Summen `uint32`, Zählungen `uint16` (max. 65535 Pixel je Region/Kanal/Menge).
- Normierung: Mittelwerte werden relativ zu `white_level_for_stats` verwendet
  (`param_1[0x42] = white_level`, G:0x2e9314; `raw_tet·white_level/…`, G:0x2e63f0).
- **Schwarzwert:** Es gibt nirgends einen Schwarzwert-Parameter → die Statistik muss
  **schwarzwertbereinigt** sein (Folgerung, nicht direkt belegt). Für IMX355 RAW10 mit BLC 64
  also `max(px−64,0)` summieren und `white_level_for_stats = 1023−64 = 959`.
- Menge B („gesättigt"): sinnvoll = Pixel mit Rohwert am Anschlag (z. B. ≥ 1023 bzw. ≥ 0,98·Weiß).
  Werden alle B-Felder 0 gesetzt, glaubt die AE, nichts clippt (safe_underexposure = +INF).
  Alle 16 Zeiger müssen gültig sein (keine NULL-Prüfung vor dem Zugriff).
- Gittergröße: keine harte Vorgabe gefunden. `hypot(64,48)` in RunFactorizeTet (Bezug
  für Bewegungsunschärfe) deutet auf ein **64×48-Gitter** des Lyric-ISP hin (Vermutung);
  intern wird das Statistikbild noch einmal halbiert (G:0x2e88b0 mit `w>>1, h>>1`).

---

## 3. `RunFactorizeTet`

`int RunFactorizeTet(const SensorInfo& si, HalUxMode ux_mode, int log_level,
float short_tet, float long_tet, float min_exposure_time_ms, float max_exposure_time_ms,
bool use_motion_tet_model, bool time_from_long_tet, float night_factor,
const ExposureFactorizationOverrides* ovr /*NULL ok*/, float* out_exposure_time_ms,
float* out_overall_gain);`

Register: x0 si, w1 ux, w2 log, s0..s3 TETs/Zeiten, w3/w4 bools, s4 night_factor, x5 ovr,
x6/x7 Ausgaben (v:0x1bcd9c). Belege:

- `GetFactorizeTuning` (G:0x2bff5c, Fehler → Rückgabe 1 „Failed to get factorize tuning …")
  liefert TetModel (Stützpunkte Zeit↔Gain, G:0x2d1f6c `GetPayloadBurstTetModel`) und
  `max_overall_gain` (x7 → sp+0x3c).
- Log „Min exp time: %f ms, max exp time: %f ms, night_factor: %.2f" mit s2/s3/s4 → Arg 6/7/10.
- `use_motion_tet_model`: holt (mag, interval, speed) aus dem globalen Bewegungszustand für
  `si.sensor_id` (G:0x2c09f4, gefüllt durch ProcessAeStats mit Arg 21 = true) und erzeugt mit
  `GenerateTetModelFromMotion(speed)` ein bewegungsabhängiges TetModel.
- `FactorizeTet` (G:0x2fdbd8; Optionen `{min_exp, max_exp, max_overall_gain, u8 time_from_long, u8 antibanding=0, u8 verbose, int method}`):
  short_tet wird auf `[min_exp, max_exp·max_overall_gain]` geklemmt (Log „… will reproduce the *clamped* short TET"),
  short und long werden über das TetModel in (Zeit, Gain) zerlegt; mit `time_from_long_tet`
  und `Zeit(long) ≥ Zeit(short)`: Zeit = min(Zeit(long), short_tet), Gain = short_tet/Zeit
  („Using new factorization method (time from long TET)"), sonst Zerlegung des short TET.
  Rückgabe in s0 = Zeit [ms] → `*out_exposure_time_ms`, s1 = Gesamtgain → `*out_overall_gain`
  (v:0x1bd1ec/0x1bd1f0). Anti-Flimmer-Raster (`1000/Hz`) existiert, wird aber mit −1 abgeschaltet.
- **Analog/Digital** wird hier **nicht** getrennt; `max_analog_gain` aus SensorInfo wird nur in
  ProcessAeStats (Rauschmodell der Bewegung, temporal-binning-Schwelle) benutzt. Aufteilung
  macht der Aufrufer (min(gain, max_analog_gain) analog, Rest digital – Vermutung).
- **Bildrate**: geht nur über `max_exposure_time_ms` ein (z. B. 33,3 ms bei 30 fps).
- TetModel-Stützpunkte (Zeit ms, Gain) für ux 1/3/6: (0,1) (8,1) (8,4) (100,40) (100,256)
  (max(Tuning+0x150, 99999), max(Tuning+0x10c, 256)) – Konstanten v:0x17e28/0x18008/0x17da0/0x17af0/0x17f68.
  ux 2: (0,1) (8,1) (8,4) (100,32) (200,64) (400,128) (800,256) …; ux 5: Motion-Modell mit min 0,04 ms.

---

## 4. Wahl der Abstimmung (Frontkamera Oriole)

Kette (alle Adressen G:):

1. ProcessAeStats → `GetAeTuning` 0x2bfd90 → `DeviceTuningCache::Reset` 0x2bf7a8, Schlüssel
   **(make, device, sensor_id, ux_mode)**; bei Änderung Log „Resetting DeviceTuningCache to make '%s', device '%s', sensor_id %d, ux_mode %s"
   und Neuaufbau (teuer, daher Schlüssel konstant halten).
2. `GetTuning`-Hülle 0x2d48bc: Gerätecode = `hex(MD5(lower(make) + "|" + lower(device)))`
   (0x3161e4; Trenner `"|"` v:0x203f6; MD5 0x31753c; „uncalibrated" als make/device erzwingt
   Default), `sensor_id ≤ 12` sonst „Invalid sensor ID".
3. Gerätecode-Tabelle v:0x29ea00 (29 Einträge, Zugriff 0x3161b8). Per MD5 nachgerechnet:
   Index 8 raven, **9 oriole = `a7a35f014a58c0eaa4c20dc4e69aebd7`** (= MD5("google|oriole")),
   10 redfin, 6 slider, 0 cheetah, 1 panther, 2 bluejay, 3 cloudripper, 5 barbet, 7 whitefin,
   11 bramble, 12 sunfish, 14 flame, 15 coral, … Unbekannter Code → „Unknown device code … Treating as uncalibrated".
   → **make = "Google" (oder "google"), device = "oriole"**.
4. `GetTuning` 0x2d4dc4, Zweig Pixel-2021 (Prüfung 0x316d0c): `sensor_id` mit Bitmaske
   `(1<<id)&6` (= **1 oder 2**) → Frontkamera: Basis-Tuning rekursiv von Gerät 10 (**redfin**, Pixel 5 – ebenfalls IMX355)
   mit `sensor_id 1`, danach für Oriole: `Tuning.sensitivity = 9.96` (0x411f5cd0;
   Raven-Front 13.24) und `ChromaticAberrationModel "OrioleFront"` (0x305434).
   Weitere: `(1<<id)&0x90` (4,7) → Tele, `id∈{0,10,11}` → Hauptkamera, `id∈{8,9}` → Weitwinkel.
5. Schwarzwert-Tuning P21 (0x2db4cc): `id∈{1,2,3}` → für Oriole `"front_medusa_normal"`
   (Raven: `"front_buraq_normal"`) → eingebettete Datei
   `slider_front_medusa_normal_full_4_3_full_15_30fps_snapshot_blc.binarypb`.
6. Rauschmodell: `NoiseModelOverridePixel2021Internal(device, SensorId, BayerPattern, Datum)`
   (0x2dc51c, Datum fest „max/12/31 23:59:59").

**sensor_id für Oriole-Front = 1** (**Vermutung**, starke Indizien: Front-Rekursion setzt fest 1;
libg3a-Mapper v:0x616330 liefert für Sensortyp 2/Variante 0 den Wert 1, Variante 1 → 2,
Variante 5 → 3 – Oriole hat nur einen Frontsensor). 2 würde dieselbe Front-Abstimmung liefern.

**Eingebettete Datenblöcke** (FileToc-Einträge `{name*, data*, size, md5[16], …}`, Relocations):

| Name | Daten v: | Größe | Zweck |
|---|---|---|---|
| `start_release.dat` (ToC v:0x29e048) | 0x26ab0 | 0x1623f0 (1 450 992 B) | **AeTrainingDatabase** (lernbasierte AE, alle Geräte; je Aufruf geprüft G:0x302bcc, Fehler 16 bei Debug-Daten) |
| `google_oriole_front.binarypb` (ToC v:0x29e5f0) | 0x189e10 | 0x444 | Chromatische-Aberration-Modell „OrioleFront" – **nicht AE** |
| `slider_front_medusa_normal_full_4_3_full_15_30fps_snapshot_blc.binarypb` (ToC v:0x29d8e8) | 0x2a5a20 | 0x326 | Schwarzwert-Tuning Front (P21) |
| Denoise/Sharpen-`.binarypb` (v:0x188eb0…) | – | klein | Finish-Raw, nicht AE |

Die eigentliche AE-Geräteabstimmung (TetModel, Gains, max_hdr_ratio …) steht **im Code**
(tuning.cc / tuning_overrides_pixel.cc), nicht als Datei.

---

## 5. Minimalaufruf, Initialisierung, Umgebung

**Pflicht:** `si.make/device` nicht leer, `si.max_analog_gain ≥ 1`, `stats` mit allen 16
Zeigern und `h_num,v_num,white_level > 0`, `exposure_time_ms > 0`, `gain ≥ 1`, WB-Gains > 0
(≥ 1 empfohlen), `rgb2rgb` gültig, `out` gültig, `ux_mode` 1…6, `viewfinder_display_tet > 0`,
`max_underexposure > 0` (libg3a: 24).
**Darf NULL/0 sein:** rects (count 0), faces (count 0), `motion_metering_enable=false` mit
mm_cfg/mm_data NULL, seg NULL, timestamp beliebig (nur Bewegung), Overrides 0.

```c
/* Bionic, dlopen("libgcam_ae.so"); Symbol per dlsym über den mangled Namen */
typedef int (*ProcessAeStats_t)(const SensorInfo*, float,float,float,float,float,float,float,
        float,float, long, const float*, const float*, const HalWeightedNormalizedRect*, int,
        const HalFaceInfo*, int, int /*HalUxMode*/, int /*log*/, const HalAeStats*, bool,
        const void*, const void*, const void*, ProcessAeStatsOutput*);
SensorInfo si = { "Google", "oriole", 1, 16.0f /*IMX355 max analog*/, 33.3f /*readout*/,
                  50.0f /*min_iso, Beispiel*/, 2.0f /*f-number, Beispiel*/ };
/* min_iso/f_number werden nur genutzt, wenn die Tuning-Sensitivität <= 0 ist (Oriole-Front: 9.96) */
ProcessAeStatsOutput o;
int rc = pas(&si, cur_tet /*vf_tet*/, 24.0f, 0,0,0,0, 0.0f /*night*/,
             exp_ms, gain, ts_ns, wb_rggb, rgb2rgb, NULL,0, NULL,0,
             1 /*hdr_plus_on*/, 0, &stats, false, NULL, NULL, NULL, &o);
/* danach z.B. RunFactorizeTet(&si,1,0,o.final_short_tet,o.final_long_tet,
                               min_exp, frame_ms, false,false,0,NULL,&t,&g) */
```

`viewfinder_display_tet`: in libg3a erster float-Parameter einer übergeordneten Funktion
(v:0x6abd48), Herkunft nicht weiter verfolgt; für eine Vorschau ohne Zusatzgain ist „aktueller
TET = exp·gain" der naheliegende Wert (Vermutung).

**Initialisierung/Zustand:**
- Keine Init-Funktion. 52 Konstruktoren in `.init_array` (absl-Flags, Statics) laufen beim dlopen.
- Globale, per call_once/Mutex geschützte Zustände: DeviceTuningCache, Factorize-Cache
  (v:0x2a7618/0x2a7628), Bewegungszustand je sensor_id (v:0x2a7638/0x2a7650/0x2a7668),
  Thread-Pool `gcam::ThreadPoolTaskSystem` mit 2 Threads (Member +8 = 2−1, vermutlich 1 Worker, lazily, G:0x3280e8),
  genutzt von `ParallelFor` in `RunDualAe`; dazu Halide-Threadpool (pthread_create, Env
  `HL_NUM_THREADS`/`HL_NUMTHREADS`); Threads setzen ggf. Affinität/Priorität/Namen
  (sched_setaffinity, setpriority, pthread_setname_np – Fehler unkritisch, Vermutung).
- Eingebaute absl-Flags (z. B. `--clean_live_hdr`, `--unlimited_max_tet`) mit Defaults; keine
  Parser-Quelle gefunden → Defaults gelten.
- **Android-Properties:** nur `persist.sys.timezone` (über `dlsym(libc,"__system_property_get")`,
  absl/cctz-Zeitzone, G:0x37107c); fehlt → Fallback, unkritisch. Env optional: `TZ`, `TZDIR`,
  `LOCALTIME`, `GOOGLE_LOGTOSTDERR`, `HL_TRACE_FILE`, `TEST_TMPDIR`.
- **Dateien:** nur Zeitzonen-Dateien (`/system/usr/share/zoneinfo/tzdata`, `/data/misc/zoneinfo/…`,
  `/etc/localtime`) und optional Halide-Trace; keine Tuning-Dateien.
- Abhängigkeiten: nur Bionic `libc/libm/libdl/liblog` (libc++ statisch). Schwache Symbole
  `ATrace_*` (null-geprüft, G:0x3401a0), `MallocExtension_*`, `__gcov_flush`, `third_party_tz::*`.
- Logging nur über `__android_log_write/print` (Tag „libgcam"); ohne logd gehen Logs verloren →
  für Tests den vorhandenen logdw-Empfänger aus der GNSS-Chroot nutzen oder liblog-Shim.
- Fatale CHECKs (`LOG(FATAL)` → abort) z. B. „tuning != nullptr" bei inkonsistentem Tuning.
- Thread-Sicherheit: interne Mutexe; trotzdem aus einem Thread aufrufen (Empfehlung).

---

## 6. Weitere Exporte (kurz)

- `bool GetMotionMeteringStatsConfig(const RegionOfInterest* roi, int log_level, MotionMeteringStatsConfigRequest* out)`
  – erzeugt die ISP-Konfiguration für Lyric-Bewegungsstatistik (Gitter, Downscale, Luma-Koeffizienten,
  19 Filter-Koeffizienten). Für libcamera ohne entsprechende Hardware irrelevant.
- `bool EstimateMotion(const SensorInfo& si, float exposure_time_ms, float gain_applied_so_far,
  long timestamp_ns, int log_level, const HalAeStats* stats, const MotionMeteringStatsConfigResult* cfg,
  const MotionMeteringStatsData* data, MotionEstimationOutput* out)` – Log „Inputs: sensor_id=%d,
  frame_readout_time_ms=%.2f, exposure_time_ms=%.2f, gain_applied_so_far=%.2f"; schreibt 16×12-Bewegungskarte.

---

## 7. Offene Punkte / Unsicherheiten

1. `sensor_id` der Oriole-Front: 1 sehr wahrscheinlich, nicht am laufenden Android verifiziert
   (libg3a-Mapper v:0x616330 nutzt eigene Sensortyp-IDs, deren Zuordnung offen ist).
2. Semantik der HalAeStats-Mengen A/B (Sättigungsschwelle des ISP) und ob die Lyric-Statistik
   schwarzwertbereinigt ist – aus dem Code nur gefolgert. Empfohlene Gittergröße 64×48 = Vermutung.
3. `viewfinder_display_tet`: genaue Herkunft in libg3a nicht verfolgt (libg3a v:0x6abcf0, s0).
4. HalFaceInfo +0x0c/+0x10 unbekannt (bei face_count = 0 egal); Koordinatenbezug der Rects/
   Faces (normiert auf Statistikbild vermutet).
5. SensorInfo-Gesamtgröße (≥ 0x24); nur Felder bis 0x20 werden gelesen – Struktur mit 0x28 Byte
   anlegen und Rest 0 setzen.
6. `ExposureFactorizationOverrides.max_motion_blur_rel` – Einheit (×80) nur gefolgert.
7. Welche Ausgabe libg3a an den Sensor gibt (final vs. ideal, short vs. long) ist nicht Teil
   dieser Analyse. HDR+-Logik: short = Lichter schützen, long = gewünschte Gesamthelligkeit;
   ohne HDR-Tonemapping führt long zu ausgefressenen Lichtern, short zu dunklem Bild
   (Brücke: Sensor auf short, Tonkurve/Gain ≈ long/short – Vermutung zur Nutzung).
8. Laufzeitkosten (AeTrainingDatabase-Suche je Aufruf) unbekannt – am Gerät messen.
