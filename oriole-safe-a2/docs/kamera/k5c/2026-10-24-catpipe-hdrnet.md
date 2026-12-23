# catpipe/HDRnet (LTM der Pixel-6-Kamera) – Entschleierung, Modelle, Vor- und Nachverarbeitung

Stand 2026-10-24. Bibliothek `libgoog_catpipe.so` (37 210 920 B, aarch64, aus `stock/kamera-tuning/apex-camhal/lib64/`).
Kennzeichnung: **[belegt]** = im Dekompilat/Disassembly/den entschleierten Daten gesehen, **[Vermutung]** = Schluss.
Adressen = Ghidra-Adressen (Datei-vaddr + 0x100000). Die Bibliothek wurde nie ausgeführt; alle eingebetteten Dateien
wurden nur als Daten gelesen (eigene Parser, eigene numpy-Rechnung mit den Gewichten).

Vorarbeit: `berichte/ltm.md` (Rechenweg der LTM-Hardware, TranslateLtm). Dieser Bericht schließt dessen offenen
Punkt 1 („Modell und Kerne verschlüsselt“).

---

## 0. Kurzfassung

1. **Entschleierung gelöst, rein in Software, kein Schlüssel aus Secure World.** gcam `obfuscation.cc`: eigener
   byteweiser Feistel-artiger Algorithmus auf 32-Byte-Blöcken mit **8-Byte-Schlüssel `"AcAt@#!^"`** (Klartext in
   catpipe @0x279646), Startzustand **0xC3**, Verarbeitung in **4096-Byte-Stücken** mit durchlaufendem Zustand,
   Rest (< 32 B) per XOR. Keine Kompression. Python-Decoder entschleiert **alle 50 verschleierten Einträge**
   (beide `frozen_graph.pb` parsen als TF-GraphDef, alle `.cl` sind lesbarer OpenCL-Text, `.tflite` beginnen mit
   `TFL3`). Nur die 13 `lib_cpi/*.obf` (Mehrkamera-Kalibrierung, nicht LTM) nutzen ein anderes Verfahren.
2. **TOC-Fehler der Vorarbeit:** Einträge sind **40 Byte** (name, data, size, 128-Bit-Fingerprint), nicht 24 –
   dadurch fehlten bisher u. a. `guide_coeffs.pb`, `metadata.pb` und 10 HDRnet-Kerne (`predictor.cl`, `renderer.cl`,
   `permuter.cl`, `delta_y_color_lut_pipeline.cl`, `grid_blender.cl`, `cl_common.cl` …).
3. **Zwei Modelle** (klassisches HDRnet, Gharbi et al. 2017): Eingang `lowres_input` **[1,192,256,4] float32**
   = (R, G, B, **Y·hdr_ratio**), Ausgang **[1,12,16,8,1,2]** = Gitter H12×W16×D8 mit (Steigung s, Achsenabschnitt b).
   Modell 0 („groß“, Standard): 411 304 Parameter, Breite 8/16/32/64; Modell 1 („klein“): 103 356 Parameter,
   Breite 4/8/16/32. **Kein Netzausgang für die Führungskurve** – sie ist fest: Modell 0 `g(x)=ln(1+64x)/ln(65)`,
   Modell 1 `g(x)=√x` (je 100 ReLU-Knoten in `guide_coeffs.pb`).
4. **Nachbearbeitung** [belegt]: `A = s·(hdr_ratio−1)+1`, `B = b` (Permute1x2) → optional Porträt-Gitter-Mischung
   → räumlich 3×3-Gauß (σ=1) + zeitliches IIR `mix(neu, alt', α=grid_filter_strength)` mit
   `A_alt' = (A_alt−1)·hdr_neu/hdr_alt + 1` → Delta-Y (ΔY aus 17³-LUT auf mittleres Gamma-RGB je Zelle, zu B addiert)
   → **`A_hw = A·additional_gain`** → half-float an die HAL. Führungskurve für die Hardware:
   `guide[i] = g(min((i+0,5)/128·additional_gain, 1))`, i = 0…127.
5. **Vorverarbeitung** [belegt]: Eingangsbild = G3AA-„scaled RGB“-Tapout, 256×192, **3 Ebenen int16
   (CL_SNORM_INT16, Wert/32767)**, keine Verkleinerung/Gamma/Schwarzwert in catpipe. Im ersten Faltungskern:
   `rgb = clamp(rgb·additional_gain, 0, 1)`, 4. Kanal `Y = (0,298828 R + 0,586914 G + 0,114258 B)·hdr_ratio`.
   `hdr_ratio = long_tet/short_tet`, `additional_gain = short_tet/input_tet` (input_tet = Belichtung·Gain·ISP-Gain),
   TETs vorher im log2-Raum zeitlich geglättet (Gewicht 0,75 auf den Vorwert bei der Front-Abstimmung).
6. **Modellwahl:** HdrnetV2Node legt Pipeline 0 (Modell 0) und 1 (Modell 1) an; pro Bild **Modell 0, außer ein
   bool-Eingang des Knotens ist gesetzt** (dann Modell 1); Property `persist.vendor.camera.hdrnet_v2.model`
   erzwingt. Der Name des bool-Eingangs ist nicht aufgelöst; **[Vermutung] Video-Modus** → Front-Vorschau/Foto = Modell 0.

---

## 1. Entschleierung (Frage 1)

### 1.1 TOC-Format (`filewrapper_toc`) [belegt]
- ELF-Abschnitt `filewrapper_toc` @0x247fe10, 0x340 Byte = 104 Zeiger (über `R_AARCH64_RELATIVE` aufgelöst) auf
  Eintragslisten. Jede Liste: Einträge à **40 Byte** `{const char* name; const uint8_t* data; uint64 size;
  uint64 fingerprint[2]}`, Ende bei `name == NULL`. (Fingerprint vermutlich 128-Bit-Hash, wird nicht benötigt.)
- Zugriff: `FileToc::Lookup` **FUN_0165fd4c** (file_toc.cc; Suche per Name, liefert (ptr, len)),
  „Could not read file from FileToc“ FUN_01599e88.
- LTM-relevante Listen:

| TOC-Slot | Name | Daten @ | Größe | verschleiert |
|---|---|---|---|---|
| 0x247fe20 (Modell 0) | frozen_graph.pb | 0x18480d0 | 1 654 617 | ja |
|  | guide_coeffs.pb | 0x19dc030 | 871 | ja |
|  | metadata.pb | 0x19dc3a0 | 37 | ja |
| 0x247fe28 (Modell 1) | frozen_graph.pb | 0x19dc3d0 | 422 807 | ja |
|  | guide_coeffs.pb | 0x1a43770 | 871 | ja |
|  | metadata.pb | 0x1a43ae0 | 32 | ja |
| 0x247fe30 (HDRnet-OpenCL) | affine_bilateral_grid_filter.cl, box_downsampler.cl, cl_common.cl, delta_y_color_lut_pipeline.cl, grid_blender.cl, laplacian_pyramid.cl, log_image_converter.cl, pb_renderer.cl, permuter.cl, predictor.cl (125 422 B), renderer.cl | 0x1a44930… | | ja |
| 0x247ffa0 | bilateral_grid.cl | 0x1d1d6b0 | 5 410 | ja (gehört nicht zur LTM, s. 3.2) |
| 0x247ffe0 | alsc_log_guide_12x22x8.binarypb | 0x1d31f70 | 8 479 | **nein** (Klartext-Protobuf) |

Gesamt 175 Einträge: 112 Klartext, 50 verschleiert (alle entschleiert), 13 `lib_cpi/*.obf` anderes Verfahren
(phrasenbasiert, FUN_008b86ac „Empty obfuscation phrase“, „Invalid obfuscation chunk size“ – nicht untersucht).

### 1.2 Leser / Aufrufkette [belegt]
```
HdrnetV2Node::Init            FUN_006eae28  (hdrnet_v2_node.cc)  modelle = {0, 1, 1}
 └ LtmGpuPipeline::Create     FUN_006fd380  (ltm_gpu_pipeline.cc) "Missing TF model"
    └ GetSavedTfModel(Model)  FUN_00708914  (ltm_tf_saved_model.cc)
        Model 0 → TOC FUN_00708e60 (liest Slot 0x247fe20), Model 1 → FUN_00708e6c (Slot 0x247fe28)
        Dateinamen "guide_coeffs.pb" @0x2bc76c, "frozen_graph.pb" @0x30049a, "metadata.pb" @0x25f446
     └ TfModel-Lader          FUN_00724d9c  (tf_model.cc) "unable to load coefficient prediction proto model"
        └ std::function-Lambda GetSavedTfModel::$_0  (vtable 0x17b2d50, operator() Slot +0x30)
              = FUN_00708d24:
                Obfuscator obf(0x1000, simd=1)            FUN_014b7d84
                (ptr,len) = FileToc::Lookup(toc, name)     FUN_0165fd4c
                key = Key::Create("AcAt@#!^", 8)           FUN_014b7e0c  (statisch, einmalig, @0x2489ff8)
                return Deobfuscate(obf, ptr, len, &key)    FUN_014b82ac → je Stück FUN_014b83d8
```
Dieselbe Folge (Key 8 Byte, Obfuscator(0x1000, 1), Deobfuscate) steht im HDRnet-OpenCL-Programmlader
**FUN_007330bc** (0x733764/0x733788/0x73379c) und im allgemeinen Helfer **FUN_014b79c4** (TOC-Lookup + Deobfuscate);
der Schlüssel `"AcAt@#!^"` wird von ~26 Funktionen referenziert (u. a. 0x9569e0…0x981b94, 0xc9acc4, 0x1106654).

### 1.3 Algorithmus [belegt, Nachbau verifiziert]
Treiber FUN_014b82ac: Ausgabe = Kopie der Länge; `state = 0xC3`; für jedes Stück der Länge ≤ `chunk` (= 0x1000):
`state = DeobfChunk(stück, key, state)`. Stück-Funktion FUN_014b83d8 (SIMD- und Skalarpfad gleichwertig):
```python
def deobf_chunk(c, key, s):                      # key = b"AcAt@#!^", s = 8-Bit-Zustand
    full = len(c) & ~31
    for blk in range(0, full, 32):               # Paare (i, i+16) eines 32-Byte-Blocks
        k1 = (key[s & 7] + s) & 0xff
        k2 = (key[(s >> 3) & 7] + s) & 0xff
        acc = 0
        for i in range(16):
            a, b = c[blk+i], c[blk+i+16]         # Chiffrat
            y = (b - (((a + (a >> 1)) ^ (a << 2) ^ k1) & 0xff)) & 0xff
            x = (a - ((k2 ^ (y << 2) ^ (y + (y >> 1))) & 0xff)) & 0xff
            out[blk+i], out[blk+i+16] = x, y
            acc += a ^ b
        s = (s + acc) & 0xff                     # Zustand nach jedem Block
    t = (key[(s >> 2) & 7] + s) & 0xff           # Rest (< 32 Byte): XOR
    out[full:] = [ch ^ t for ch in c[full:]]
    return s
```
(Gleiches Verfahren erklärt die früher beobachteten gemeinsamen Präfixe gleich beginnender Dateien.)
Konstanten: Schlüssel @0x279646, Stückgröße `mov w1,#0x1000` vor `bl Obfuscator::ctor` (0x73377c, 0x14b79ec,
0x708d24), Startzustand `mov w4,#0xc3` @0x14b834c.

### 1.4 Decoder (nur unter `/mnt/daten/pixel6/rea/catpipe-auszug/`)
- `gcam_deobf.py` – Algorithmus (`python3 -I gcam_deobf.py <ein> <aus>`).
- `catpipe_auszug.py <libgoog_catpipe.so> <ordner>` – TOC lesen, alle Einträge extrahieren, verschleierte
  automatisch erkennen und entschleiern, Liste `inhalt.json`. Ergebnis: `auszug/toc_<slot>/<name>`,
  Übersicht `auszug_liste.txt`.
- `graphdef.py` (GraphDef-Leser ohne TF), `pbdump.py` (generischer Protobuf-Dump), `hdrnet_np.py` (eigene
  numpy-Vorwärtsrechnung), `fwtoc2.py` (TOC-Liste).
- Prüfung: beide GraphDefs parsen vollständig (65 Knoten, Konstanten mit passenden Größen), alle `.cl`/`.comp`/
  `.vert`/`.frag` 100 % druckbar und sinnvoll, `selfiesegmentation-ultralite.tflite` und der Denoise-UNet beginnen
  nach Entschleierung mit `TFL3`.

---

## 2. Die Modelle (Frage 2)

### 2.1 metadata.pb (Proto `hdrnet.ModelMetadata`, Feldnamen nicht im Binary) [belegt: Werte]
| Feld | Modell 0 | Modell 1 | Deutung |
|---|---|---|---|
| 1 | 4 | 4 | Modelltyp 4 = „1x2 hdr ratio model“ (FUN_00717694: Typ 4/5 verlangt hdr_ratio > 0; Typ 3 = mit Gesichtsbild, 5 = Pyramide; Planar-Eingang nur für Typ 4 zulässig) |
| 2 | {256, 192, 4, [1,2,3]} | gleich | Eingang B×H×K = 256×192×4; [1,2,3] unklar |
| 3 | {16, 12, 8, 1, 2} | gleich | Gitter W×H×D, Matrix 1×2 |
| 5 | 1 | 1 | unklar |
| 6 | 24,0 | – | unklar ([Vermutung] Trainings-/Maximal-hdr_ratio) |

### 2.2 Netz (frozen_graph.pb) [belegt]
Ein Eingang, ein Ausgang, nur Conv2D/BiasAdd/Relu/Reshape/MatMul/AddV2, alles float32, NHWC, Padding SAME:
```
lowres_input                  [1,192,256,4]   (R, G, B, Y·hdr_ratio)
splat/conv1..4  3×3 Stride 2 + ReLU    → [1,12,16,C4]     C1..C4 = 8,16,32,64 (M0) | 4,8,16,32 (M1)
 ├ local/conv1  3×3 S1 + ReLU, local/conv2 3×3 S1 (ohne Bias, ohne ReLU) → [1,12,16,C]
 └ global/conv1,conv2 3×3 S2 + ReLU → [1,3,4,C] → Reshape [1,12·C] (768|384)
     → fc1 (256|128) ReLU → fc2 (128|64) ReLU → fc3 (64|32) → Reshape [1,1,1,C]
fusion: ReLU(local + global)                            [1,12,16,C]
prediction/conv1 1×1 C→16 + Bias                         [1,12,16,16]
unroll_grid/Reshape                                     [1,12,16,8,1,2]   (y, x, z, Zeile, (s,b))
```
Parameter: **Modell 0 411 304 (1,65 MB)**, **Modell 1 103 356 (413 KB)** (≈ Dateigrößen).
Ausgabekanal k im 1×1-Faltungsausgang: `k = 2·z + {0: s, 1: b}` (Reshape-Reihenfolge; deckt sich mit Permute1x2,
das je Texel (s_z0, b_z0, s_z1, b_z1) liest).
Mali-Kerne (`predictor.cl`): `Conv1WithHdrRatio[Planar][Valhall]`, `ConvolutionUnroll16x1`, `FullyConnected*`
u. a., Valhall = Mali-G78; Gewichte als Bilder, optional FP16 (`-D USE_FP16`).

### 2.3 Führungskurve (guide_coeffs.pb, Proto `hdrnet.GuideCoeffsProto`) [belegt]
Felder: 1 = CCM 1×2 `[1, 0]` (auf (Y, 1)), 2 = 100 Knoten (shifts), 3 = 100 Steigungen (slopes),
4 = Mischmatrix 1×2 `[1, 0]`, 6 = Erzeugungsbeschreibung (`{13: {1/64, 0, 1}}` bzw. `{12: {0,5, 0, 1}}`).
Auswertung `g(x) = Σ_k slope_k · max(x − shift_k, 0)` (so in FUN_007078c4, NEON `fmax(x−shift,0)·slope`):
- Modell 0: Knoten exponentiell 0…0,958 → `g(x) = ln(1+64x)/ln(65)` (max. Abweichung 5·10⁻⁵).
- Modell 1: Knoten 0, 0,01, …, 0,99 → `g(x) = √x` (stückweise linear, Abweichung ≤ 0,023 nahe 0).
Die Kurve ist **kein Netzausgang**; sie definiert die Tiefenachse z des Gitters (Bin = g(Y)·8).
Abgetastete 128er-Kurven (gain = 1): `catpipe-auszug/modelle/guide128_*.txt`, Knoten `guide_knoten_*.txt`.

### 2.4 Welches Modell? [belegt bis auf Port-Name]
- FUN_006eae28: Pipelines für Slots {0, 1, 2} mit Modellen `{FUN_0067fdbc()=0, FUN_00708410()=1, 1}`; Slot 2 entfällt,
  weil gleiches Modell wie Slot 1 (DAT_02489e2a = 0).
- Pro Bild (FUN_006f43b0/006f39ec/006f3b24/006f3308): `persist.vendor.camera.hdrnet_v2.model` (DAT_01848028,
  Vorgabe −1) erzwingt; sonst **Slot 0, wenn der bool-Eingang am Knoten-Offset 0x1f50 falsch/nicht gesetzt ist**,
  sonst Slot 1 (bzw. 2, wenn Int-Eingang 0x1fb8 == 2). Modellwechsel setzt das zeitliche Filter zurück
  (node+0x2838 merkt den Slot, m[8]=1).
- Es gibt **keine kamera-/sensorabhängigen Modelle** – Front und Haupt nutzen dieselben zwei Netze.
- Der Name des bool-Eingangs ließ sich nicht auflösen (Ports heißen im Konstruktor FUN_006eb404 „unnamed“, die
  Bindung an Tags passiert im CatNode-Rahmen). **[Vermutung]**: Video-Modus (`is_video_mode` der HAL,
  Tag-Kandidat `video_stream_on`), d. h. **Foto/Vorschau der Front = Modell 0 (groß, log-Führung)**, Video = Modell 1.

### 2.5 Eigene Kontrollrechnung (`hdrnet_np.py`, TF-SAME-Padding)
Graukeil (linear, x²), hdr_ratio 4: s ≈ −0,02…1,06 (Modell 0) bzw. −0,06…0,94 (Modell 1), also A = s·3+1 ≈ 1…4;
dunkle Spalten A ≈ 1,8…2,3, helle ≈ 1,0…1,2, B klein (−0,01…+0,1). Plausibel als lokale Schattenanhebung.
(Mali-Kern nutzt einen eigenen `padding`-Parameter; ob er exakt TF-SAME (unten/rechts mehr) nachbildet, ungeprüft.)

---

## 3. OpenCL-Kerne und Nachbearbeitung (Frage 3)

### 3.1 `affine_bilateral_grid_filter.cl` [belegt]
Kerne `SpatialGaussian3x3`, `SpatialGaussian5x5`, `TemporalIir`, `FusedSpatialGaussian3x3TemporalIir`,
`FusedSpatialGaussian5x5TemporalIir` auf dem Gitter als image3d (x, y, z; Kanäle (A, B, 0, 0)):
- räumlich 3×3-Gauß σ=1 je z-Scheibe, Gewichte 0,04491922 / 0,12210311 / 0,33191066 (Ecke/Kante/Mitte),
  Rand: clamp-to-edge; 5×5 (σ=1: 0,054489/0,244201/0,402620) über bilinear-Trick (Modus 3, gewählt in
  FUN_007000cc wenn ein Größenwert > 16 – [Vermutung] Gitterbreite; für 16×12 also 3×3).
- zeitlich: `alt' = ((A_alt − 1)·last_output_scale + 1, B_alt)`, `neu = mix(eingang, alt', alpha)`
  (= (1−α)·eingang + α·alt').
- Ansteuerung FUN_007093e4/FUN_0070a230: Modus 2 (Gitter ≤ 16 breit) = Fused3x3+IIR, Modus 3 = Fused5x5+IIR;
  `last_output_scale = hdr_ratio_neu / hdr_ratio_alt` (Modus 1: 1,0); `alpha` = Zustand+4 = **m[11] =
  hdrnet_filter_strength_grid** (Front 0,75); erstes Bild bzw. Reset: nur räumlich. Doppelpuffer, danach
  `last_hdr_ratio = hdr_ratio`.
  Hinweis: Mit `A = s·(hdr−1)+1` wäre die exakte Umrechnung `(hdr_neu−1)/(hdr_alt−1)`; Google nutzt das Verhältnis
  der hdr_ratios (für kleine Änderungen ähnlich).

### 3.2 `bilateral_grid.cl` [belegt]
Gehört **nicht** zur LTM: Modul `wireless/android/camera/common/bilateral_grid.cc` (blur_refinement/face_deblur,
FUN_00c60904). Kerne `SplatMask` (Masken-Summe/-Anzahl je Bin; Bin über Führungsbild `guide·depth`, ε-geklemmt),
`BlurGrid` (3×3-Gauß auf (Summe, Anzahl)), `SliceGrid` (trilineare Abtastung, Maske = Summe/Anzahl, sonst 0,5) –
kantenerhaltendes Hochskalieren einer Maske.

### 3.3 `permuter.cl` – Permute1x2 [belegt]
Liest die gepackte Netzausgabe, schreibt das image3d-Gitter; **wenn hdr_ratio ≥ 1: `A = s·(hdr_ratio − 1) + 1`**,
`B = b`. Aufruf FUN_00704390 → FUN_0071139c: hdr_ratio nur bei „hdr-ratio-Modell“ (Zustand+0xca8), sonst −1
(A = s). Porträt-Gitter bekommt `portrait_ratio` statt hdr_ratio.

### 3.4 `grid_blender.cl` (Porträt-Mischung, „PB“) [belegt: Kerne; Steuerung grob]
Wenn Porträt-TET ≠ long-TET (|Δ| > 0,001), > 0 und eine Porträtmaske (Selfie-Segmentierung) vorliegt
(FUN_00702b1c), läuft das Netz im Batch zweimal (hdr_ratio und portrait_ratio). `SplatMask*` legt die Maske ins
Gitter, `BlurMaskAndBlendGrids*`: `w = gauss3x3(Summe)/max(gauss3x3(Anzahl), 10)`, bei z = 0 ·z0_strength,
`Gitter = w·Porträt + (1−w)·Standard`; Varianten mit Offset-Begrenzung und „dunkel+neutral“-Dämpfung
(Neutralität aus R/G, B/G; smoothstep 0,05…0,20; z0-Anteil smoothstep 0,75…0,95). Konfiguration je PB-Modus in
FUN_00708418 (Property `persist.vendor.camera.hdrnet_v2.pb_mode`). Für die Front relevant, sobald eine Person im Bild ist.

### 3.5 `delta_y_color_lut_pipeline.cl` – ModifyAffineGrid1x2 [belegt]
Je Gitterzelle (x, y, z): Mittel aller Pixel des **mit dem aktuellen Gitter gerenderten** 256×192-Bildes
(FUN_0070ace4 → Renderer FUN_0072e93c mit input_image_gain = additional_gain, Dump „_delta_y_input_rgb“), die in
Zelle (x, y) liegen (16×16 Pixel je Zelle) und deren Führungswert in (z, z+1]/D fällt; `mean = clamp(Σrgb/n, 0, 1)^lut_input_gamma`
(Gamma 1/2,2 bei `hdrnet_delta_y_input_use_gamma`) [Wert der Gamma-Variable nicht nachgelesen], zeitlich
`mean = f·mean_alt + (1−f)·mean` (`mean_rgb_filter_strength`), `ΔY = LUT17³(mean)` (trilinear),
**`B += ΔY`**. Leere Zellen: mean = 0 (LUT(0)). Das ist die Anwendung der Front-Abstimmung `ltm_delta_y`
(GAMMA22, 17³) – Ort jetzt belegt.

### 3.6 Verstärkungsanpassung und Führungskurve für die Hardware [belegt]
- **FUN_00707a50** (ltm_pipeline_util.cc, „Only 1x2 grids supported“): multipliziert **Kanal 0 (A) jeder Zelle mit
  additional_gain**, B unverändert (half-float). FUN_00707e10: gleiche Aufgabe im Delta-Y-Pfad [Vermutung: gleiche Formel].
- **FUN_007078c4**: 128 Werte, `x_i = (i + 0,5)/128` (Konstante @0x323940 = 0,00390625, Schritt 1/128),
  `guide[i] = Σ slope_k·max(min(x_i·additional_gain, 1) − shift_k, 0)` (CCM/Mischmatrix = Identität).
- PackGuideCurve FUN_006f3da0 (kopiert 128 float → Ausgang `hdrnet_guide_curve`), PackAffineGrid FUN_006f4018/
  FUN_006f3e4c (half-float, Ausgang `hdrnet_affine_grid`, Form `hdrnet_affine_grid_shape`).

### 3.7 `renderer.cl` (GPU-Referenz der Anwendung; auf gs101 macht das die ITP-LTM) [belegt]
`GuidedBilateralSliceApply1x2`: `z = guide_lut(Y)` (lineare 1D-LUT), Gitter mit normierten Koordinaten
(u, v, z) trilinear (CLK_FILTER_LINEAR, Texelmitten, clamp-to-edge) → `Y' = A·Y + B`;
`RGB' = RGB·Y'/(Y + 1e−6)`, Ein-/Ausgang auf [0,1] geklemmt; Luma `0,298828/0,586914/0,114258` (cl_common.cl,
„BT.601 full-range“). Das bestätigt die in `ltm.md` 4.3 vermutete Farbrekonstruktion über Y'/Y.

### 3.8 Gesamtablauf pro Bild (LtmGpuPipeline::Run FUN_006fe2fc, PostProcess FUN_007035ac)
```
m        = Metadaten (FUN_006f3308, s. 4.3)
tet      = TET-Glättung log2 (FUN_00737760)                 # Gewichte short/long/portrait strength
hdr      = max(L, in)/max(S, in) ≥ 1                         # FUN_0073762c
gain     = max(S, in)/in ≥ 1                                 # FUN_007375ac  (in = m[4], input_tet)
pr       = max(P, in)/max(S, in) ≥ 1                         # FUN_007376b0  (Porträt)
(s,b)    = Netz(Bild, gain, hdr)  [+ Porträt-Batch mit pr]   # FUN_006fde88 → Predictor FUN_00717694
A,B      = Permute1x2: A = s·(hdr−1)+1                       # FUN_00704390
(A,B)    = GridBlender(Standard, Porträt, Maske)  falls PB  # FUN_00704adc
(A,B)    = Gauss3x3 + IIR(α = m[11], scale = hdr/hdr_alt)   # FUN_007093e4
B       += ΔY(LUT17³, mittleres Gamma-RGB je Zelle)  falls delta_y_enable   # FUN_007056d0
A       *= gain                                             # FUN_00707a50
guide[i] = g(min((i+0,5)/128·gain, 1))                      # FUN_007078c4
→ half-float-Gitter [16×12×8×2] + 128 float an HAL → TranslateLtm (ltm.md)
```

---

## 4. Vorverarbeitung des Netzeingangs (Frage 4)

### 4.1 Eingangsbild [belegt]
- HAL (liblyric_hwl FUN_00fcc310, WhiLocalToneMappingController) prüft das „scaled rgb image“: **256×192,
  3 Komponenten (Inhalt 3/4/5), je 16 Bit, Zeilenabstand 512 B, Ebenen-Offsets 0 / 0x18000 / 0x30000**
  (Puffer ≥ 0x48000) → planares RGB, 16 Bit. Herkunft: **G3AA** („G3AA erred making scaled RGB image“,
  `_stats_scaled_rgb_output_frame_`, Block `g3aa_rgb_scaler`/`g3aa-rgb-tapout`).
- catpipe (FUN_006f07d8/FUN_006efe60) importiert jede Ebene als OpenCL-Bild **CL_R / CL_SNORM_INT16**
  (Konstante 0x10d1000010b0) → Wert = int16/32767; negative Werte möglich („When our input is int16, we may get
  negative values“, predictor.cl). Für 8-Bit-Eingänge (Layout 0x10d) CL_UNORM_INT8.
- **Keine Verkleinerung, kein Gamma, kein Schwarzwert, keine CCM in catpipe** (Kern `Conv1WithHdrRatio[Input
  Halved]Planar[Valhall]` liest das 256×192-Bild direkt bilinear an Pixelmitten; `box_downsampler.cl`/
  `log_image_converter.cl` sind für andere Eingangsarten und werden im LTM-Pfad nicht benutzt [belegt für
  Planar-Pfad, Kernnamen nicht per Code-Verweis gefunden]).

### 4.2 Bildung der 4 Eingangskanäle (predictor.cl `PrepareHdrRatioInput`) [belegt]
```
rgb = max(0, clamp(additional_gain · rgb_in, 0, 1))
Y   = dot(rgb, (0.298828, 0.586914, 0.114258)) · hdr_ratio        # nicht geklemmt
in  = (rgb.r, rgb.g, rgb.b, Y)
```

### 4.3 Metadaten und Belichtungsgrößen (FUN_006f3308, Knoten-Ports) [belegt; Tag-Namen teils Vermutung]
| m[i] | Inhalt |
|---|---|
| 0 / 1 / 2 | viewfinder_short_tet / viewfinder_long_tet / final_portrait_tet (Log-Text in FUN_006f1a80) |
| 3 | Bild-TET = Belichtungszeit[ns]·Verstärkung·1e−6 (Ports 0x16c8 × 0x1798) |
| 4 | input_tet = m[3]·(Port 0x1730) [Vermutung: isp_gain] |
| 5 / 6 / 7 | live_hdr_manual_short/long/portrait_tet (Übersteuerung, wenn > 1e−8) |
| 8 | Reset (erstes Bild / Modellwechsel) |
| 9 / 10 / 11 / 12 | hdrnet_filter_strength short_tet / long_tet / grid / portrait_tet |
| 13 | delta_y_enable, delta_y_input_use_gamma |
| 14 | Port 0x1ad8, Vorgabe 1,0 (unklar) |
TET-Glättung FUN_00737760: `tet = exp2(s·log2(tet_alt) + (1−s)·log2(tet_neu))`, untere Schranke 2^−26,58,
s = jeweilige Stärke (Front 0,75); manuelle Werte und m[4] ungeglättet.

### 4.4 Farbraum / Lage im G3AA [Vermutung, offen]
Für **linear nach Schwarzwertabzug, LSC und Weißabgleich, wahrscheinlich nach CCM** sprechen: SNORM-int16 mit
negativen Werten (nach BLC), Belichtungsskalierung `additional_gain` (linear), Y·hdr_ratio als „Luma bei langer
Belichtung“, Delta-Y wendet ausdrücklich Gamma 1/2,2 an, BT.601-Luma auf RGB (Anzeige-Primärvalenzen).
G3AA enthält Linearization, BLC, DPC, LSC, DG, CCM, CSC, Gamma, GTM, Lightness, RGB-Scaler, RGB-Tapout; welche
davon vor dem RGB-Tapout aktiv sind und welcher Code 1,0 (Weißpunkt) entspricht, ist in liblyric_hwl (G3AA-Treiber,
FUN_010a0350) nicht untersucht. Achtung: läge der Tapout hinter dem FE-GTM (dem aus dem HDRnet-Gitter gemittelten
globalen Tonkurve, ltm.md 5), wäre das eine Rückkopplung – nicht geprüft.

---

## 5. Folgerungen für den Nachbau (libcamera)
- Das Netz ist jetzt **vollständig nachbaubar**: 4 Eingangskanäle, ~0,4 M Parameter, 256×192 → 12×16×8×2; eine
  numpy-Referenz (`hdrnet_np.py`) existiert; GPU-Umsetzung (GLES-Compute oder CPU-NEON) ist machbar
  (Modell 0 ≈ 31 M Multiplikationen-Additionen ≈ 0,06 GFLOP je Bild, Modell 1 ≈ ¼ davon [überschlagen]).
- Eingang selbst bilden: 256×192 lineares RGB (nach BLC/WB/CCM), auf „kurze TET“ normiert, [0,1];
  `hdr_ratio = long/short` aus unserer AE (Lichterschutz kurz, Zielbelichtung lang), `gain = short/ist`.
- Danach exakt wie 3.8; Anwendung im Shader wie ltm.md 6 / renderer.cl (Y'/Y-Skalierung, Führungs-LUT mit
  log(1+64x)/log 65, Bin-Mitten).
- Rechtliches: Gewichte sind Google-proprietär; nur lokal/privat nutzen (nichts veröffentlichen, nichts ins Repo).

---

## 6. Belege (Auswahl)

| Adresse | Inhalt |
|---|---|
| 0x247fe10 | Abschnitt filewrapper_toc (Zeiger auf 40-Byte-Eintragslisten) |
| FUN_0165fd4c | FileToc::Lookup (file_toc.cc) |
| FUN_00708914 / 0x708e60 / 0x708e6c | GetSavedTfModel(Model 0/1), TOC-Slots 0x247fe20/28 |
| FUN_00724d9c | TF-Modell + metadata + guide_coeffs laden (tf_model.cc) |
| FUN_00708d24 | Lambda: TOC-Lookup + Deobfuscate mit Schlüssel @0x279646 |
| FUN_014b7d84 / 014b7e0c / 014b82ac / 014b83d8 | Obfuscator-ctor (0x1000, simd) / Key(8 B) / Treiber (Zustand 0xC3) / Stück |
| FUN_007330bc, FUN_014b79c4 | OpenCL-Quelltext-Lader bzw. generischer Leser mit gleicher Entschleierung |
| FUN_006eae28 / 006f43b0 / 006eb1ec | Pipelines {0,1,1} / Slotwahl / persist.vendor.camera.hdrnet_v2.* |
| FUN_006f3308 / 006f1a80 | Metadatenstruktur / ProcessFrame (Logzeilen, Pack*) |
| FUN_006fe2fc / 006fde88 / 00717694 | LtmGpuPipeline::Run / Batch (hdr, gain, portrait) / Predictor::Run (Typ-4-Prüfung) |
| FUN_00737760 / 0073762c / 007375ac / 007376b0 | TET-Glättung / hdr_ratio / additional_gain / portrait_ratio |
| FUN_007035ac | LtmGpuPostprocessor::PostProcess (Reihenfolge 3.8) |
| FUN_00704390 / 0071139c | Permute (hdr_ratio bzw. −1) |
| FUN_007093e4 / 0070a230 | zeitliches Filtern (scale = hdr/hdr_alt, alpha = grid strength) |
| FUN_007056d0 / 0070ace4 | Delta-Y (Rendern mit gain, ModifyAffineGrid1x2) |
| FUN_00707a50 / 007078c4 | A·gain / 128er-Führungskurve |
| FUN_006f07d8 | Ebenen-Import CL_R/CL_SNORM_INT16 |
| liblyric FUN_00fcc310 | Prüfung 256×192×3×16 Bit planar |

Dekompilate: `dekompilat/catpipe-obf/` (Entschleierung, lokal ohne Voranalyse), `dekompilat/catpipe-hdrnet/`
(voll analysiertes Projekt), `dekompilat/catpipe-lokal/`, `dekompilat/lyric-g3aa/`. Skripte: `skripte-catpipe/`
(`Erkunde.java`, `erk.sh` = Ghidra auf dem Baurechner, `erk-lyric.sh`, `lok.sh`, `ptr.py`, `s.py`).
Ghidra-Projekte: lokal `projekte/catpipe/` (nur Import), voll analysiert auf dem Baurechner
`~/Projekte/Pixel6/quellen/ghidra-catpipe-voll` (375 s Analyse).

---

## 7. Offene Punkte
1. Name des bool-Eingangs, der Modell 1 wählt (Video? Porträt?) – Port-Bindung im CatNode-Rahmen nicht aufgelöst.
2. G3AA-RGB-Tapout: Blockreihenfolge (vor/nach CCM, GTM, Gamma), Bitausrichtung (welcher int16-Wert = 1,0).
3. metadata.pb Feld 6 (= 24, nur Modell 0) und Feld 2.4 ([1,2,3]), Feld 5.
4. Delta-Y: Zahlenwerte `lut_input_gamma` (vermutlich 1/2,2) und `mean_rgb_filter_strength`; FUN_00707e10 im Detail.
5. Padding der Mali-Faltung (`padding`-Parameter) vs. TF-SAME; FP16-Nutzung auf dem Gerät.
6. GridBlender-Parameter je PB-Modus (FUN_00708418) und z0_blend_weight_strength.
7. `lib_cpi/*.obf` (anderes, phrasenbasiertes Verfahren) – für LTM nicht nötig.
