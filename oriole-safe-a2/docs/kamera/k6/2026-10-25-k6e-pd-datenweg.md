# K.6e – PD-Datenweg, PD-Pufferformat und PDAF-Kalibrierung der GN1 (REA der Kamera-HAL), 2026-10-25

Quelle: `liblyric_hwl.so` (Stock-APEX), Ghidra-Projekt `quellen/ghidra-lyric` (Baurechner). Adressen `FUN_…` =
Ghidra-Adresse (Datei-VA + 0x100000), Datenadressen „VA“ = Datei-VA (wie im K.6d-Bericht). Dekompilate unter
`quellen/ghidra-lyric/k6e-a … k6e-f`, Übersicht `k6e-INDEX.txt`. Nur statische Analyse.

## 0. Kurzfassung

1. **Android schreibt die PD-Daten der GN1 nicht über den PDP, sondern über denselben CSIS-WDMA wie das Bild, auf
   dessen logischem Kanal 1** (DMA-Instanz + 0x100). Bild (Kanal 0) und PD (Kanal 1) laufen gleichzeitig, beide im
   selben DMA-Format (RAW10 → `fmt` 7). [belegt]
2. Unser Treiber programmiert bisher nur DMA-Kanal 0. Die HAL setzt im WDMA-Grundzustand **immer** `fmt`/`resol` von
   DMA-Kanal 1, sobald der Sensormodus PD auf CSIS-Kanal 1 hat – auch ohne PD-Puffer. Das ist der naheliegende
   Unterschied zu unserem 8-Bit-Befund. [Registerfolge belegt, Wirkung auf die 8 Bit Vermutung]
3. PD-Puffer: 4064 × 768 (Vollmodus), 10 Bit, je Zeile 2032 Paare (L/R horizontal verschränkt), jede PD-Zeile steht für
   4 Bayer-Zeilen. [Maße belegt, Paarbildung belegt über Faktoren, Reihenfolge L/R offen]
4. Kalibrierung „gargoyle-nagual“ (Layout A, passt zum Gerät): **keine PDAF-Gain-Maps im Flash**, nur **DCC 8 × 6**
   (1 Eintrag, Karten bei Byte 0x7C4/0x824/0x884, u16 big-endian / 4,0). Die gewölbte Tabelle 4 × 13 × 17 bei
   0x0B8…0x79F ist die **Objektiv-Schattierung (LSC)**, gelesen von `lens_shading.cc`. [belegt]
5. Vorschau in der Google-Kamera: Sensormodus **FULL_4_3_FULL_15_30FPS** (4080 × 3072, PD 4064 × 768). Der
   2×2-Binning-Modus 2032 × 1536 (PD 2016 × 384) ist nur für Fremd-Apps (`*_3P`) und Hochbildraten-Video. [belegt]

## 1. Datenweg der PD-Daten

### 1.1 Wer schreibt den PD-Puffer [belegt]

- `CameraInterfaceNode` (`camera_interface_node.cc`, `FUN_012564d0`) hat die Ausgänge `raw_otf_set`, `raw_bayer_dma`,
  **`raw_dual_pd_dma`**, `raw_vertical_pd_dma`, `raw_sparse_pd_dma`. Prüfungen dort:
  „Raw Bayer DMA output format and PD DMA output format should be the same.“ (Pflicht für Chip-Revision ≤ 4) und
  „Raw dual PD DMA output must be enabled if Raw vertical PD DMA output is enabled“.
- `CsiDriver` Acquire (`FUN_0102b290`): „Acquire pd dma output but missing pd format“ und **„Acquire pd dma output but
  required usage didn't contain csis wdma“** → der PD-DMA ist der **CSIS-WDMA**. Außerdem: „Both UsageMask::kCsiWdma and
  UsageMask::kPdpWdma cannot be true currently“ – CSIS-WDMA und PDP-WDMA schließen sich aus.
- PD-DMA-Datentyp (`wdma+0xbb0`) = Bild-DMA-Datentyp (`wdma+0xbac`), falls gesetzt, sonst aus dem PD-Format
  (`FUN_0102f880`: HAL RAW10 0x25 → **7**, RAW16 0x20 → 6 bzw. 0x1E). Stellen: Datei-VA 0xf2bef8, 0xf2d0d4, 0xf2d2dc.
- Der „raw dual PD buffer“ für `PhaseDetectionEngineGoogPdaf::ProcessRawDualPdBuffer_PdafFrameToDefocus`
  (`FUN_00fda040`) ist dieser CSIS-WDMA-Puffer. Daneben kann G3AA PD per **Input-DMA** lesen (`g3aa_driver.cc`
  `FUN_01063740`: „PDAF Input-DMA is expected to be enabled“, Kontext-Log `FUN_010a6110` „PDAF {}-{} at {}x{}“ mit
  „RDMA“/„OTF“) → Hardware-Statistik → `ProcessDualPdIntermediateStats_PdafPackedStatsToDefocus`. Welcher der beiden
  Wege zur Laufzeit gewählt wird (`hardware_pd_group`/`software_pd_group`), ist hier nicht aufgelöst. [Vermutung: beide
  lesen denselben CSIS-WDMA-PD-Puffer]

### 1.2 CSIS-Link (`FUN_01036dc0`, `csi_context.cc`) [belegt]

Die Sensor-Info des Modus wird als Block (0x11E Byte ab Anforderung+0x7FC) in den Kontext kopiert (`FUN_0102b290`
memcpy → `FUN_01034280` memcpy nach ctx+0xb0). Darin: Bild {B, H, VC, DT} ab ctx+0xEC, **Sensor-PD {B, H, VC, DT}** ab
ctx+0x130 mit Gültig-Flag ctx+0x144. Für den Link werden daraus ctx+0x264 = **CSIS-Kanal 1**, ctx+0x268/0x26C =
PD-B/H, ctx+0x270 = PD-VC, ctx+0x274 = PD-DT, ctx+0x280 = PD aktiv.

ISP_CONFIG-Bitfelder (Setter `FUN_0105dXXX`): DATAFORMAT [7:2], Bit 8/9/10, PIXEL_MODE [13:12], [15:14], VC [20:16].

| Register (Link-Region) | PD aus | PD an (GN1 Vollmodus) |
|---|---|---|
| `isp_config_ch0` 0x40 | DT 0x2B, PIXEL_MODE 2, VC 0 → 0x000020AC | **unverändert** |
| `isp_resol_ch0` 0x44 | 4080 \| 3072<<16 | unverändert |
| `isp_config_ch1` 0x50 | DATAFORMAT 0x3F, PIXEL_MODE 2, VC 1 → 0x000120FC | **DT 0x2B, PIXEL_MODE 2, VC 1 → 0x000120AC** (Bit 8–10, [15:14] = 0) |
| `isp_resol_ch1` 0x54 | 0 | **4064 \| 768<<16 = 0x03000FE0** |
| `isp_config_ch2` 0x60 | 0x3F, PM 2, VC 2 (Embedded nur bei ctx+0x1A4) | gleich |
| `isp_config_ch3` 0x70 | 0x3F, PM 2, VC 3 (zweiter PD-Typ mit [15:14] = 2, für die GN1 nicht aktiv) | gleich |
| `csis_cmn_ctrl`, `lrte_config`, `dbg_option_suite`, `phy_cmn_ctrl` | wie K.3 | **unverändert** |

Ungenutzte Kanäle stehen bei der HAL auf VC 2/3 mit DATAFORMAT 0x3F (kein gültiger DT), nicht auf VC 31.

### 1.3 EBUF (`FUN_01036dc0`, Basis + Kamera·0x20) [belegt]

- `ebuf0_chid0_size` 0x24 = (Bildbreite/4) \| Höhe<<16 = 0x0C0003FC.
- **`ebuf0_chid1_size` 0x28 = (PD-Breite/4) \| PD-Höhe<<16 = 0x030003F8**, sobald der Modus PD hat (ctx+0x144); sonst 0.
- übrige EBUF-Register wie K.3 (`out_sync_ctrl` 0x2C, `ctrl_en` 1, Schwelle 0x42, `gen_fake_signal` 0).
- SYSREG (0x414…, 0x430…, 0x488, 0x500) ändert sich durch PD nicht; der PDP wird für den PD-DMA nicht gebraucht.

### 1.4 CSIS-WDMA, logischer Kanal 1 [belegt]

Jede DMA-Instanz hat vier logische Kanäle im Abstand **0x100** (Log „to enable WDMA(..) logical channel(..)“):
Kanal 0 Bild, **Kanal 1 PD** („pd dma data type must be set“), Kanal 2 Embedded, Kanal 3 Bildstatistik bzw. Sparse-PD.
Kanal-1-Teil gibt es nur für CSIS-WDMA-Instanzen (Index ≥ 6, 0x7000…0xA000).

Grundzustand beim Start (`FUN_0104e2f0`, `csi_wdma.cc`), B = Instanzbasis in der csis-dma-Region:

| Register | Wert |
|---|---|
| `data_ctrl` B+0x400 | 0 |
| `ch0_ctrl` B+0x000 | 1, dann `ch0_fmt` B+0x004 = 7 (ZSL-Instanzen 0x1E), dann `ch0_ctrl` = 0 |
| **`ch1_fmt` B+0x104** | **PD-DMA-Typ [4:0] = 7**, Bit 5/6/7 = 0 – nur wenn ctx+0x280 und ctx+0x264 == 1 |
| **`ch1_resol` B+0x1A4** | **[14:0] = PD-Breite (4064)**, [29:16] = 0 |
| `ch3_fmt`/`ch3_resol` B+0x304/0x3A4 | nur bei zweitem PD-Strom (ctx+0x1EC), GN1 nicht |

Je Bild (`FUN_01046a10`), Kanal 1 wie Kanal 0 mit Basis +0x100: `stride` B+0x1A8 = Pufferstride, ADDR1..32
B+0x110…0x18C, `skip` B+0x108, `skip_seq` B+0x10C, `fmt` B+0x104, `fcntseq` B+0x1B0, `ctrl` B+0x100
(ENABLE | UPDT_PTR_EN | UPDT_SKIPPTR …, bei einem Puffer 0xF83). `resol` wird je Bild nicht neu geschrieben.

## 2. Format des PD-Puffers

| Größe | Wert | Beleg |
|---|---|---|
| Vollmodus (Modus 0) | **4064 × 768** | Modustabelle (K.6-Sensorbericht), Paketmonitor VC 1/DT 0x2B |
| 16:9-Modus 1 | 4064 × 572 | Modustabelle |
| Binning-Modi 2/3 | 2016 × 284 / **2016 × 384** | Modustabelle |
| Bittiefe | 10 Bit (Engine prüft `pd_pixel_bit_depth == 10`) | `FUN_00fd5cf0`, `FUN_00ca5a30` |
| DMA-Packung | wie das Bild (`fmt` 7 = RAW10) | §1.1 |
| Stride | Pufferstride (RAW10: 4064·10/8 = 5080 Byte, Ausrichtung wie beim Bild) | `FUN_01046a10` schreibt den Allokationsstride [Zahl abgeleitet] |
| Paare | `kDownsampledWidth` = PD-Breite/2 = **2032** | `FUN_00fd5cf0` |
| Bezug zum Bild | `full_frame_pd_width` = Bayer-Breite/2, `full_frame_pd_height` = Bayer-Höhe/4 | `FUN_00fd5cf0` |
| G3AA-Konstanten | `kG3aaLmpPdafImageWidthInterleaveFactor` = 2, Höhenfaktor 4 | `FUN_010da260` (×0,5 / ×0,25) |

Folgerung [Vermutung, gestützt durch Faktor 2 „Interleave“]: In jeder PD-Zeile stehen je PD-Ort zwei Werte (L und R)
nebeneinander. Welcher zuerst kommt und welche Bayer-Farbe die PD-Werte haben, steckt in `libgoog_pdaf2_core.so`
(Paralleluntersuchung).

## 3. PDAF-Kalibrierung

### 3.1 Parser `eeprom_parsers/pdaf.cc` (`FUN_00e25840`) [belegt]

Layout-Struktur (u32-Wörter): [1]/[2] Gain-Map-Breite/-Höhe, [3]/[4] Offset linke/rechte Gain-Map, [5] Wertgröße 1/2,
[6] Teiler, [8] Spiegeln erlaubt, [9] **Gain-Maps vorhanden**, [10]/[11] **DCC-Breite/-Höhe**, [12]/[14] Zeiger/Anzahl
DCC-Einträge (je 9 Wörter: Entfernung (float), Offset Karte 1–4, Prüfsummenbereich, Prüfsummen-Schalter), [16] **DCC-Teiler**
(float), [17…19]/[20] Prüfsumme der Gain-Maps. Karten: u16 **big-endian** (`FUN_00e28570`), Wert/Teiler; Karte 2 als
s16; Spiegeln je nach Sensor-Orientierung (Geräte-Feld +0x60: 1/3 waagrecht, 2/3 senkrecht). Golden-Daten können DCC
ersetzen („Replacing DCC … with golden data“). Dump-Namen (`FUN_00e1f610`): Left/Right GainMap, DCC Slope/Offset/
Error(/Intercept) Map.

### 3.2 Layout „gargoyle-nagual“ [Werte belegt]

Layout-Einträge VA 0x13a8550 (A) und 0x13a8c60 (B) sind für PDAF/LSC identisch; 0x13a9370 (C) liegt 8 Byte früher.
Das Gerät passt zu A/B (LSC beginnt bei 0x0B8 mit 0x0064, AF-Werte aus K.6d §11).

| Teil | A/B | C |
|---|---|---|
| PDAF-Gain-Maps | **nicht vorhanden** ([9] = 0) | nicht vorhanden |
| DCC | 8 × 6, 1 Eintrag (Entfernung 0), Karten **0x7C4 / 0x824 / 0x884**, Karte 4 fehlt, Teiler **4,0**, keine Prüfsumme | 0x7BC / 0x81C / 0x87C |
| LSC (`lens_shading.cc`, `FUN_00e2b850`) | +0 = 0xFA0, **17 × 13**, 4 Kanäle bei **0x0B8 / 0x272 / 0x42C / 0x5E6** (je 0x1BA Byte), +0x24 = 3, Bezugsfeld 4080 × 3072 | 0x0B0 / 0x26A / 0x424 / 0x5DE |

Die 4 × 13 × 17-Tabelle (0x0B8…0x79F) ist damit die **Schattierungskalibrierung je Bayer-Kanal**, keine PDAF-Gain-Map.
Werte sind am Rand klein (0x64) und in der Mitte groß → vermutlich Flatfield-Helligkeit, Verstärkung = Mitte/Wert
[Vermutung; Kanalreihenfolge und Bedeutung von +0x24 = 3 offen].

Gerät (Auszug `lc-dump-1.txt`): erste DCC-Karte ab 0x7C4, erste Zeile 0x036C 0x02CF 0x0267 0x023C 0x023F 0x0270
0x02B8 0x037B (÷ 4 ≈ 219 … 143 … 223, zur Mitte hin kleiner). Karten 2/3 (0x824…0x8E3 = Flash-Wort 0x2409…0x2438)
sind noch nicht ausgelesen.

### 3.3 Übergabe an die PDAF-Bibliothek [belegt]

`FUN_00fd5cf0` (goog_pdaf-Engine): **„Empty dcc slope map is invalid.“** – die Slope-Karte ist Pflicht, die zweite Karte
(Offset) optional (Schalter). Übergeben werden DCC-Breite/-Höhe (8/6), Slope- und Offset-Karte als float, Binning-Faktor,
PD-Strom-Höhe, `kDownsampledWidth`, Bittiefe 10. Gain-Maps werden auf diesem Weg nicht übergeben.

## 4. Sensormodus für Vorschau mit PDAF [belegt]

Fallback-Tabelle (`slider_fallback_map`, Sensor 7 = nagual): VIEWFINDER, VIEWFINDER_TORCH, VIEWFINDER_NIGHTSIGHT,
SNAPSHOT → **FULL_4_3_FULL_15_30FPS**; kanonischer Viewfinder FULL_16_9_720P_30FPS (16:9-Vollmodus);
BINNING2X2_4_3_FULL_15_30FPS nur für `*_3P` (Fremd-Apps), BINNING2X2_16_9_* für 60–240-fps-Video. Jeder GN1-Modus
liefert PD (Modustabelle); unsere Modustabellen schalten PD bereits ein (VC 1, DT 0x2B am Paketmonitor), eigene
PD-Register sind nicht nötig.

## 5. Folgerung für unseren CSIS-Treiber

Zu probieren (vor Sensorstart, Link der GN1, Instanz B der CSIS-WDMA):

1. Link: `isp_config_ch1` = 0x000120AC, `isp_resol_ch1` = 0x03000FE0; ch2/ch3 wie HAL (0x000220FC / 0x000320FC)
   oder vorerst VC 31.
2. EBUF: `chid1_size` = 0x030003F8 (Binning-Modus: 2016/4 \| 384<<16 = 0x018001F8).
3. WDMA-Grundzustand: `data_ctrl` = 0; **`ch1_fmt` (B+0x104) = 7, `ch1_resol` (B+0x1A4) = 4064** – auch wenn kein
   PD-Puffer genutzt wird.
4. PD-Puffer: `ch1_stride` (B+0x1A8) = 5080 (bzw. Bildregel), ADDR (B+0x110…), `skip` 0x80000000, `skip_seq`
   0x00010000, `fcntseq` 1, zuletzt `ch1_ctrl` (B+0x100) = 0xF83; bei jedem Bild wie Kanal 0 nachladen.
5. Erwartung: Bild in Kanal 0 und PD in Kanal 1 beide RAW10, kein `WRONG_CONFIG`. Prüfen: Bild-Schwarzwert 64 ohne
   Überlauf bei 256; PD-Puffer 768 Zeilen × 5080 Byte, Paare L/R.
6. Gegenprobe, falls weiter 8 Bit: nur Schritt 3 ohne Puffer (Kanal 1 bleibt aus) → zeigt, ob der Reset-Wert von
   `ch1_fmt` die Ursache war.

Bewusste Abweichung bleibt erlaubt: Kanal 1 auf VC 31, solange PD nicht gebraucht wird.

## 6. Offen

- Ob `ch1_fmt`/`ch1_resol` den 8-Bit-Effekt beheben (Gerätetest).
- L/R-Reihenfolge und Farbe der PD-Werte (`libgoog_pdaf2_core.so`, Parallelauftrag).
- Laufzeitwahl Hardware-G3AA-Statistik vs. Software-PDLib; Inhalt der Golden-Datei
  `slider_rear_nagual_normal_golden_sensor_factory_calibration_data.binarypb` (DCC-Ersatz).
- Sensor-Orientierung der GN1 für das Spiegeln der DCC-Karten (Geräte-Feld +0x60).
- DCC-Karten 2/3 vom Gerät lesen (Flash-Wort 0x2409…0x2438); Bedeutung der Karten 1–3 nur über die Dump-Reihenfolge
  (Slope, Offset, Error) zugeordnet.
- Kanalreihenfolge der LSC-Tabelle und Feld +0x24 = 3; Abgleich mit Androids LSC-Weg (`lens_shading.cc` gegen
  `lsc_nagual.json`).
- Bedeutung von `ch0_ctrl` = 1 → `fmt` → `ctrl` = 0 im Grundzustand.

## 7. Funktionsübersicht

| Adresse | Inhalt |
|---|---|
| `FUN_0102b290` | CsiDriver Acquire: Nutzungsmasken, PD-DMA-Typ, Sensor-Info → Kontext |
| `FUN_01034280` | CsiContext Init (memcpy 0x1E8 → ctx+0xB0) |
| `FUN_0102f880` | HAL-Format → DMA-Typ (0x25 → 7, 0x20 → 6/0x1E) |
| `FUN_01036dc0` | Link + EBUF (ch1 = PD, chid1_size) |
| `FUN_0104e2f0` | WDMA-Grundzustand inkl. Kanal 1/3 |
| `FUN_01046a10` | WDMA je Bild (Kanäle 0–3) |
| `FUN_012564d0` | CameraInterfaceNode (raw_dual_pd_dma) |
| `FUN_01063740`, `FUN_010a6110`, `FUN_010da260` | G3AA PDAF Input-DMA, Kontext, Fensterrechnung |
| `FUN_00fd5cf0`, `FUN_00fda040` | goog_pdaf-Engine Init, ProcessRawDualPdBuffer |
| `FUN_00e25840`, `FUN_00e28170`, `FUN_00e28570`, `FUN_00e1f610` | pdaf.cc-Parser, DCC-Leser, u16 BE, Dump |
| `FUN_00e2b850` | lens_shading.cc-Parser |
