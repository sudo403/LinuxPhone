# K.6c – Androids Abstimmung der Hauptkamera (GN1 „nagual“) für libcamera

Stand 2026-10-25. Ziel: `s5kgn1.yaml` für die Simple-Pipeline mit unserem Software-ISP, nach demselben Verfahren wie
`imx386.yaml` für die Ultraweit (Vorbild: `2026-10-25-k6a-uw-abstimmung.md`). Nichts gebaut, nichts aufs Handy.
Kennzeichnung: **[belegt]** = in den Daten bzw. im Code gesehen, **[Vermutung]** = abgeleitet.

## Ergebnis
- `s5kgn1.yaml` (208 554 Byte, SHA-256 `7dc0882c9127b407732e2d6484811d9f70f29b475748b440f6ef31e10e33d3aa`):
  `/mnt/daten/pixel6/rea/k6-gn1-tuning/s5kgn1.yaml`, Kopie mit allen Zwischenständen auf dem Baurechner
  unter `stock/kamera-tuning/k6c/`. Die Werte sind Google-proprietär und gehören deshalb nicht ins Repo.
- Reihenfolge wie bei der Ultraweit: `BlackLevel` 4096 · `Awb` (bayes) · `Ccm` · `Lsc` (33×25, Fade 16…64) · `Look`
  (Tonkurve + CLUT, Fade 8…24) · `Adjust` · `Agc` (0,02 / 0,9 / 1,5 / 66667 / 4,0) · `Denoise` (unverändert von der
  Front). Es gibt kein `Ltm`. Die Datei lädt mit PyYAML. Die längste Liste hat 825 Einträge (LSC), die CLUT steht in
  17 Teillisten zu je 289 Werten.
- Werkzeuge:
  - `tools/lyric-tuning/k5a_yaml.py` hat ein neues Profil `--sensor s5kgn1`.
  - `tools/lyric-tuning/k5a_lsc.py` steigt jetzt über die zusätzlichen Ebenen `EXPOSURE_TIME_MSECS` und `LED` bis
    zur BV-Ebene ab (siehe LSC).
- **Gegenprobe [belegt]:** Mit den geänderten Werkzeugen ist `imx355.yaml` byteidentisch zu
  `pmaports/temp/libcamera/imx355.yaml` (`97b12e99…`) und `imx386.yaml` byteidentisch zu
  `pmaports/temp/libcamera/imx386.yaml` sowie `k6a/imx386.yaml` (`5d854601…`). `lsc.json` (Front),
  `lsc_sandworm.json` und `look_sandworm.json` werden ebenfalls byteidentisch neu erzeugt. Die `basic`-Tabellen aus
  `k6_carve_basic.py` sind byte-gleich zu `k6a/basic/` (`libg3a.so` `0999c1b9…`). `nagual_snapshot_cc.txt` ist gleich
  der Datei aus K.6a.

## Welche Abstimmungsdatei gilt für 4080×3072?
Für nagual gibt es keine `_wide`-Variante. Die Basisdatei heißt `slider_rear_nagual_normal.binarypb` (612 KB, alle
25 Blöcke), dazu kommen 15 Moduszusätze, die jeweils nur einzelne Blöcke enthalten (meist `lsc`, manchmal `blc` oder
`nsmix`).

- **Zuordnung über die Fallback-Tabelle [belegt]:** `slider_fallback_map.binarypb` lässt sich als
  `apcamera.TuningUsecaseMap` dekodieren (= `desc/fallback.txt`, Kopie `k6c/fallback_map.txt`). Für Sensor 7 (nagual)
  zeigen `FULL_4_3_FULL_15_30FPS` × {VIEWFINDER, VIEWFINDER_TORCH, VIEWFINDER_NIGHTSIGHT, SNAPSHOT, SNAPSHOT_TORCH,
  VIEWFINDER_3P, SNAPSHOT_3P, …} auf den kanonischen Fall `BINNING2X2_16_9_720P_240FPS / VIDEO_RECORDING_3P`. Dessen
  Datei (`…_binning2x2_16_9_720p_240fps_video_recording_3p.binarypb`, 66 Byte) enthält einen **leeren**
  `TuningTreeSet`. Bei Front und Ultraweit ist es genauso: medusa geht auf `full_16_9_720p_15fps_viewfinder_3p`,
  sandworm auf `binning2x2_4_3_full_15_30fps_viewfinder`, beide ebenfalls leer.
- Daraus folgt [Vermutung, gestützt durch den HAL-String „TuningUsecaseData does not contain the requested sub block
  tuning tree for“]: Fehlt ein Block, nimmt die HAL ihn aus der Basisdatei. Sucher und Foto im 4:3-Vollmodus laufen also
  vollständig mit `slider_rear_nagual_normal.binarypb`. Diese Datei verwenden wir.
- Nur Videoaufnahmen von Drittanbieter-Apps im 4:3-Vollmodus (`FULL_4_3…/VIDEO_*_3P`) haben einen eigenen
  LSC-Zusatz (`…_full_4_3_full_15_30fps_video_recording_3p`). Er hat dieselben Tabellen, nur andere BV-Schwellen.
- Zuordnung des Modusnamens [Vermutung, aus Größe und fps]: `FULL_4_3_FULL_15_30FPS` = HAL-Modus 0 (4080×3072,
  7,5–30 fps) = unser Linux-Modus. `BINNING2X2_4_3_FULL_15_30FPS` = HAL-Modus 3 (2032×1536). Ausdrücklich **nicht**
  gewählt wurde `…_binning2x2_4_3_full_15_30fps_snapshot_3p`, obwohl „binning“ im Namen steht: Die 4080×3072-Ausgabe
  ist für die HAL der „full“-Modus, weil das Tetra-Binning im Sensor geschieht.

## Quellen je Algorithmus

| Algorithmus | Quelle | Gewählt |
|---|---|---|
| BlackLevel | `slider_rear_nagual_normal.binarypb` → `blc` | 63,89–63,98 bei 10 Bit → 4096 passt |
| Awb (Graupunkte, Start) | `ghawb_tuning_nagual_snapshot_basic` aus `libg3a.so` | 9 Graupunkte 1800…7500 K, `initial_cct` 4100 |
| Ccm | `ghawb_tuning_nagual_snapshot_color_control.pb` | Satz „natural“, **BV 900..1150** |
| Lsc | `slider_rear_nagual_normal.binarypb` → `lsc` | Belichtung ≤ 67 ms / LED aus / BV −4,13…20, vier CCT-Tabellen 33×25 |
| Look | `slider_rear_nagual_normal.binarypb` → `gamma`, `clut` | Tonkurve, CLUT **BV −4,13…0,81 / CCT 1…4800** |
| Agc, Denoise | eigene Werte (K.5b/K.5d, wie bei der Ultraweit) | – |

### Graupunkte [belegt]
- (R/G, B/G): 7500 0,3903/0,8022 · 6500 0,4123/0,7491 · 5500 0,4642/0,6892 · 5000 0,4584/0,6319 ·
  4100 0,4717/0,4674 · 3800 0,5618/0,5262 · 2800 0,7457/0,4388 · 2300 0,9270/0,3734 · 1800 1,2897/0,2203.
  Snapshot und Video haben dieselben Punkte. `initial_cct` ist 4100.
- **Zweite Quelle:** `ghawb_para_lut_rear.binarypb` (`CalibratedLutCctRadius`; „rear“ ohne „_wide“ = Hauptkamera)
  bestätigt die Werte. `points_golden_line1` stimmt bei 7500/6500/5000/3800/2800/2300/1800 K exakt mit der
  basic-Tabelle überein, `points_golden_line2` bei 4100/3800 K. Die Punkte 15000/10000/1500 K stehen nur in der LUT,
  5500 K steht nur in basic (dasselbe Muster wie bei Front und Ultraweit).
- Die B-Verstärkung bei 1800 K ist 4,54 (sandworm 10,3, Front 5,7).

### CCM [belegt]
- nagual „natural“ hat die BV-Stufen 840..960, 900..1150, 1100..1216 und 1200..1299.
  - **900..1150 und 1100..1216 sind identisch.** Wie bei sandworm wurde 900..1150 gewählt (mittlere Helligkeit,
    entspricht der Front-Stufe 940..1150).
  - **Anders als bei sandworm** weicht 840..960 ab, und zwar nur bei Warmlicht. 2400–3500 K hat dort die
    Rot-Diagonale 1,79 statt 1,55, 2300–2650 K hat 2,66 statt 2,36.
  - 1200..1299 hat für alle CCT nur eine Matrix (Rot-Diagonale 2,08).
- Die Sätze „artificial“ und „flash“ sind bei nagual **nicht** mit „natural“ identisch (bei sandworm schon). In der
  gewählten Stufe 900..1150 gilt aber artificial = natural. Flash weicht bei 3400–4600 und 2400–3500 K ab, das ist
  ohne Blitz bedeutungslos. Artificial weicht nur in der Stufe 840..960 bei 3400–4600 K ab (bis 0,26).
- Neu gegenüber sandworm: `mcc_enable_flag: True` mit `mcc_ccm_value` je Bereich. In der gewählten Stufe gilt
  `mcc_ccm_value` = `ccm_value`, das Flag hat dort also keine Wirkung.
- CCT-Bereiche: 2300–2650 / 2400–3500 / 3400–4600 / 4400–5900 / 5800–7100. Daraus werden Plateaus mit den
  Stützstellen 2400/2650/3400/3500/4400/4600/5800/5900. Der unterste Bereich beginnt bei 2400 statt 2500 (sandworm),
  deshalb liegt die erste Stützstelle bei 2400.
- Die Matrizen sind eigene nagual-Daten. Die Rot-Diagonale liegt bei 1,47–2,36 (sandworm 1,58–1,84). Am stärksten
  ist 2300–2650 K mit 2,36/2,30.

### LSC [belegt, außer wo markiert]
- **Andere Baumstruktur:** Oben steht `EXPOSURE_TIME_MSECS` (Knoten ≤ 67 ms und 100…1001 ms), darunter `LED` (aus
  ≤ 0,0001 / an 1), dann `BV`, dann `CCT`. Front und Ultraweit beginnen direkt mit BV.
  - `k5a_lsc.py` wählt deshalb jetzt Belichtung ≤ 67 ms (unsere längste Bilddauer ist 66,7 ms) und LED aus.
  - Danach geht es unverändert weiter: BV −10…−6,4 und −4,13…20, CCT 1…2500 / 2650…3100 / 3500…4900 / 5400…9900.
  - LSC-Stützstellen: 2500/2650/3100/3500/4900/5400.
- Die vier hellen Tabellen sind **byte-gleich** (Hash über alle Kanäle) in allen diesen Dateien bzw. Zweigen:
  - beide Belichtungszweige der Basisdatei,
  - `…_full_4_3_full_15_30fps_video_recording_3p`,
  - `…_binning2x2_4_3_full_15_30fps_snapshot_3p`,
  - `…_full_16_9_720p_30fps_viewfinder`.

  Es unterscheiden sich nur die BV-Schwellen: −2 statt −4,13 in den 3P-Zusätzen und −8,85 bei Langzeitbelichtung.
  Die Wahl des Zweigs ist für die Tabellen also unkritisch.
- Gitter 33×25, Mitte 1,0. Ecken: G ×4,04–4,32 (sandworm 4,2–4,7, Front 3,5–3,8), R/G 1,01–1,21, B/G 0,99–1,06. Die
  Ecken unterscheiden sich um bis zu ~6 %, die Tabellen sind also etwas weniger symmetrisch als bei sandworm.
- Die Dunkelstufe ist wie bei sandworm **nicht neutral**: G bleibt 1,0, die Farbe wird aber weiter korrigiert (Ecke
  R/G bis 1,21 bei < 2500 K). Wie bisher wird nur die helle Stufe übernommen. Unser Lsc blendet bei hoher
  Verstärkung nur die Helligkeit aus. Das ist dem Android-Verhalten ähnlich, aber kein exakter Nachbau.
- **Abdeckung des Feldes:**
  - [Vermutung, gut gestützt] Androids Gitter liegt in Sensorkoordinaten über dem aktiven Feld (4080×3072, 2×2 aus
    8160×6144) und nicht über dem Ausgabebild. Begründung: Dieselbe Tabelle gilt laut den oben genannten
    Moduszusätzen für 4080×3072, für den 16:9-Ausschnitt 4080×2288 (oben 392 Zeilen weggeschnitten) und für das
    2×2-Binning 2032×1536. Eine Tabelle über dem Ausgabebild müsste sich beim Ausschnitt ändern.
  - Unser Linux-Modus 4080×3072 hat den Ausschnitt (0,0,4080,3072) = `NATIVE_SIZE`/`CROP_BOUNDS`
    (`0071-s5kgn1.patch`) [belegt]. Der Lsc von libcamera bildet das Gitter deshalb 1:1 ab.
  - Kleine offene Abweichung: Laut K.6-REA beginnt der Ausschnitt der HAL in Modus 0 bei x = 16 im
    Halbpixel-Raster. Das entspricht wenigen Pixeln gegenüber einer Gitterzelle von ~127 Pixeln und ist
    vernachlässigbar.
- **Ausrichtung [belegt]:** Die HAL schreibt beim Streamstart `0x0100 = 0x0103` (16 Bit), also `0x0101 = 0x03` (H+V
  gespiegelt). Das steht in `k6-tabellen/gn1.json` → `stream_an`, und unser Treiber macht es genauso. Der Treiber
  hat keine HFLIP/VFLIP-Controls, libcamera kann also nichts zusätzlich spiegeln. Die Tabellen gelten damit in
  derselben Ausleserichtung wie unter Android.
- ALSC/„dysco“: `enable_dysco: True` (17×13-Tint-Profile, `dysco_dynamic_param`) wird wie bei sandworm nicht
  übernommen. `enable_alsc` ist nicht gesetzt.

### Look [belegt]
- Tonkurve (65 Punkte, r = g = b): **identisch mit Front und Ultraweit**. Nur der Knotenbereich ist GAIN 1…1,01
  statt 1…128, das spielt keine Rolle. Die statische CLUT-Einstellung (YUV→RGB, Eingangs-LUTs aus) ist ebenfalls
  gleich.
- CLUT-Stufen: BV −10…−6,4 ist neutral (Abstand zur Front-Dunkelstufe 0,0002). In BV −4,13…0,81 sind beide
  CCT-Spalten gleich. Bei BV 3,93…20 ist < 4800 K gleich der Normalstufe, ≥ 5200 K ist stärker. Das ist dasselbe
  Muster wie bei Front und Ultraweit.
- Gewählt wurde die Normalstufe. Sie ist **byte-gleich mit der sandworm-Normalstufe**, die Rückkameras teilen also
  ihren Look. Von der Front weicht sie um bis zu 0,022/0,024 ab. `gainFadeStart/End` sind 8/24 wie bisher.

## Quad-Bayer / Remosaic
- In den nagual-Abstimmungsdateien (Basis und alle untersuchten Zusätze) gibt es keinen Remosaic-, QBC-, Tetra- oder
  Quad-Block [belegt, Textsuche]. Die Blöcke sind dieselben wie bei einem normalen Bayer-Sensor (`dmsc`, `dpc`,
  `hqdns`, `gtnr`, `disparity` für PD …).
- Remosaic gibt es in Googles HAL nur als eigene Pfade: die Parameter `RemosaicV1/V4…`, `enable_sensor_qbc_remosaic`,
  `enable_wide_remosaic`, `overwrite_sensor_remosaic_wb_gains_*` und die virtuelle Kamera `NAGUALRM` [belegt,
  Strings/K.6-REA]. Laut K.6-REA gehören sie zum 50-MP-Satz v3/`full50mp` (8160×6144) [Vermutung].
- Für 4080×3072 (Tetra-2×2-Binning im Sensor) liefert der Sensor ein gewöhnliches Bayer-Bild. Android behandelt
  diesen Modus mit der normalen Basisabstimmung, ein Sonderfall für Quad-Bayer ist nicht nötig. Den Quad-Bayer-Patch
  0006 unserer libcamera braucht dieser Modus nicht.
- Der Zusatz für `BINNING2X2_4_3` hat einen leicht anderen Schwarzwert (Gb/B 63,79–63,94 statt 63,91–63,98). Für
  unseren Modus gilt der Basiswert.

## Unterschiede zu sandworm/medusa (Kurzfassung)
- **Abstimmungsdatei:** „normal“ statt „wide“.
- **LSC-Baum:** zwei zusätzliche Ebenen (Belichtungszeit, LED); die Tabellen hängen nicht vom Modus ab.
- **CCM:**
  - Die Stufe 840..960 weicht bei Warmlicht ab.
  - artificial/flash sind nicht gleich natural (in der gewählten Stufe gilt aber artificial = natural).
  - Es gibt `mcc_ccm_value` (wirkungsgleich).
  - Der unterste CCT-Bereich beginnt bei 2400 statt 2500.
- **Graupunkte:** eigene Werte, die Hauptkamera ist weniger blau-schwach (B ×4,5 bei 1800 K).
- **Look:** Tonkurve wie alle anderen, CLUT gleich sandworm.

## Näherungen und Annahmen (wie bei der Ultraweit)
- AWB-`priors` flach, `transversePos/Neg` 0,02, `AwbAuto` 2000…7500 K: Diese Werte stammen von der Front, nicht von
  Android.
- Die CCM wird nicht nach BV umgeschaltet. LSC und CLUT kommen aus je einer festen BV-Stufe.
- `Agc` statt Googles AE (gABC `gabc_rear_*` in `libg3a.so` nicht ausgewertet; `gcam-ae-dienst` ist auf
  „OrioleFront“ abgestimmt). Es gibt kein `Ltm`, obwohl der `ltm`-Block der Basisdatei Filterstärken 0,75 setzt.
- Das Rauschmodell `Denoise` wurde an der Front gemessen und ist für den GN1 ungeprüft. Das binnende 2,4-µm-Pixel
  rauscht vermutlich weniger, die Stärken sind daher wahrscheinlich zu hoch.
- Die Einzelkalibrierung (`golden_sensor_factory_calibration_data`, OTP/EEPROM) wird nicht genutzt.

## Nachbau (Daten nur auf dem Baurechner unter `stock/kamera-tuning/`, alles mit `python3 -I`)
```
pbdec.py desc/clean.fds .ghawb.tuning.ColorControlTuningTable desc/g3a/ghawb_tuning_nagual_snapshot_color_control.pb 100000 > k6c/nagual_snapshot_cc.txt
k6_carve_basic.py apex-camhal/lib64/libg3a.so k6c/basic/
pbdec.py desc/clean.fds .ghawb.tuning.BasicTuningTable k6c/basic/ghawb_tuning_nagual_snapshot_basic.pb 100000 > k6c/nagual_snapshot_basic.txt
pbdec.py desc/clean.fds .apcamera.TuningUsecaseData apex-camhal/etc/lib64/camera/slider_rear_nagual_normal.binarypb 100000 > k6c/nagual_tuning_full.txt
k5a_lsc.py k6c/nagual_tuning_full.txt k6c/lsc_nagual.json
k5b_look.py k6c/nagual_tuning_full.txt k6c/look_nagual.json
k5a_yaml.py --sensor s5kgn1 k6c/nagual_snapshot_cc.txt k6c/nagual_snapshot_basic.txt k6c/lsc_nagual.json k6c/s5kgn1.yaml k6c/look_nagual.json
```
Belege zum Gegenlesen:
```
pbdec.py desc/clean.fds .apcamera.TuningUsecaseMap apex-camhal/etc/lib64/camera/slider_fallback_map.binarypb 100000 > k6c/fallback_map.txt
pbdec.py desc/clean.fds .ghawb.tuning.CalibratedLutCctRadius apex-camhal/etc/camera/ghawb_para_lut_rear.binarypb 100000 > k6c/paralut_rear.txt
```
Die dekodierten Moduszusätze liegen ebenfalls in `k6c/` (`nagual_binning2x2_4_3_…`, `nagual_full_4_3_…`,
`nagual_full_16_9_720p_…`).

## Offen (Gerätetest)
- Die Datei nach `temp/libcamera/s5kgn1.yaml` übernehmen (ersetzt den Graue-Welt-Platzhalter aus K.6b) und das Paket
  bauen. Das ist ein eigener Schritt und braucht die Freigabe des Nutzers. Voraussetzung: Der GN1 läuft am CSIS
  (Patch 0073 „noch nicht am CSIS“).
- **Bayer-Ordnung:** Der GN1-Treiber hat dafür einen Modulparameter `bayer` (Standard 1 = GRBG, „am Bild zu
  bestimmen“). LSC und AWB wirken je Farbkanal. Ist die Ordnung falsch, werden R- und B-Tabellen bzw. -Verstärkungen
  vertauscht. Deshalb zuerst mit dem Testbild prüfen.
- LSC am Gerät prüfen: Ecken bei Gleichlicht (weiße Wand), Ecken-Verstärkung ×4,0–4,3, Asymmetrie ~6 %. Ein Fehler
  in der Ausrichtung würde hier sichtbar.
- Graufelder, Kunst- und Tageslicht gegen Ultraweit, Front und Android vergleichen. Bei Warmlicht im Dunkeln (BV
  < 900) würde Android die stärkere 840..960-CCM nehmen. Prüfen, ob das sichtbar fehlt.
- Das Rauschmodell für den GN1 messen (K.5d-Verfahren), statt die Front-Werte zu nehmen.
