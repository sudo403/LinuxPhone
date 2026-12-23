# Wie Android die Frontkamera entrauscht (REA, K.5d-Vorarbeit)

Stand 2026-10-25. Quellen: Front-Abstimmung `slider_front_medusa_normal.binarypb` (dekodiert,
`stock/kamera-tuning/desc/front_tuning_full.txt`, nur Baurechner), HAL `liblyric_hwl.so` (Ghidra-Projekt
`quellen/ghidra-lyric`, Dekompilat `quellen/ghidra-lyric/k5d-dns/`, Skript `tools/hal-sfr/DecompStrings.java`).
**[belegt]** = im Dekompilat/in den Daten gesehen, **[Vermutung]** = Schluss aus Namen/Werten.

## Kurzfassung

1. Android entrauscht **in der ISP-Hardware**, nicht in Software. Die HAL übersetzt nur Abstimmwerte in Register
   (`TranslateHqdns`, `TranslateGtnr`, `TranslateNsmix`, `TranslateSnadd`, `TranslateNfltr`). Wie die Filter
   rechnen, steht nicht in der HAL. Sie verrät aber das **Rauschmodell** und die **Stärken je Verstärkung**.
2. Die Front nutzt drei Stufen, alle `enable: True` **[belegt]**:
   - **HQDNS** (ITP-Block `drivers/itp/blocks/hqdns.cc`): räumlich, auf Bayer, mit Rauschtabelle σ(Helligkeit)
     getrennt für G und R/B.
   - **GTNR** (TNR-Align + TNR-Merge): zeitlich über mehrere Bilder, Bewegungsschätzung auf einer
     5-stufigen Pyramide (MSA), Rauschkarte (NM) aus der Hardware. Das ist der Hauptteil im Sucher und im Video
     (auch die Video-Abstimmung überschreibt nur `gtnr` und `gtnr_sharpener`).
   - **NSMIX/SNADD/NFLTR**: Schärfen und gezieltes **Wieder-Hinzufügen** von feinem Rauschen (`*_noise_add_*`,
     Haut/Himmel/Gras-Masken). Das ist Bildwirkung, keine Rauschminderung.
3. Für uns direkt nutzbar: die HQDNS-Rauschtabelle (σ je Helligkeit und Gesamtverstärkung, ×Weißabgleich) und
   die GTNR-Mischgewichte. Die Filterkerne selbst müssen wir selbst entwerfen.

## HQDNS – räumlich auf Bayer

`TranslateHqdns` (`FUN_00759d60`), Hilfen `FUN_0075ad90`, `FUN_0075b0b0`, `FUN_0075b1c0` **[belegt]**:

- `std_lut_y[8]` → σ-Tabelle **für G**, `std_lut_c[8]` → σ-Tabelle **für R/B** (Fehlertexte `std_lut_x_g is
  invalid` / `std_lut_x_rb is invalid`). Werte ×4095 → 12 Bit; zwischen den Stützstellen linear (Steigungen
  ×2048 vorberechnet).
- Stützstellen (Konstante `0x206360`): **x = 0, 64, 128, 256, 640, 1024, 2048, 4095** (12-Bit-Helligkeit).
- `std_factor_r/g/b` × **WB-Verstärkung des Kanals** × 16 → Register (6 Bit). Die Tabelle gilt also vor dem
  Weißabgleich; R/B werden um ihre WB-Verstärkung mehr entrauscht.
- `shading_param_a` ×16384 (4 Register, je Bayer-Kanal) **[Vermutung]**: Ausgleich für das durch LSC verstärkte
  Randrauschen.
- Weitere Regler direkt ins Register: `slope_est_support`, `slope_thresh_high/low`, `max_slope_high/low`
  (Kanten-/Gradientenschätzung → kantenerhaltend), `residual_coring_reduce`, `residual_limit_reduce`
  (muss ≥ 1 sein, 8192/Wert als Kehrwert), `g/rb_lpf_for_g/rb_denoise` (Tiefpass-Auswahl je Kanal),
  `return_noise_*` (bei der Front 0 = kein Zurückmischen).

σ der G-Tabelle der Front (Anteil von Vollaussteuerung, CCT-Knoten bis 9000 K, gleich für `std_lut_c`) **[belegt]**:

| Verstärkung | x=0 | 64 | 128 | 256 | 640 | 1024 | 2048 | 4095 | coring/limit | max_slope hi/lo |
|---|---|---|---|---|---|---|---|---|---|---|
| 1   | .00063 | .0010 | .0018 | .0024 | .0034 | .0042 | .0059 | .0081 | 19/160 | 400/200 |
| 2   | .00063 | .0014 | .0024 | .0032 | .0049 | .0061 | .0083 | .0117 | 17/140 | 350/200 |
| 4   | .0020 | .0030 | .0036 | .0045 | .0067 | .0081 | .0111 | .0150 | 15/120 | 300/200 |
| 8   | .0033 | .0039 | .0039 | .0065 | .0097 | .0100 | .0142 | .0198 | 13/104 | 250/150 |
| 16  | .0049 | .0049 | .0049 | .0081 | .0128 | .0137 | .0193 | .0271 | 11/90 | 0/0 |
| 32  | .0090 | .0090 | .0090 | .0108 | .0179 | .0190 | .0269 | .0381 | 9/72 | 0/0 |
| 64  | .0120 | .0120 | .0120 | .0120 | .0188 | .0237 | .0332 | .0469 | 7/56 | 125/80 |
| 96  | .0186 | .0200 | .0200 | .0246 | .0306 | .0436 | .0586 | .0926 | 5/40 | 50/20 |
| 128 | .0158 | .0200 | .0356 | .0356 | .0356 | .0436 | .0636 | .0936 | 1/6 | 50/20 |

Die Werte folgen dem Schrotrauschen: σ wächst mit √Helligkeit (1024 → 4095: ×1,93) und etwa mit √Verstärkung
(1 → 2 → 4 → 8: ×1,44/×1,28/×1,32). Unten flacht die Kurve auf das Leserauschen ab.

## GTNR – zeitlich mit Bewegungsausgleich

`TranslateGtnr` (`FUN_0074d9f0`, `FUN_0074e640`), Align-Treiber (`FUN_00f6e3e0`) **[belegt]**:

- Statisch: `num_pyramid_levels: 5`, `enable_luma_levels` alle an, `enable_mvlpf` (Glättung der Bewegungsvektoren),
  `enable_inpainting`, `enable_zero_motion_vector_check`.
- Align: MSA-Bewegungsschätzung über die Pyramide, Rauschkarte („nm process“), Bewegungsvektoren je Kachel.
  Fallen Ausrichtung oder Rauschkarte aus, wird das Bild **ohne** zeitliches Entrauschen weitergegeben.
- Merge je Pyramidenstufe: `min_curr_weights[5]` (Mindestanteil des aktuellen Bildes), `noise_factors[5]`
  (Rauschschwelle je Stufe), `chroma_noise_factor`, `motion_penalty_strength`, `matching_error_weighting`,
  `motion_sigmoid_theta` (Übergang ruhig → bewegt).
- `noise_scale_gains[32]` (radial, 1,04 → 1,01) und die LSC-Tabellen (`FUN_00750b50` schneidet sie zu): mehr
  Entrauschen am Rand, wo LSC verstärkt.
- Der Übersetzer liest **RGB-Gamma** und **RGB→YUV** der Abstimmung sowie die **GTM-Verstärkung** (`FUN_0074fcf0`,
  `gtm_gain is empty`). **[Vermutung]**: GTNR mischt in YUV nach der Gamma und rechnet das Rauschmodell durch
  Gamma-Steigung und GTM in diesen Raum um. Deshalb kennt Android σ an jeder Stelle der Kette, auch dort, wo die
  Tonwertanpassung Schatten anhebt.

Mischgewichte der Front (Pyramidenstufe 0…4, Prescaler 1) **[belegt]**:

| Verstärkung | min_curr_weights | noise_factors | chroma | motion_penalty |
|---|---|---|---|---|
| 1–4   | .40 .40 .50 .50 .50 | .60 .40 .30 .25 .125 | .50 | .8 → .7 |
| 8–16  | .40 .40 .50 .50 .50 | .50 .50 .25 .25 .125 | .50 | .6 → .5 |
| 32    | .40 .40 .50 .50 .50 | .50 .25 .25 .125 .125 | .50 | .4 |
| 64    | .45 .45 .55 .55 .50 | .50 .25 .25 .125 .125 | .50 | .3 |
| 96    | .35 .35 .35 .40 .50 | .50 .50 .25 .25 .125 | .25 | .2 |
| 128   | .20 .20 .20 .20 .50 | 1 1 .5 .5 .25 | .25 | .1 |

Das aktuelle Bild zählt also mindestens 35–50 %. Erst bei sehr hoher Verstärkung (128) darf die Vergangenheit
80 % ausmachen. Das ist eine **vorsichtige** Mittelung über etwa 2–3 Bilder, keine Langzeitbelichtung.

## NSMIX / SNADD / NFLTR – Bildwirkung

- **NSMIX**: Schärfen nach Textur/Kante (fein/breit, hell/dunkel), Halo-Schutz, lokaler Kontrast und
  `*_noise_add_*` / `*_noise_extra_power_dark` = feines Rauschen kontrolliert zurückgeben (gegen „Wachsgesicht“).
- **SNADD**: Haut-/Himmel-/Gras-Masken verringern Schärfe und zurückgegebenes Rauschen (Haut −60 %/−25 %).
- **NFLTR**: an, ohne Parameter.
- **GTNR-Sharpener**: Rauschmodell-LUTs (`noise_model_lut_level_*_y[9]`, radial), Schärfen nach dem TNR.

Für den Software-ISP erst einmal unwichtig: Ohne Entrauschen gibt es nichts zurückzugeben.

## Was das für libcamera heißt (Vorschlag)

Unsere Kette: RAW10 → GPU-Debayer in **einem** Durchlauf (Schwarzwert, AWB, LSC, CCM, LTM, Tonkurve, CLUT;
9,4 ms/Bild). Ein räumliches Filter braucht Nachbarschaften, also einen **eigenen Durchlauf vor dem Debayer**.

- **Stufe 1 – HQDNS-ähnlich (räumlich, vor LSC/LTM):** neuer GPU-Durchlauf auf den Bayer-Rohdaten, je Farbe
  5×5 gleicher Farbe, kantenerhaltend (Sigma-/Bilateralfilter mit Schwelle k·σ), σ aus Androids Tabelle oben
  (Gesamtverstärkung = Analog × Digital, Helligkeit nach Schwarzwert, G bzw. R/B mit WB-Faktor). Ausgabe in
  eine Zwischentextur (≥ 10 Bit), der bestehende Debayer liest daraus. Am meisten Wirkung bei Schatten, die die
  LTM ×2 anhebt; Kosten geschätzt 3–6 ms GPU.
- **Stufe 2 – GTNR-light (zeitlich, ohne Pyramide):** das vorige Ergebnis mischen, wenn die Abweichung
  < noise_factor·σ ist, sonst das aktuelle Bild nehmen; Mindestanteil aktuelles Bild 0,4–0,5 wie Android.
  Bringt in ruhigen Szenen viel, ohne Bewegungsausgleich drohen aber Schlieren bei Bewegung. Erst nach Stufe 1.
- Rauschzugabe/Schärfen (NSMIX) erst danach, falls das Bild zu glatt wirkt.
