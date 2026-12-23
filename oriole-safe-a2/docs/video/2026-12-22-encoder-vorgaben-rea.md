# Videocodec MFC: Encoder-Vorgaben aus Androids Codec2-HAL (REA), 2026-12-22

Welche Einstellungen gibt Android auf dem Pixel 6 an den MFC-Encoder? Quelle sind die Bibliotheken
`libExynosC2{H264,Hevc,Vp8,Vp9}Enc.so` aus dem Vendor-Abbild (`CP3A.261005.002.A1`), gegengelesen mit
Androids Kerneltreiber (`soc-gs/drivers/media/platform/exynos/mfc`) und `gs101-mfc.dtsi`.

**Sicherheit der Angaben:**

- **sicher** = im Maschinencode gelesen. Die Startwerte aller vier Codecs und die Wirkung der
  Bitratenmodi sind zusätzlich durch Ausführen des Codes in einem Emulator (Unicorn) belegt.
- **geschlossen** = aus AOSP, Kernelkommentaren oder Zusammenhang gefolgert.
- **Am Gerät ist nichts geprüft** (Handy nicht startbar). Was die Firmware aus den Werten macht, ist
  nirgends belegt.

Adressen gelten für `libExynosC2H264Enc.so`, wenn nichts anderes dabeisteht. Der gemeinsame Teil
(`ExynosVideoCodecEnc`, `Codec_OSAL_*`, `MFC_Encoder_*`) steckt in allen vier Bibliotheken, an anderen
Adressen. „MFC51“, „MFC90“ usw. in den Reglernamen sind Androids Schreibweise.

## So kommen die Werte zum Treiber

1. `srcSetup` (0xf2340) füllt eine Struktur mit festen Vorgaben (`set<Codec>DefaultConfig`).
2. `set<Codec>StaticConfig` überschreibt, was App oder Framework vor dem Start gesetzt haben.
3. Alles geht in **einem** `VIDIOC_S_EXT_CTRLS` hinaus (`Codec_OSAL_SetControls` 0x100eb0).
4. `applyConfig` (0xf2740) schickt danach Einzelregler (Bitrate, Bildrate, I-Abstand, QP-Grenzen …),
   auch im laufenden Betrieb.

Die Codec2-Schicht hat eigene Vorgaben, schickt beim Start von sich aus aber nur fünf Dinge
(`EncComponent::onSetup` 0x6dbf0): **Profil/Level, Farbbeschreibung, QP-Bereich, Average-QP und
Mindestqualität.** Alle anderen gelten erst, wenn jemand sie setzt; sonst zählt die Struktur. Bitrate,
Bildrate, I-Abstand und Bitratenmodus setzt das Android-Framework normalerweise immer (geschlossen).

Die Spalte **Wert** unten ist deshalb der Wert, der bei einer normalen Aufnahme wirklich ankommt.

## H.264

Fundstelle, wenn nicht anders genannt: `setH264DefaultConfig` 0xe9840 → `SetControls`. Alle Werte sicher.

### QP und Ratensteuerung

| Regler | Wert | Bemerkung |
|---|---|---|
| `H264_I/P/B_FRAME_QP` | **29 / 30 / 32** | Start-QP |
| `H264_MIN_QP` / `MAX_QP` | **5 / 50** | I-Bilder; Struktur und Codec2-Vorgabe gleich |
| `H264_MIN_QP_P/_B`, `MAX_QP_P/_B` | **5 / 50** | 0x9920cf, 0x9920c9, 0x9920d8, 0x9920d5 |
| `FRAME_RC_ENABLE`, `MB_RC_ENABLE` | **1, 1** | beide 0 nur bei „RC aus“ |
| `RC_REACTION_COEFF` | **100** (VBR, Standard), **10** (CBR) | siehe „Bitratenmodi“ |
| `RC_PVC_ENABLE` | 0 | |
| `H264_ADAPTIVE_RC_DARK/SMOOTH/STATIC/ACTIVITY` | 1 / 1 / 1 / 1 | |
| `FRAME_SKIP_MODE` | 0 | 1 (Level-Grenze) nur bei CBR-FD |
| `VBV_SIZE` | 0 | auch mit Bitrate kein eigener Wert |
| `CONFIG_QP_ENABLE` / `CONFIG_QP` | 0 / 29 | |
| `DROP_CONTROL` | 0 | |
| `ROI_ENABLE` | 0 | |
| Anteil Intra (`RATIO_OF_INTRA` 0x9920c6) | nicht gesetzt | Codec2-Vorgabe 0; der Kernel nutzt ihn nur bei Reaktion ≤ 5 |
| Zwei-Pass (0x992110, 0x992104) | nicht gesetzt | nur mit „high-quality“ bzw. gewichteter Vorhersage |
| `MIN_QUALITY` 0x9920ba | nur wenn ≠ 0 | siehe „Offen“ |
| `AVERAGE_QP` 0x992022 | wird gelesen | nur Rückmeldung an die App |

### GOP und Referenzen

| Regler | Wert | Bemerkung |
|---|---|---|
| `GOP_SIZE` | **I-Abstand × Bildrate** | Struktur 30; Codec2 rechnet `max(1, Abstand[s] × fps + 0,5)` (`cnvSyncFramePeriod` 0x6aba0), Codec2-Vorgabe 1 s; „unendlich“ → 0 = nur das erste Bild I |
| `GOP_CTRL` 0x992023 | **1** | **immer** (`Set_GopMode` 0x1065b0): GOP-Größe zählt B-Bilder mit |
| `GOP_CLOSURE` | 1 | |
| `B_FRAMES` | **0** | über den GOP-Parameter höchstens 2 |
| `H264_NUM_REF_PIC_FOR_P` | **1** | |
| `H264_NUM_OF_LTR` | 0 | |
| `H264_HIERARCHICAL_CODING` / Typ / Schichten | 0 / 1 (P) / 0 | QP je Schicht 29; höchstens 7 Schichten |
| adaptive GOP 0x992105, Sub-GOP 0x99210b | nicht gesetzt | aus |
| `CYCLIC_INTRA_REFRESH_MB` | 0 | gesetzt: (Breite/16)·(Höhe/16) / Periode |

### Werkzeuge und Header

| Regler | Wert | Bemerkung |
|---|---|---|
| `H264_PROFILE` | **4 (High)** | Struktur 1 (Constrained Baseline), Codec2 schickt aber immer Profil/Level; Vorgabe High (Konstruktor 0x812b0) |
| `H264_LEVEL` | **kleinster passender**, höchstens 5.2 | Tabelle unten; Struktur 15 (= 5.1) |
| `H264_ENTROPY_MODE` | **1 (CABAC)** | siehe Hinweis |
| `H264_8X8_TRANSFORM` | **1** | |
| `H264_LOOP_FILTER_MODE` / Alpha / Beta | 0 (an) / 0 / 0 | |
| `HEADER_MODE` | **0 (getrennt)** | SPS/PPS in eigenem Puffer |
| `PREPEND_SPSPPS_TO_IDR` 0x99202e | nicht gesetzt | nur auf Wunsch der App |
| `MULTI_SLICE_MODE` | 0 | Max-MB 1 und Max-Bytes 2800 dann ohne Wirkung |
| `H264_VUI_SAR_*` | alle 0 | |
| `H264_VUI_RESTRICTION_ENABLE` 0x99206a | **1** | |
| `CHROMA_QP_OFFSET_CB/CR` | 0 / 0 | |
| gewichtete Vorhersage 0x9920c4 | nicht gesetzt | aus |
| Interlace, FMO, ASO, SEI-Frame-Packing | 0 | |

**Baseline und CABAC:** Android schickt auch bei (Constrained) Baseline CABAC = 1, solange die App keine
Entropie vorgibt; ab Main setzt `setH264StaticConfig` (0xe9a00) CABAC ausdrücklich. Der Kernel ändert das
nicht. Baseline erlaubt kein CABAC, also korrigiert es vermutlich die Firmware (**geschlossen**). Im
eigenen Treiber bei Baseline besser selbst CAVLC und 8x8-Transform 0 setzen.

### Level (sicher; Tabelle 0x293b0, `ProfileLevelSetter` 0x98680)

Auch wenn die App ein höheres Level nennt, nimmt der HAL das kleinste, das zu Bildgröße, Rate und Bitrate
passt.

| Level | MB/s | MB je Bild | Bitrate | | Level | MB/s | MB je Bild | Bitrate |
|---|---|---|---|---|---|---|---|---|
| 1 | 1485 | 99 | 64 k | | 3.1 | 108000 | 3600 | 14 M |
| 1.1 | 3000 | 396 | 192 k | | 3.2 | 216000 | 5120 | 20 M |
| 1.2 | 6000 | 396 | 384 k | | 4 | 245760 | 8192 | 20 M |
| 1.3 | 11880 | 396 | 768 k | | 4.1 | 245760 | 8192 | 50 M |
| 2 | 11880 | 396 | 2 M | | 4.2 | 522240 | 8704 | 50 M |
| 2.1 | 19800 | 792 | 4 M | | 5 | 589824 | 22080 | 135 M |
| 2.2 | 20250 | 1620 | 4 M | | 5.1 | 983040 | 36864 | 240 M |
| 3 | 40500 | 1620 | 10 M | | 5.2 | 2073600 | 36864 | 240 M |

Beispiele: 1080p30 mit 22 Mbit/s → 4.1, 1080p60 mit 33 Mbit/s → 4.2, 4K30 mit 48 Mbit/s → 5.1, 4K60 → 5.2.

## HEVC

Fundstelle, wenn nicht anders genannt: `setHevcDefaultConfig` 0xea950 (in `libExynosC2HevcEnc.so` 0xe22b0).
Alle Werte sicher.

### QP, Ratensteuerung, GOP

| Regler | Wert | Bemerkung |
|---|---|---|
| `HEVC_I/P/B_FRAME_QP` | **29 / 30 / 32** | |
| `HEVC_MIN_QP` / `MAX_QP`, auch `_P`, `_B` | **0 / 50** | **anders als H.264:** Struktur 5/50, Codec2 schickt beim Start aber 0–50 |
| erlaubter Bereich | 0–51, bei 10 Bit −12–51 | Begrenzung in `SetControls` |
| `FRAME_RC_ENABLE`, `MB_RC_ENABLE` | 1, 1 | |
| `RC_REACTION_COEFF` | **100** (VBR, Standard), **9** (CBR) | |
| `RC_PVC_ENABLE`, `FRAME_SKIP_MODE`, `VBV_SIZE`, `DROP_CONTROL`, `ROI_ENABLE` | 0 | |
| `HEVC_ADAPTIVE_RC_DARK/SMOOTH/STATIC/ACTIVITY` | 1 / 1 / 1 / 1 | |
| `GOP_SIZE`, `GOP_CTRL` | wie H.264 | |
| `HEVC_REFRESH_TYPE` / `_PERIOD` | **2 (IDR) / 0** | Bedeutung von 2 geschlossen (V4L2-Menü) |
| `B_FRAMES` | 0 | |
| `HEVC_REF_NUMBER_FOR_PFRAMES` | **1** | Codec2-Vorgabe 2, wird aber nicht von selbst geschickt |
| `HEVC_GENERAL_PB_ENABLE` | **0** | |
| `HEVC_LTR_ENABLE`, `USER_REF`, `STORE_REF` | 0 | |
| `HEVC_HIERARCHICAL_QP_ENABLE` / Typ / Schichten | 0 / 1 / 0 | QP je Schicht 29 |
| Sub-GOP 0x99210d, adaptive GOP | nicht gesetzt | aus |

### Werkzeuge und Header

| Regler | Wert |
|---|---|
| `HEVC_PROFILE` | **0 (Main)**; 10-Bit-Quelle erzwingt **3 (Main 10)** |
| `HEVC_LEVEL` | **kleinster passender**, Wert = 10 × Level (51 = 5.1), höchstens 6 |
| `HEVC_TIER_FLAG` | **0 (Main)**; 1 nur, wenn die App ein High-Tier-Level nennt |
| `HEVC_MAX_PARTITION_DEPTH` | **1** |
| `HEVC_LF_DISABLE` | 0 (Filter an) |
| `HEVC_LF_SLICE_BOUNDARY` | **1** |
| `HEVC_LF_TC_OFFSET_DIV2`, `HEVC_LF_BETA_OFFSET_DIV2` | 0, 0 |
| `HEVC_CONST_INTRA_PRED_ENABLE` | 0 |
| `HEVC_STRONG_SMOTHING_FLAG` | **1** |
| `HEVC_DISABLE_TMV_PREDICTION` | 0 (TMV an) |
| `HEVC_DISABLE_INTRA_PU_SPLIT` | 0 |
| `HEVC_MAX_NUM_MERGE_MV_MINUS1` | **4** |
| `HEVC_TEMPORAL_ID_ENABLE` | **1** |
| `HEVC_SIGN_DATA_HIDING` | **1** |
| `HEVC_WAVEFRONT_ENABLE`, `HEVC_LOSSLESS_CU_ENABLE` | 0, 0 |
| `CHROMA_QP_OFFSET_CB/CR` | 0 / 0 |
| `HEADER_MODE` | 0 (getrennt) |
| `HEVC_PREPEND_SPSPPS_TO_IDR` 0x992099 | nicht gesetzt |

Main 10 wird bei den HAL-Formaten 0x2b, 0x36, 0x126 und 0x129 erzwungen (`ProfileLevelSetter`, Hevc-Bibliothek
0x93a30).

### Level (sicher; Hevc-Bibliothek, Tabelle 0x28d90)

Ausgewählt wird nur innerhalb des Tiers der Vorgabe (Main).

| Level | Abtastwerte/s | Bildgröße | Main-Tier | High-Tier |
|---|---|---|---|---|
| 1 | 552960 | 36864 | 128 k | – |
| 2 | 3686400 | 122880 | 1,5 M | – |
| 2.1 | 7372800 | 245760 | 3 M | – |
| 3 | 16588800 | 552960 | 6 M | – |
| 3.1 | 33177600 | 983040 | 10 M | – |
| 4 | 66846720 | 2228224 | 12 M | 30 M |
| 4.1 | 133693440 | 2228224 | 20 M | 50 M |
| 5 | 267386880 | 8912896 | 25 M | 100 M |
| 5.1 | 534773760 | 8912896 | 40 M | 160 M |
| 5.2 | 1069547520 | 8912896 | 60 M | 240 M |
| 6 | 1069547520 | 35651584 | 60 M | 240 M |

## Bitratenmodi (sicher, emuliert)

`makeBitrateModeParam` (0xa2930) → `set<Codec>StaticConfig`. **Standard ohne Angabe ist VBR** (bei H.264 und
HEVC gelesen; bei VP8/VP9 nicht einzeln geprüft).

| Android-Modus | RC Bild/MB | Reaktion H.264 | HEVC | VP8/VP9 | sonst |
|---|---|---|---|---|---|
| **VBR** | 1/1 | **100** | **100** | **200** | |
| **CBR** | 1/1 | **10** | **9** | **9** | |
| CBR-FD | 1/1 | 5 | 5 | – | `FRAME_SKIP_MODE` 1, feste Slices |
| CQ | **0/0** | – | – | – | QP fest, siehe unten |
| Videotelefonie des Herstellers (`vt-call`) | 1/1 | 5 | 5 | – | feste Slices |
| WFD | 1/1 | 6 | 6 | – | |
| VBR „bit save“ | 1/1 | 15 | 15 | – | |

- „Feste Slices“ wirkt nur, wenn die App Slices eingeschaltet hat (`MULTI_SLICE_MODE` 4).
- Kernel (`mfc_core_enc_param.c`): Reaktion ≤ 5 → `CBR_I_LIMIT`, ≤ 10 → `CBR_FIX`, darüber VBR.
- **CQ gibt es nur bei HEVC:** QP für I, P und B = 51 − Qualität·51/100 (ganzzahlig, `cnvQuality`,
  Hevc-Bibliothek 0x937c0); Vorgabe Qualität 57 → **QP 22**.

**Echtzeit und Videotelefonie:** Ein eigenes Profil dafür gibt es nicht. Gewöhnliche Apps (WebRTC) landen mit
CBR bei Reaktion 10 bzw. 9; alles andere bleibt wie bei der Aufnahme. `vt-call` und die Skype-Regler wirken
nur, wenn eine App sie ausdrücklich setzt.

## VP8 und VP9

`setVp8DefaultConfig` 0xec090, `setVp9DefaultConfig` 0xec7a0. Alle Werte sicher.

| Bedeutung | VP8 | VP9 |
|---|---|---|
| Start-QP I / P | **37 / 40** | **90 / 100** |
| QP-Bereich (I und P) am Treiber | **2 – 127** | **8 – 255** |
| QP-Bereich in Android-Zählung | 2 – 63, per Tabelle umgesetzt | 2 – 63, per Tabelle umgesetzt |
| Reaktion VBR / CBR | 200 / 9 | 200 / 9 |
| RC Bild / MB | 1 / 1 | 1 / 1 |
| `GOP_SIZE` in der Struktur | 0, vom I-Abstand ersetzt | 0, vom I-Abstand ersetzt |
| `VERSION` | 0 | **1** (Feld heißt im HAL „Vp9Profile“) |
| Referenzen für P | 1 | 1 |
| `GOLDEN_FRAMESEL` | 0 | 0 |
| Golden-Periode | nicht geschickt | **30** (`GF_REFRESH_PERIOD`) |
| Schichten, Hierarchie-QP | 0, 0 | 0, 0 |
| `NUM_OF_PARTITIONS` | 0 (= 1 Partition, geschlossen) | – |
| `FILTER_LEVEL` / `FILTER_SHARPNESS` | **28 / 6** | – |
| `RC_FIXED_TARGET_BIT` | **1** | – |
| `DISABLE_INTRA_MD4X4` | 0 | – |
| `MAX_PARTITION_DEPTH` | – | 0 |
| `DISABLE_INTRA_PU_SPLIT` | – | 0 |
| `DISABLE_IVF_HEADER` 0x9920b5 | nicht geschickt, Kernel-Vorgabe **1** | **1** (kein IVF-Kopf) |
| `HEADER_MODE`, VBV, Skip, PVC, Drop | 0 | 0 |

**IVF-Kopf:** Der Kernel schaltet ihn für VP8 und VP9 schon beim Öffnen ab (`mfc.c`, `ivf_header_disable = 1`,
Bit 12 im Encoder-Register, `mfc_core_enc_param.c`). Bei VP8 schickt der HAL den Regler deshalb gar nicht. Im
eigenen Treiber bei beiden Codecs setzen.

## Puffer, Header, Ende

| Punkt | Android | Fundstelle |
|---|---|---|
| `REQBUFS` Quelle und Ziel | **32 / 32**, DMABUF | `Setup_Inbuf` 0x106d70, `Setup_Outbuf` 0x107bc0 |
| Zielpuffer im Umlauf | anfangs **4**, bei Bedarf mehr | `ExynosVideoCodec`, `onCheckNeedMoreBuffer` 0xcae10 |
| Header-Puffer | erster Zielpuffer, Tag **0xC5D** (`HEADER_TAG`), wird vor dem ersten Bild als „CSD“ gemeldet | `Dequeue_Outbuf` 0x1082f0, `onProcessDone` 0xc9dc0 |
| Tags | `FRAME_TAG` 0x992006 je Quellbild, laufend 0–63 | `srcEnqueue` 0xf47f0 |
| Zeitstempel | Quellzeit in `v4l2_buffer.timestamp`, kommt am Ziel zurück | `Enqueue_Inbuf` 0x106fb0 |
| Ende | letztes Bild mit Flag `LAST_FRAME` (1<<31); leerer Puffer zusätzlich `EMPTY_DATA` (1<<30), Größe 0 | `EnqueueBuf` 0x1001a0 |
| Bildrate | der HAL misst den Abstand der Quellzeiten und setzt die gerundete Rate neu, sobald sie sich ändert (bis 480) | 0x992015 (H.264); HEVC, VP8, VP9 mit eigenem Regler |

`EMPTY_DATA` und `LAST_FRAME` sind Erweiterungen von Androids Treiber, in Mainline übernimmt das
`V4L2_ENC_CMD_STOP`.

**Größe des Zielpuffers** (`GetOutputSizeForEnc` 0xfacb0, sicher, nachgerechnet). `n` = Breite · Höhe,
`f` = 1 bei 8 Bit, 2 bei 10 Bit:

| Fläche | Größe in Byte |
|---|---|
| bis 8 294 399 | min(n·3f/2, 0x17bb000·f/4), mindestens 1 MiB |
| ab 8 294 400 (4K) | min(n·3f/4, 0x5eec000·f/8) |
| über 33 177 600 (8K) | n·3f/8 |

| Auflösung | 8 Bit | 10 Bit |
|---|---|---|
| bis 640×480 | 1 048 576 | 1 048 576 |
| 1280×720 | 1 382 400 | 2 764 800 |
| 1920×1080 | 3 110 400 | 6 220 800 |
| 1920×1088 | 3 133 440 | 6 266 880 |
| 2560×1440 | 5 529 600 | 11 059 200 |
| 3840×2160 | 6 220 800 | 12 441 600 |
| 4096×2176 | 6 684 672 | 13 369 344 |

## Farbe

| Regler | ID |
|---|---|
| Voller Bereich | 0x9920e5 |
| Primaries / Transfer / Matrix | 0x9920e6 / 0x9920e7 / 0x9920df |

- Die Werte sind ISO-Zahlen (H.264 Anhang E). Ohne Angabe ist die Codec2-Vorgabe „unspezifiziert“.
- Der Kernel schreibt Primaries, Transfer und Matrix nur in die VUI, wenn Primaries ≠ 0, Transfer ≠ 0 und
  Matrix ≠ 3 ist (`__mfc_set_video_signal_type`). VP9 bekommt nur den Farbraum, über das Primaries-Feld.
- **SBWC-Quellen** (nur genannt): HAL 0x131 → `N1S8` (8 Bit), 0x133 → `N1S1` (10 Bit), verlustbehaftet
  0x150/0x151 → `N1L8`, 0x170–0x172 → `N1L1`.

### RGB-Quellen

Umrechnung HAL-Format → FourCC: `getVideoFormat` 0xd4800, `Codec_OSAL_ColorFormatToPixelFormat` 0xfff90 (sicher,
emuliert). Letzte Spalte: Der HAL wandelt manche Formate schon vor dem MFC (`ActualFormatSetter` 0x9e410, sicher).

| HAL-Format | FourCC | Register | Bytes im Speicher | bei Android am MFC? |
|---|---|---|---|---|
| `RGBA_8888` (1) | `V4L2_PIX_FMT_RGB32X` | **12** | R, G, B, A | **ja, direkt** |
| `BGRA_8888` (5) | `V4L2_PIX_FMT_BGR32` | **13** | B, G, R, A | nein, vorher nach NV12 (0x123) gewandelt |
| Exynos `ARGB_8888` (0x108) | `V4L2_PIX_FMT_ARGB32` | **8** | A, R, G, B | nein, vorher nach NV12 gewandelt |
| `RGBX_8888` (2) | keine Zuordnung | – | R, G, B, X | nein, vorher nach NV12 gewandelt |
| `RGBA_1010102` (0x2b) | – | – | | nein, vorher nach NV12 oder P010 gewandelt |

- `RGB32` (11), `RGB24` (9) und `RGB565` (10) benutzt der HAL nie; ihre Byte-Folge ist hier nicht belegt.
- **Im Alltag belegt Android nur Register 12.** Die Folge R, G, B, A ergibt sich aus der Android-Definition von
  `RGBA_8888` (sicher). Für 13 steht die Zuordnung in der Tabelle, sie wird aber nicht benutzt. Für 8 stammt die
  Folge aus dem Kommentar in `mfc_hwfc_internal.h` (geschlossen).
- **Auch `RGBA_8888` wird vorher gewandelt, wenn der Farbraum nicht passt** (`cnvActualFormat` 0x9e560). Direkt
  gehen nur die Primärfarben unspezifiziert, BT.709, BT.601 und BT.2020 mit den Transfers unspezifiziert, linear,
  sRGB, SMPTE 170M, PQ und HLG, dazu die alten Kennungen 0x101–0x104, 0x200 und 0x201. Display P3 zum Beispiel
  wird gewandelt.

**Farbbeschreibung bei `RGBA_8888` ohne Vorgabe** (`getColorAspectsForRGB` 0xf6e70):

| Feld | Wert | Sicherheit |
|---|---|---|
| Bereich | **limited** | sicher |
| Primaries, Transfer, Matrix ohne jede Angabe | AOSP-Vorgabe nach Bildgröße: BT.601 bis SD, BT.709 bis 2K, BT.2020 darüber | Aufruf sicher, Grenzen geschlossen |
| nur Primaries bekannt (1 / 5, 6 / 9) | Matrix 1 / 6 / 9, Transfer 6 | sicher |
| nur Matrix bekannt (1 / 6 / 9, 10) | Primaries 1 / 6 / 9, Transfer 6 | sicher |

**Umrechnung RGB → YUV:** `gs101-mfc.dtsi` setzt `enc_rgb_csc_by_fw = <1>`. Der Kernel schreibt dann in
`MFC_REG_PIXEL_FORMAT` die Bits 7:6 = **3** (Firmware wählt die Matrix nach `E_VIDEO_SIGNAL_TYPE`) und Bit 8 =
Farbbereich. Darum muss `E_VIDEO_SIGNAL_TYPE` bei RGB immer gefüllt sein (`mfc_core_enc_param.c`, sicher).

## Für den eigenen Treiber

1. Vorgaben H.264: QP 29/30/32, Grenzen 5–50, High, CABAC, 8x8 an, 1 Referenz, keine B-Bilder, VBR mit
   Reaktion 100, CBR mit 10.
2. Vorgaben HEVC: QP 29/30/32, Grenzen 0–50, Main, Partitionstiefe 1, 1 Referenz, General-PB aus, Sign Hiding,
   Strong Smoothing und Temporal-ID an, 5 Merge-Kandidaten, CBR mit 9.
3. Level selbst als kleinstes passendes wählen.
4. `GOP_CTRL` = 1 fest setzen, `GOP_SIZE` = I-Abstand in Bildern. Androids Vorgabe ohne Angabe ist 1 s.
5. Baseline: CAVLC und 8x8 aus (Abweichung von Android, siehe oben).

## Offen

- **`MIN_QUALITY`:** Der HAL schickt den Wert nur, wenn er nicht 0 ist. AOSP setzt für Handgeräte vermutlich die
  Stufe „S_HANDHELD“ (geschlossen). Der Gerätebaum schaltet die Funktion ein (`min_quality_mode`). Nach dem
  Kernelkommentar wirkt sie bei H.264 und HEVC mit VBR.
- **Googles Kamera-App** kann eigene Werte setzen; sie wurde nicht untersucht. Bitraten aus
  `media_profiles_V1_0.xml` (H.264, hinten): 2160p60 72 M, 1080p60 33 M, 720p30 12 M, 480p30 6 M; vorne
  1080p30 22 M.
- Verhalten der Firmware: Baseline mit CABAC, RGB-Matrix.

Arbeitsdateien (privat, nicht im Repo): `quellen/c2enc-rea/`, dort `dekompilat/regler-*.txt` mit den
vollständigen Reglerlisten in Sendereihenfolge und `werkzeug/` mit dem Emulator.
