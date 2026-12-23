# LTM (lokale Tonwertanpassung) der Pixel-6-Kamera-HAL – Rechenweg, Register, Nachbau

Stand 2026-10-24. Ziel: Androids Bildwirkung der Frontkamera (IMX355, gs101/„whitechapel“) im GPU-Shader des
libcamera-Software-ISP nachbauen. Kennzeichnung: **[belegt]** = direkt im Dekompilat/Disassembly gesehen,
**[Vermutung]** = Schluss aus Namen/Parametern/Konsistenz, nicht direkt nachgewiesen.

Adressen: Ghidra-Adressen (Datei-vaddr + 0x100000) in `liblyric_hwl.so` (Projekt `quellen/ghidra-lyric`),
`libgoog_catpipe.so` (neu: `quellen/ghidra-catpipe`, ohne Voranalyse) und `liblyric_base.so` (neu:
`quellen/ghidra-base`, voll analysiert, mit Symbolen) – alles auf dem Baurechner.

---

## 0. Kurzfassung

1. **Die LTM-Kurven werden auf gs101 nicht per Formel aus Statistik berechnet, sondern von HDRnet (neuronales Netz,
   „Live HDR+“) vorhergesagt.** Das Netz läuft in `libgoog_catpipe.so` (`HdrnetV2Node`, `LtmGpuPipeline`,
   `hdrnet::opencl::Predictor`, OpenCL auf der GPU; TPU/DSP-Varianten nur per Build-Flag). Eingaben: ein
   verkleinertes RGB-Bild + AE-Metadaten (kurze/lange/Porträt-/Post-LTM-TET), Modelltyp „1x2 hdr ratio model“
   braucht `hdr_ratio > 0`. Ausgabe: ein **affines bilaterales Gitter 16×12×8 mit 2 Kanälen (Steigung A,
   Achsenabschnitt B)** + eine **Führungskurve (guide curve, 128 Werte)**. **Modellgewichte und OpenCL-Kerne sind
   in catpipe eingebettet und verschlüsselt** → das Netz selbst ist (noch) nicht nachbaubar.
2. Der LTM-Translator (`TranslateLtm`, `FUN_0075dce0`) bekommt auf gs101 **nur**: Abstimmung (`enable`),
   ROI = Bildgröße, das HDRnet-Gitter und die Führungskurve. **Keine TETs, keine Histogramme, kein Gamma.** Er
   rechnet nur in Festkomma um und setzt die Gitter-Skalierung. Alle übrigen LTM-Register stehen auf festen
   Vorgabewerten (`GetDefaultLtm`, `FUN_0075fd50`): Luma = BT.601-Gewichte, Ton-LUT = Identität,
   Farbrekonstruktion neutral.
3. **Hardware-Rechenweg pro Pixel** (aus Registern + Googles CPU-Referenz `GetGlobalToneMap`):
   `Y = 0,299R+0,587G+0,114B` → `g = guide(Y)` (128er-LUT) → `(A,B)` = trilineare Interpolation im Gitter an
   (x, y, g) → `Y' = A·Y + B` → Farbe über das Verhältnis Y'/Y **[Vermutung]**. Wirkt im **linearen RGB nach
   CCM, vor der RGB-Gamma** (Backend YUV LF) **[sehr wahrscheinlich]**.
4. Die kurze/lange TET wirkt **nur über HDRnet**: `hdr_ratio` ist Netz-Eingang (Modelltyp 4/5) und steuert das
   TET-bewusste zeitliche Filtern des Gitters (Vorgängergitter wird mit `hdr_ratio_neu/hdr_ratio_alt`
   umgerechnet). `short/long/grid_filter_strength` = 0,75 (Front, alle Verstärkungen) sind diese zeitlichen
   Filterstärken – für Einzelbilder belanglos.
5. `TranslateLtmGamma` ändert keine Tonwerte (Gewichtstabellen für Rauschfilter/Schärfe aus der RGB-Gamma-Kurve).
   GTM (G3AA, Frontend) bekommt eine **globale** Verstärkungskurve, die Google exakt aus dem Gitter mittelt
   (`GetGlobalToneMap`) – nur für Statistik/TNR, nicht fürs Bild. `inv_gamma_scale` gehört nicht zu gs101.

---

## 1. Datenfluss (gs101, Vorschau/Foto)

```
libgcam_ae / libg3a (AE)
  viewfinder_short_tet, viewfinder_long_tet, viewfinder_portrait_tet, viewfinder_post_ltm_gain_tet,
  log_scene_brightness, …                         (libg3a: „final_post_ltm_gain_tet“, „hdr_ratio = %f“)
        │
        ▼
LocalToneMappingNode (liblyric_hwl, local_tone_mapping_node.cc, FUN_008c1280)
  holt GcamAeOutput aus ae_data („GcamAeOutput from ae_data is missing“),
  Rückfall „LocalToneMappingNode falling back to safe input tet“
        │  LtmControllerInputs (Proto): exposure_time, sensor_total_gain, post_sensor_gain,
        │  viewfinder_short/long/portrait/post_ltm_gain_tet, is_video_mode, sensor_orientation,
        │  hdrnet_tuning, contrast_strength_general/portrait, log_scene_brightness, gcam_ae_status, sls_dehaze_coef
        ▼
WhiLocalToneMappingController (whi_local_tone_mapping_controller.cc, FUN_00fcc310)
  - holt Tuning-Blöcke „HdrnetTuning“, „LtmDeltaYTuning“
  - prüft das verkleinerte RGB-Bild („Invalid scaled rgb image size“, Komponenten/Strides)
  - optional Segmentierungsmaske (Porträt), Blitzinfo
  - CatNodeWrapper::SendData → catpipe; Ergebnis: Gitter + Führungskurve („Unable to get grid/guide curve
    result (returning previous result)“)
  - ApplyLumaLscToAffineGrid (Luma-Shading der ALSC ins Gitter falten)
        ▼
libgoog_catpipe.so – HdrnetV2Node / LtmGpuPipeline (googlex/gcam/hdrnet/opencl/*)
  Predictor (OpenCL, Modell „frozen_graph.pb“ verschlüsselt eingebettet; Typ 4/5 braucht hdr_ratio > 0,
    FUN_00717694, Prüfung bei 0x717c90)
  AffineBilateralGridFilter (TET-bewusster zeitlicher IIR-Filter, FUN_007093e4)
  ModifyAffineGrid1x2 (OpenCL-Kern, Starter FUN_0070a928)
  DeltaYColorLutPipeline („_grid_after_delta_y.bin“, FUN_007056d0)
  luma_alsc → Gitter (FUN_00c8de08)
  PackAffineGrid / PackGuideCurve (FUN_006f1a80) → half-float
        ▼
LocalToneMappingDataV1 (liblyric_base): grid 16×12×8×2 half, guide_curve 128 float,
  optional post_global_tone_curve 129 float
        ├──► ITP-LTM-Treiber (drivers/itp/blocks/ltm.cc, FUN_0116ff40)
        │      GetDefaultLtm (FUN_0075fd50) → TranslateLtm (FUN_0075dce0) → Register 0x3400…0x3AD4
        ├──► FE-GTM (G3AA, FUN_0075f700): GetGlobalToneMap(257) → gtm_lut (u5.11)
        └──► GTNR (TranslateGtnr FUN_0074d9f0, FUN_007587b0): GetGlobalToneMap → gtm_gain(s)
```

Belege Treiber: `FUN_0116ff40` holt `"LtmTuning"`, löscht die Registerstruktur (`memset 0x206c`), ruft über die
Translator-Vtable `+0x18` = GetDefaultLtm(regs, regs+0x206c) und `+0x10` = TranslateLtm(tuning, ROI, LTM-Daten,
regs), packt dann und schreibt alle Register. ROI = `{0, 0, Breite, Höhe}` aus dem Bildformat (param_4+0x2c/+0x30).

---

## 2. Eingaben (Frage 1)

### 2.1 TranslateLtm (`FUN_0075dce0`, ltm_online_translator.cc) [belegt]
| Eingabe | Herkunft | Verwendung |
|---|---|---|
| `whitechapel.LtmTuning.enable` | Tuning-Block „LtmTuning“ | `ltm_bypass = !enable` (Front: enable = True → 0) |
| ROI `[x0,y0,x1,y1]` | Bildgröße am LTM-Eingang | `slcgrid_start_*`, `slcgrid_grid_*_scale(_half)` |
| `LocalToneMappingDataV1.grid` | HDRnet | Steigung/Achsenabschnitt → Gitter-LUT |
| `LocalToneMappingDataV1.guide_curve` | HDRnet | `gmap_lut` (128 Werte) |

Nicht verwendet von TranslateLtm: TETs, Histogramme (`y_histogram`, `y_cdf`), `hdr_gain/drc_gain/dark_boost_gain`,
Gamma, `post_global_tone_curve`, `ltm_delta_y`. Die Proto-Felder `LtmOnlineTranslatorInputs.y_histogram/y_cdf/
hdr_gain/drc_gain/dark_boost…` und die „Brightness-Control“-Abstimmung (`LtmStaticBrightnessControl*`, `LtmMode`
BG/BC, dehaze, `drc_ratio_hdr`, `high/mid/dark_key` …) gehören zum gemeinsamen „hyper“-Weg späterer Chips; die
Front-Abstimmung enthält sie nicht (`front_tuning_full.txt` hat nur `ltm` und `ltm_delta_y`).

### 2.2 Front-Abstimmung (nur Werte)
- `ltm`: ein Knoten über Verstärkung 1…256: `short_tet_filter_strength = long_tet_filter_strength =
  grid_filter_strength = 0,75`; `LtmStaticParam` leer; `enable: True`. Diese drei Werte gehen an HDRnet
  (catpipe-Metadaten `hdrnet_filter_strength_short_tet/long_tet/grid`), nicht in Register.
  `GetDefaultLtm` setzt dieselben 0,75 als Vorgabe (Konstante 0x3f400000).
- `ltm_delta_y`: `lut_size 17`, `input_space GAMMA22`, `post_ltm_curve SATURATION_CURVE`; BV-Knoten
  −10…−5,45 = alles 0; −3,05…0,81 und 3,93…20 = **dieselbe** 17³-LUT. Auswertung: Graudiagonale ≈ 0
  (|ΔY| ≤ 0,012), reines Grün bis **−0,26**, Blau/Rot gesättigt ≈ −0,02, Maximum +0,094 (Cyan-Bereich).
  → Senkt die Helligkeit gesättigter Farben (v. a. Grün) [belegt: Werte; Anwendung in catpipe: Vermutung].
- `HdrnetTuning` (temporal_filter_strength short/long/portrait/grid, `contrast_strength_general/portrait`)
  steht **nicht** in der dekodierten Front-Abstimmung → Vorgaben aus Code oder anderer Tuning-Datei (offen).

### 2.3 Woher die TETs kommen
AE (`libgcam_ae` → `libg3a`) liefert ideal/final/viewfinder short/long/portrait und `post_ltm_gain_tet`
(libg3a-Logs: „final_post_ltm_gain_tet“, „PostLtm: Current %f Filtered %f“, „manual_long_tet = %f,
manual_short_tet = %f, hdr_ratio = %f“). `hdr_ratio` = lange/kurze TET **[sehr wahrscheinlich]** (Namen, Log-
Zeile; catpipe: „TET values must be positive when using TET aware filtering. hdr_ratio:“).
`post_ltm_gain_tet` geht auf gs101 nur als HDRnet-Eingang hinein (kein eigenes Register gefunden) → die
Gesamthelligkeit nach LTM steckt im Gitter **[Vermutung]**.

---

## 3. Was in die Hardware geschrieben wird (Frage 2)

ITP-Block, Offsets relativ zur ITP-Basis (Registertabelle `itp` aus der HAL). Feldbreiten aus den Setzern
(`bfxil/bfi`, disassembliert) [belegt].

| Offset | Register | Breite | gs101-Wert / Herkunft |
|---|---|---|---|
| 0x3400 | ltm_bypass | 1 | `!LtmTuning.enable` (Front 0) |
| 0x3404 | ltm_bypass_slice_affine_grid | 1 | 0 |
| 0x3408 | ltm_bypass_sat_ctrl | 1 | 0 |
| 0x340C | ltm_lumacalc_lightness_weight | 9 | **0** (Vorgabe) |
| 0x3410 | ltm_lumacalc_gray_weight | 9 | **256** (= 1,0) |
| 0x3414/18/1C | ltm_lumacalc_rgby_coeff_r/g/b | 12 | **1225 / 2404 / 467** (Q12 = 0,299/0,587/0,114) |
| 0x3420…0x351C | ltm_gmap_lut_00…63 | 2×15 Bit/Wort | Führungskurve, 128 Werte, `clamp(int(v·32768),0,0x7FFF)`, Wort k = v[2k] (Bit 14:0) \| v[2k+1]<<16 |
| 0x3520/24 | ltm_slcgrid_start_x/y_pos | 12 | ROI x0/y0 (min 0xFFF), normal 0 |
| 0x3528 | ltm_slcgrid_grid_depth | 4 | D (4…10, normal **8**) |
| 0x352C/30 | ltm_slcgrid_grid_width/height | 5 | W (1…16, normal **16**), H (1…12, normal **12**) |
| 0x3534/3C | ltm_slcgrid_grid_x/y_scale | 16 | `int(min(max(W/ROI_w,0),1)·65535)` |
| 0x3538/40 | ltm_slcgrid_grid_x/y_scale_half | 16 | `int(scale·0,5·65535)` |
| 0x3544 | ltm_slcgrid_lut_use_setb | 1 | Doppelpuffer A/B je Bild |
| 0x3548 | ltm_slcgrid_lut_start_add | – | 0 |
| 0x354C/50 | ltm_slcgrid_lut_wr_access(_setb) | 32 | 1920 Wörter Gitterdaten (Port) |
| 0x35A4 | ltm_trans_slope_frac_bit | 4 | f, siehe 4.2 |
| 0x35A8 | ltm_trans_bias_bit_adjust | 2 | **0** |
| 0x35AC…0x35CC | ltm_trans_scale_lut_00…08 | 2×10 Bit/Wort | 17 Werte, **alle 1** (Vorgabe) |
| 0x35D0 | ltm_toneadj_use_output_luma | 1 | **1** |
| 0x35D4…0x36D4 | ltm_toneadj_lut_000…064 | 2×16/Wort | 129 Werte **0,128,256,…,16384 = Identität** |
| 0x36D8 | ltm_crecon_input_luma_thres | 14 | **0** |
| 0x36DC…0x38DC | ltm_crecon_satctrl_lut_000…128 | – | 257 Werte, **alle 0** |
| 0x38E0…0x39E0 | ltm_crecon_luma_lut_00…64 | – | 129 Werte, **alle 256** |
| 0x39E4…0x3AD4 | ltm_crecon_gain_lut_00…60 | – | 121 Werte, **alle 256** |

Belege: Schreiber `FUN_01170680` (gmap), `FUN_01170bb0` (trans_*), `FUN_01170cb0` (toneadj), `FUN_01171200`
(crecon), `FUN_01172630` (slcgrid + 0x780 Gitterwörter), Packer `FUN_01172950` (gmap), `FUN_01172fb0`
(trans_scale), Vorgaben `FUN_0075fd50` (identische Ton-LUT aus 16 Konstanten ab 0x20E150 …: 128·k).
Die Vorgabewerte werden auf gs101 **nie überschrieben** (TranslateLtm schreibt nur in die erste Teilstruktur
bis 0x206C). Konsistenzprobe: Googles Identitätsdaten (A = 1, B = 0, Führung linear) ergeben mit diesen
Vorgaben genau die Identität → Vorgaben = neutral [Schluss].

**Gitter im Speicher** [belegt, FUN_0075dce0 generischer Pfad, FUN_01172630]:
- LUT-Reihenfolge `index = y·160 + x·10 + d` (x auf 16, d auf 10 aufgefüllt, Lücken = 0) → 12·16·10 = 1920.
- Erst 1920 × int16 Steigung (Struktur 0x26C…), dann 1920 × int16 Achsenabschnitt (0x116C…); Hardware bekommt
  1920 32-Bit-Wörter über `lut_wr_access` (Satz A/B wechselnd).
- `A_q = (int16)trunc(A · 2^f)`, `B_q = (int16)trunc(B · 2^(14 − bias_bit_adjust)) = trunc(B·16384)`.
- Eingang: half-float, Layout [W,H,D,C=2], Strides (C=1, W=2, H=2W, D=2WH) (`GridDesc`, liblyric_base
  0x1be810); Kanal 0 = Steigung, Kanal 1 = Achsenabschnitt (Identität: 0x3C00/0).
- Gittergrößen-Aufzählung (`GridDesc(LocalToneMappingGridSize)`, 0x1be850): 0 → 16×12×8, 1 → 32×24×8,
  2 → 64×48×8, immer 2 Kanäle; die Hardware nimmt nur ≤16×12×10 an.

**Führungskurve**: 128 float, `SamplingType` BIN_EDGE (=1, Vorgabe in `HeapAllocateLocalToneMappingDataV1`
0x1c1c30); Identität = `(i+0,5)/128` (0x1bf080). TranslateLtm prüft nur Anzahl 128 und 4 Byte.
**post_global_tone_curve**: optional, 129 float, Knoten bei k/128; auf gs101 **nicht** in der LTM-Hardware
(toneadj bleibt Identität), nur in `GetGlobalToneMap`.

**LTM-Gamma-Block** (0x2500…0x2684, `TranslateLtmGamma` FUN_0075ce00, Treiber FUN_011646f0): siehe Abschnitt 5.

---

## 4. Rechenweg (Frage 3)

### 4.1 Erzeugung der lokalen Kurven (HDRnet, catpipe)
- Kein Formelweg „Statistik + TET-Verhältnis → Kurven“ auf gs101: das Gitter ist **Netzausgabe**. Eingang ist
  ein verkleinertes RGB-Bild der aktuellen Aufnahme (bei kurzer TET belichtet) plus Metadaten.
- `hdr_ratio` ist **Netz-Eingang** für Modelltyp 4 und 5 („1x2 hdr ratio model“, FUN_00717694: `if ((type & ~1)
  == 4 && hdr_ratio <= 0) Fehler`) [belegt].
- Zeitliches Filtern (FUN_007093e4) [belegt, Ablauf]: zwei Gitterpuffer im Wechsel; Modus 1: Verhältnis 1;
  Modus 2/3 („TET aware“): `ratio = hdr_ratio_aktuell / hdr_ratio_vorher` (bei ≤ 0 Fehlermeldung, ratio 0),
  Kern `func_0x0070a230(ratio, Stärke, …)`; danach `hdr_ratio_vorher = hdr_ratio_aktuell`. Die eigentliche
  Mischformel steckt im verschlüsselten OpenCL-Kern [offen]; naheliegend
  `Gitter = s·(Vorgänger umgerechnet mit ratio) + (1−s)·neu` mit s = 0,75 [Vermutung].
- Weitere Schritte (nur Namen/Starter sichtbar): `ModifyAffineGrid1x2`, Delta-Y-LUT ins Gitter
  („_grid_after_delta_y.bin“, `gamma_rgb_to_delta_y_lut`), Luma-Shading der ALSC ins Gitter
  (`guide_pre_lsc/guide_post_lsc/luma_alsc`, FUN_00c8de08; HAL: „Cannot apply ApplyLumaLscToAffineGrid“,
  `WhiAdaptiveLensShadingController` liegt unter `controllers/ltm/`).
- **Eingebettete Dateien** (Abschnitt `filewrapper_toc` in catpipe, über RELA aufgelöst, Werkzeug `fwtoc.py`):
  `frozen_graph.pb` 1 654 617 B (+ zweites 422 807 B), `affine_bilateral_grid_filter.cl` 7 991 B,
  `bilateral_grid.cl` 5 410 B, `alsc_log_guide_12x22x8.binarypb` 8 479 B u. a. – **alle verschleiert**
  (gleicher 48-Byte-Kopf bei beiden Graphen; kein Protobuf/Klartext; kein einfacher Block-XOR). Kopie auf dem
  Baurechner: `quellen/ltm-catpipe/` (gitignored).

### 4.2 TranslateLtm – Umrechnung (Pseudocode) [belegt]
```
bypass = !tuning.enable; bypass_slice = 0; bypass_sat_ctrl = 0
# Führungskurve (128 float)
for i in 0..127: gmap[i] = clamp(int(guide[i] * 32768), 0, 0x7FFF)
# Gitter
Amax = max(1.0, max_{x,y,d} |A[x,y,d]|)                 # max über Kanal 0
f = clz32(int(Amax)) - 17  (falls int(Amax) >= 16384: f = 1)   # = 14 - floor(log2 Amax)
trans_slope_frac_bit = f ; trans_bias_bit_adjust = 0
prüfen: 1<=W<=16, 1<=H<=12, 4<=D<=10, C==2, half-float
grid_width=W; grid_height=H; grid_depth=D
sx = clamp(W/(x1-x0), 0, 1); sy = clamp(H/(y1-y0), 0, 1)
x_scale = int(sx*65535); x_scale_half = int(sx*0.5*65535)   (y analog)
start_x = min(x0, 0xFFF); start_y = min(y0, 0xFFF)
k = 0
for y in 0..H-1: for x in 0..15: for d in 0..9:
    if x<W and d<D: S[k] = int16(trunc(A[x,y,d]*2^f)); Bq[k] = int16(trunc(B[x,y,d]*16384))
    else: S[k] = Bq[k] = 0
    k += 1
```

### 4.3 Hardware-Auswertung pro Pixel
Aus Registersemantik + Googles CPU-Referenz (4.4):
```
# Eingang: lineares RGB (14 Bit, 1,0 = 16384), nach CCM, Sensor mit kurzer TET belichtet
Y  = (lightness_w*L + gray_w*(1225R+2404G+467B)/4096)/256      # gs101: = 0,299R+0,587G+0,114B
                                                              # L = „lightness“ (vermutl. max(R,G,B)), Gewicht 0
p  = Y*128 - 0.5 ; i0 = clamp(floor p,0,127) ; i1 = clamp(i0+1,0,127) ; t = clamp(p-i0,0,1)
g  = (1-t)*gmap[i0] + t*gmap[i1]                               # Führung 0…1
gx = (x - start_x)*x_scale + x_scale_half   = (x+0.5)*W/ROI_w  # [belegt: Parameter]
gy = (y - start_y)*y_scale + y_scale_half   = (y+0.5)*H/ROI_h
gz = g*D - 0.5                                                 # [belegt in CPU-Referenz]
(A,B) = trilinear(Gitter, gx-0.5, gy-0.5, gz), Randwerte geklemmt   # -0.5 räumlich: [Vermutung, HDRnet-Standard]
Y' = ((A_q*Y) >> f) + B_q          (≙ Y' = A*Y + B)            # 1x2-Modell [belegt durch 4.4]
Y'' = toneadj(Y')                  (gs101: Identität)
RGB' = RGB * Y''/max(Y, thres)     (crecon: gain/luma-LUT = 1,0, satctrl = 0, thres = 0)   # [Vermutung]
```
`trans_scale_lut` (17 × 1) und die crecon-LUTs sind auf gs101 neutral; ihre genaue Funktion bleibt offen.

### 4.4 Googles CPU-Referenz `LocalToneMappingDataV1::GetGlobalToneMap(n, gain*)` [belegt]
(liblyric_base 0x1bf480, Nachverarbeitung 0x1c14c0) – zeigt die Gitter-/Führungssemantik exakt:
```
voraussetzen: C==2, D==8, Führung 128 Einträge, n ∈ {129, 256, 257}
for d: Abar[d] = Mittel über alle (x,y) von A[x,y,d]; Bbar[d] = Mittel von B   (Zeilenschritt H/12, ≥1)
gain[0] = 1
for i in 1..n-1:
    x  = i/(n-1)
    p  = x*128 - 0.5 ; k0 = clamp(int p,0,127) ; k1 = clamp(int(p+1),0,127) ; t = clamp(p-k0,0,1)
    g  = guide[k0]*(1-t) + guide[k1]*t
    z  = g*D - 0.5   ; d0 = clamp(int z,0,D-1) ; d1 = clamp(int(z+1),0,D-1) ; u = clamp(z-d0,0,1)
    gain[i] = ( lerp(Bbar,d0,d1,u) + x*lerp(Abar,d0,d1,u) ) / x
falls post_global_tone_curve (N=129 Knoten bei k/128):
    y = gain[i]*x ; q = y*128 ; j = clamp(int q, 0, 127) ; gain[i] = lerp(post[j],post[j+1],q-j) / x
```
Damit ist belegt: Kanal 0 multipliziert die Luma (Steigung), Kanal 1 wird addiert; Führung und Tiefe nutzen die
Bin-Mitten-Konvention (−0,5). Identitätsdaten (A=1, B=0) → gain ≡ 1.

### 4.5 Signalbereich und Position
- **Linear, RGB-Eingang, Luma-geführt, nach CCM, vor `gamma_rgb`** [sehr wahrscheinlich]: Googles
  Pipeline-Gliederung (Verteiler FUN_005c3260 / k5a-Ledger) „Backend YUV LF: LCE, LFNR, LTM, RGB-Gamma“;
  der LTM-Gamma-Block baut seine Tabellen aus der RGB-Gamma-Kurve (Umrechnung linear → Gamma für die
  nachfolgenden Filter); die Delta-Y-LUT muss ihren Eingangsraum (GAMMA22) eigens angeben; `hdr_ratio`
  (lineare Belichtungsverhältnisse) ist Netz-Eingang; Bias in 14-Bit-Einheiten (1,0 = 16384) wie toneadj.
- Wertebereich: Steigungen typ. bis zum HDR-Verhältnis (f passt sich an: A < 2 → f = 14, A < 8 → f = 12),
  Achsenabschnitt ±2,0.

---

## 5. TranslateLtmGamma, GTM, inv_gamma_scale (Frage 4)

**TranslateLtmGamma** (`FUN_0075ce00`, Treiber `FUN_011646f0`, Vorgaben `GetDefaultLtmGamma` FUN_0075d5a0)
[belegt]: Eingänge `whitechapel.LtmTuning` und `GammaTuning` (65 Punkte). Register: `ltm_gamma_bypass`
(= LTM aus ? !gamma.enable : 0), `isp_ltm_gamma_config` (= gamma.enable), je 32 × u16 x/y für
`noise_gain`, `sharp_gain`, `stk_gain`.
- x[k] = 2048·k (k = 0…30), x[31] = 65536 − x[30] = 4096 (letztes Segment als Breite kodiert).
- y[0…2] = 4096; y[k] = 4096 + clamp(12288·γ(F[k−2]),0,0x2FFF) mit F = 0, 1/32, … (Tabelle 0x20F034;
  **Index k−2, also um zwei Stützstellen gegen x verschoben** – so im Code, Zweck unklar); γ = lineare
  Interpolation der Gamma-Tuning-Kurve (unterhalb gamma_x[0] proportional, oberhalb Steigung des letzten
  Segments, ≤ 1); y[31] = 0x4000 − y[30] („Last gamma_y can't be negative!“).
- noise- und sharp-Tabellen identisch; stk-Tabelle = Vorgabe Identität (x-Punkte als y).
- → **keine Tonwertänderung**; Gewichtstabellen für Rauschfilter/Schärfe/STK nach der LTM (vermutlich: lokale
  LTM-Verstärkung bzw. Helligkeit in Gamma-Raum umrechnen) [Zweck: Vermutung]. Für den Shader-Nachbau ohne Belang.

**GTM** (G3AA-Frontend, `g3aa_gtm.cc`; Translator FUN_0075f700, Proto `LtmFeOutputsV1`) [belegt]:
`GetGlobalToneMap(257)` → `gtm_lut[i] = clamp(int(gain·2048), 0, 65535)` (u5.11), `sw_gtm_enable`. Das ist die
**räumlich gemittelte** LTM als globale Verstärkungskurve – für Statistik/Frontend, nicht fürs Ausgabebild. Gleiches
Kurvenpaket nutzt GTNR (`TranslateGtnr` FUN_0074d9f0 „GTM gain size should be“, FUN_007587b0 „Input GTM gain LUT
size is wrong“, 257 Werte) für Rauschmodell/Schärfe, weil TNR vor der LTM läuft
(„Cannot produce correct noise map without GTM…“).

**inv_gamma_scale**: `InvGammaScaleOnlineTranslatorInputs {TnrTuning, TnrMergeTuning, exp_ratio, driver_bypassed}`
im gemeinsamen Verteiler FUN_005c3260 – TNR-Merge späterer Chips. **gs101 hat keine Register dazu** (einzige
„igamma“-Register im ITP: `stk_igammatable_*`, die STK-Schärfung mit eigenen forward/inverse_gamma_table aus der
`stk`-Abstimmung). Kein Bezug zur LTM auf gs101.

---

## 6. Nachbau im GPU-Shader (libcamera Software-ISP) – Vorschlag

Exakt nachbaubar ist die **Hardware-Stufe** (4.3); das **Gitter** (HDRnet) nicht, solange Modell/Kerne
verschlüsselt sind. Vorgehen:

1. **Shader-Stufe** zwischen CCM (linear) und Tonkurve/Gamma einfügen:
   - Y nach BT.601 (Q12-Gewichte), g = Führungs-LUT (128er-Textur, Bin-Mitten), Gitter als 2D-Atlas (GLES 2.0
     ohne 3D-Texturen, wie die CLUT): D Scheiben à W×H nebeneinander (8·16 × 12 Texel, A/B als RG16F oder
     2×8 Bit kodiert), räumlich bilinear per GPU (Texel-Mitten = Zellmitten → entspricht `(x+0,5)·W/w − 0,5`),
     Tiefe von Hand: zwei Abrufe bei `floor(gz)`/`+1`, `mix(…, fract)` mit Klemmung 0…D−1.
   - `Y' = A·Y + B`, `RGB' = RGB · Y'/max(Y, ε)`; danach unverändert Tonkurve + CLUT (r9).
   - Identitätstest: A = 1, B = 0 → Bild bitgleich wie ohne LTM.
2. **Gitter-Ersatz** (eigene Logik, nicht Google): Sensor weiter mit kurzer TET (Lichterschutz) belichten;
   je Gitterzelle aus einer 16×12-Luma-Statistik (Mittel/Perzentil, log) eine lokale Zielverstärkung
   G(Y) zwischen 1 (Lichter) und `hdr_ratio = long/short` (Schatten) bilden, je Tiefenbin d als Tangente der
   Kurve y = G(Y)·Y an der Bin-Mitte: `A = dy/dY`, `B = y − A·Y`; zeitlich mit s = 0,75 glätten (wie Android).
   Erster Schritt: räumlich konstantes Gitter = globale Kurve (Formel 4.4 rückwärts), dann lokalisieren.
3. Delta-Y-LUT (Front-Abstimmung) optional nachrüsten: `Y' += ΔY(R'G'B'_gamma2.2)` (17³, trilinear) – Stelle
   und genaue Anwendung in catpipe unbekannt [Vermutung].

---

## 7. Belege (Auswahl)

| Funktion | Bibliothek | Inhalt |
|---|---|---|
| FUN_0075dce0 | lyric_hwl | TranslateLtm (Gitter/Führung → Register, Festkomma, Skalen) |
| FUN_0075fd50 | lyric_hwl | GetDefaultLtm (lumacalc, toneadj-Identität, crecon, trans_scale) |
| FUN_0075f990 | lyric_hwl | Delta-Y-Translator (17³, input_space, post_ltm_curve) – Ziel catpipe |
| FUN_0075ce00 / FUN_0075d5a0 | lyric_hwl | TranslateLtmGamma / GetDefaultLtmGamma |
| FUN_0075f700 | lyric_hwl | FE-GTM: GetGlobalToneMap(257) → u5.11 |
| FUN_0116ff40 | lyric_hwl | ITP-LTM-Treiber (Reihenfolge, ROI) |
| FUN_01170680/0bb0/0cb0, 01171200, 01172630, 01172950, 01172fb0 | lyric_hwl | Registerschreiber/-packer |
| FUN_011646f0 | lyric_hwl | LTM-Gamma-Treiber |
| FUN_008c1280 | lyric_hwl | LocalToneMappingNode (AE-Daten, safe input tet) |
| FUN_00fcc310 u. a. | lyric_hwl | WhiLocalToneMappingController (catpipe-Aufruf) |
| 0x1bf480, 0x1c14c0 | lyric_base | GetGlobalToneMap + Post-Kurve |
| 0x1c17d0, 0x1bf080, 0x1be850, 0x1c1c30 | lyric_base | SetIdentity, Curve::SetIdentity, GridDesc, Allokation (16×12×8×2, 128/129) |
| 0x717694, 0x7093e4, 0x70a928, 0x6f1a80, 0x7056d0, 0xc8de08 | catpipe | Predictor/hdr_ratio, TET-Filter, ModifyAffineGrid1x2, Packen, Delta-Y, ALSC |

Dekompilate: `/mnt/daten/pixel6/rea/dekompilat/ltm/{lyric,catpipe,base}/` (lyric `*.ann.c` mit
Registernamen). Werkzeuge: `/mnt/daten/pixel6/rea/skripte-ltm/` (`rd.py` Daten lesen, `dis.py`
llvm-mc-Disassembly, `xref_scan.py` ADRP/ADD-Stringverweise ohne Ghidra-Analyse, `fwtoc.py` eingebettete gcam-
Dateien, `tflinfo.py` TFLite-Kopf, `DecompAt.java`/`DecompSym.java` Ghidra-Skripte). Baurechner:
`quellen/ghidra-lyric/ltm1..3`, `quellen/ghidra-catpipe/{d1,d2}`, `quellen/ghidra-base/{d1,d2}`.

---

## 8. Offene Punkte / Unsicherheiten

1. **HDRnet-Modell und OpenCL-Kerne verschlüsselt** (catpipe `filewrapper_toc`). Nächster Schritt wäre die
   Entschlüsselungsroutine in catpipe (Leser von `filewrapper_toc`/`file_toc.h`) zu finden – dann wären Netz
   (TF-GraphDef, Eingangsgröße, hdr_ratio-Einspeisung) und Kerne (Filter-Mischformel, ModifyAffineGrid1x2,
   Delta-Y) lesbar. Ob das Netz auf dem Handy unter pmOS lauffähig wäre (TF-GraphDef → eigene Inferenz), ist
   ungeprüft.
2. Räumliche Interpolation der Hardware (−0,5 auf Zellmitten, Randverhalten) nur aus Parametern abgeleitet.
3. Farbrekonstruktion (crecon) und `trans_scale_lut` nur als neutral belegt, nicht ihre Formel; ob die
   1x2-Transformation auf Y (dann RGB·Y'/Y) oder je Kanal wirkt, ist für gs101 nicht direkt belegt
   (catpipe-GPU-Renderer kennt beides: `RenderLumaFromLuma1x2`, `RenderRgbFromRgb1x2`).
4. `hdr_ratio = long/short` und die Rolle von `post_ltm_gain_tet` (im Gitter enthalten?) nicht im Code belegt.
5. Zeitliche Mischformel (s = 0,75: Gewicht alt oder neu?) offen.
6. LTM-Gamma: Verschiebung der y-Werte um 2 Stützstellen und Zahlenformat (4096 = 0,25 oder 1,0?) unklar.
7. `HdrnetTuning` der Front (contrast_strength, temporal strengths) nicht in der dekodierten Abstimmung.
8. ALSC: auf gs101 wird adaptive Luma-Vignettierung offenbar über das LTM-Gitter angewandt
   (`ApplyLumaLscToAffineGrid`) – Wechselwirkung mit unserer statischen LSC (K.5a) offen.
9. Gitter-/Führungswerte eines echten Bildes fehlen: ein Mitschnitt unter Stock-Android (`cam_data_dump_local_
   tone_mapping`, Properties `vendor.camera.debug.enable_ltm_logging`, `persist.vendor.camera.hdrnet_v2.dump_
   frames_rate`, Ordner `/data/vendor/camera/hdrnet`) würde typische A/B-Gitter und die echte Führungskurve
   liefern – kostet aber eine pmOS-Neuinstallation.
