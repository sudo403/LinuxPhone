# K.6a – Androids Abstimmung der Ultraweitkamera (IMX386 „sandworm“) für libcamera

Stand 2026-10-25. Ziel: `imx386.yaml` für die Simple-Pipeline mit unserem Software-ISP, genauso aus Androids
eigener Abstimmung wie `imx355.yaml` für die Front in K.5a (Vorbild: `docs/kamera/2026-10-24-k5a-ledger.md`).
Nichts gebaut, nichts aufs Handy.

## Ergebnis
- `imx386.yaml` (208 KB, SHA-256 `5d854601…`): `/mnt/daten/pixel6/rea/k6-uw-tuning/imx386.yaml`, Kopie auf
  dem Baurechner unter `stock/kamera-tuning/k6a/`. Google-proprietäre Werte → nicht ins Repo.
- Reihenfolge: `BlackLevel` 4096 · `Awb` (bayes) · `Ccm` · `Lsc` (33×25, Fade 16…64) · `Look` (Tonkurve + CLUT,
  Fade 8…24) · `Adjust` · `Agc` (0,02 / 0,9 / 1,5 / 66667 / 4,0) · `Denoise`. Den `Denoise`-Block übernimmt die Datei
  unverändert von der Front, ein `Ltm` fehlt. Das YAML lädt fehlerfrei mit PyYAML. Die längste Liste hat 825 Einträge
  (LSC), die CLUT ist in 17 Teillisten zu je 289 Werten aufgeteilt.
- Generator: `tools/lyric-tuning/k5a_yaml.py` hat jetzt Sensorprofile (`--sensor imx355|imx386`, Standard imx355).
  **Gegenprobe:** Ohne Schalter ist die erzeugte Front-Datei byteidentisch zur installierten
  `pmaports/temp/libcamera/imx355.yaml` (r29).

## Quellen je Algorithmus

| Algorithmus | Quelle | Gewählt |
|---|---|---|
| BlackLevel | `slider_rear_sandworm_wide.binarypb` → `blc` | 63,6–63,9 bei 10 Bit → 4096 (16 Bit) passt |
| Awb (Graupunkte, Start) | **`ghawb_tuning_sandworm_snapshot_basic`** aus `libg3a.so` (neu geschnitten) | 9 Graupunkte 1800…7500 K, `initial_cct` 4100 |
| Ccm | `ghawb_tuning_sandworm_snapshot_color_control.pb` | Satz „natural“, **BV 900..1150** |
| Lsc | `slider_rear_sandworm_wide.binarypb` → `lsc` | helle BV-Stufe −2,41…20, vier CCT-Tabellen 33×25 |
| Look | `slider_rear_sandworm_wide.binarypb` → `gamma`, `clut` | Tonkurve (ein Knoten), CLUT **BV −2,41378…0,81 / CCT 1…4800** |
| Agc, Denoise | eigene Werte (K.5b/K.5d, wie Front) | – |

### Graupunkte (belegt, nicht genähert)
- Der ISP-Spike hatte für die Rückkameras nur die `*_color_control`-Blöcke geschnitten (`carve.py` sucht nur diesen
  Namen). `libg3a.so` enthält aber auch `ghawb_tuning_{nagual,sandworm}_{snapshot,video,nightsight}_basic`.
- Neues Werkzeug `tools/lyric-tuning/k6_carve_basic.py` sucht den Namen im Feld 20 (`filename`) und davor den
  frühesten Start, ab dem sich die Felder in aufsteigender Reihenfolge bis zum Namen lesen lassen.
  **Gegenprobe:** Alle drei medusa-basic-Tabellen sind byte-gleich zu den Dateien aus dem ISP-Spike, und
  `libg3a.so` lokal = Baurechner (SHA-256 `0999c1b9…`).
- **Zweite, unabhängige Bestätigung:** `ghawb_para_lut_rear_wide.binarypb` (Schema `ghawb.tuning.CalibratedLutCctRadius`
  aus `ghawb_stat_lut.proto`) enthält die Graulinien. `points_golden_line1` deckt 7500/6500/5000/3800/2800/2300/1800 K
  ab, `points_golden_line2` 4100 K (Leuchtstoff-Linie). Alle Werte stimmen exakt mit der basic-Tabelle überein. Nur
  der 5500-K-Punkt steht allein in basic, genau wie bei der Front.
- Werte (R/G, B/G): 7500 0,3919/0,6669 · 6500 0,4186/0,6156 · 5500 0,4791/0,5532 · 5000 0,4755/0,5021 ·
  4100 0,4755/0,3591 · 3800 0,5602/0,4007 · 2800 0,7887/0,3169 · 2300 0,9875/0,2511 · 1800 1,3852/0,0972.
  Snapshot und Video haben dieselben Punkte.
- 1800 K liefert eine B-Verstärkung von 10,3 (Front 5,7). Bei `AwbAuto` 2000…7500 K wird dieser Punkt nur zum
  Interpolieren gebraucht.

### CCM
- sandworm „natural“: BV 840..960, 900..1150 und 1100..1216 sind **identisch**, nur BV 1200..1299 (sehr hell) weicht
  ab. Die Wahl der Stufe ist deshalb unkritisch. Die Sätze „artificial“ und „flash“ sind gleich wie „natural“.
- CCT-Bereiche 2300–2600 / 2500–3500 / 3400–4600 / 4400–5900 / 5800–7100 werden zu Plateaus mit den Stützstellen
  2500/2600/3400/3500/4400/4600/5800/5900, nach demselben Verfahren wie bei der Front.
- Die sandworm-Matrizen sind eigene Daten (Rot-Diagonale 1,58–1,84, Front 1,43–1,51). Die nagual-Datei
  (Hauptkamera) enthält andere Matrizen, sandworm ist also keine Kopie der Hauptkamera.

### LSC
- Obere Ebene BV: −10…−4,97 und −2,41…20 (Front −10…−5,45 und −3,05…20), untere Ebene wie bei der Front:
  CCT 1…2450 / 2550…3100 / 3500…4900 / 5400…9900. Gitter 33×25. Mitte 1,0, Ecken G ×4,2–4,7 (Front ×3,5–3,8),
  Ecke R/G 1,05–1,28, B/G 0,94–1,03.
- **Unterschied zur Front:** Die Dunkelstufe der Ultraweit ist nicht neutral. G bleibt 1,0, die Farbe wird aber
  weiter korrigiert (Ecke R/G bis 1,27). Unser Lsc blendet seit K.5d bei hoher Verstärkung nur die Helligkeit aus
  und lässt die Farbe stehen. Das ist dem Android-Verhalten ähnlich, aber kein exakter Nachbau. Übernommen wird wie
  bei der Front nur die helle Stufe.
- Wie bei der Front wird angenommen, dass die Tabelle das volle Pixelfeld (4032×3016) in Sensor-Ausleserichtung
  abdeckt. Android schreibt 0x0101 beim IMX386 nicht, und unsere Registertabellen stammen aus der HAL.
- ALSC/„dysco“ (adaptiv) wird nicht übernommen. Für die Ultraweit hat Android `enable_alsc` gar nicht gesetzt.

### Look
- Die Tonkurve (65 Punkte, r = g = b, ein Knoten Verstärkung 1–128) ist **identisch mit der Front**. Die statische
  CLUT-Einstellung (YUV→RGB, Eingangs-LUTs aus) ist ebenfalls gleich.
- CLUT: Die Dunkelstufe (BV ≤ −4,97) ist neutral (Abstand 0,0002). In der Normalstufe −2,41…0,81 sind beide
  CCT-Spalten gleich. Die helle Stufe ≥ 3,93 mit ≥ 5200 K weicht ab (stärker), das ist dasselbe Muster wie bei der
  Front. Gewählt wurde die Normalstufe. Sie ist eine eigene sandworm-Tabelle und weicht bis 0,024 von der Front ab.
  `gainFadeStart/End` 8/24 wie bei der Front.

## Näherungen und Annahmen
- AWB-`priors` sind flach (lux 0), `transversePos/Neg` 0,02, `AwbAuto` 2000…7500 K. Diese Werte stammen von der
  Front, nicht von Android. Androids `illuminant_weight_table` und Graupixel-Radien der Ultraweit liegen in der
  basic-Tabelle, sind aber ohne Lux-Schätzung nicht nutzbar.
- Die CCM ist nicht nach BV umgeschaltet, und LSC und CLUT kommen jeweils aus einer festen BV-Stufe (wie bei der
  Front).
- `Agc` statt Googles AE, weil `libgcam_ae`/`gcam-ae-dienst` auf die Front abgestimmt ist („OrioleFront“). Androids
  gABC-Abstimmung der Ultraweit (`gabc_rear_wide_*` in `libg3a.so`) wird nicht ausgewertet. Es gibt kein `Ltm`.
- Das Rauschmodell `Denoise` wurde an der Front gemessen. Für die IMX386 ist es ungeprüft.
- Die Einzelkalibrierung (`golden_module_table`, OTP) wird wie bei der Front nicht genutzt.

## Nachbau (Daten nur Baurechner `stock/kamera-tuning/`, alles mit `python3 -I`)
```
pbdec.py desc/clean.fds .ghawb.tuning.ColorControlTuningTable desc/g3a/ghawb_tuning_sandworm_snapshot_color_control.pb 100000 > sandworm_snapshot_cc.txt
k6_carve_basic.py apex-camhal/lib64/libg3a.so basic/
pbdec.py desc/clean.fds .ghawb.tuning.BasicTuningTable basic/ghawb_tuning_sandworm_snapshot_basic.pb 100000 > sandworm_snapshot_basic.txt
pbdec.py desc/clean.fds .apcamera.TuningUsecaseData apex-camhal/etc/lib64/camera/slider_rear_sandworm_wide.binarypb 100000 > sandworm_tuning_full.txt
k5a_lsc.py sandworm_tuning_full.txt lsc_sandworm.json
k5b_look.py sandworm_tuning_full.txt look_sandworm.json
k5a_yaml.py --sensor imx386 sandworm_snapshot_cc.txt sandworm_snapshot_basic.txt lsc_sandworm.json imx386.yaml look_sandworm.json
```
Optional zum Gegenlesen: `pbdec.py … .ghawb.tuning.CalibratedLutCctRadius apex-camhal/etc/camera/ghawb_para_lut_rear_wide.binarypb`.

## Offen (Gerätetest)
- Die Datei nach `temp/libcamera/imx386.yaml` übernehmen und das Paket bauen. Das ist ein eigener Schritt und
  braucht die Freigabe des Nutzers.
- LSC-Ausrichtung prüfen: Setzt libcamera wegen `rotation = <90>` HFLIP/VFLIP am Sensor? Abfrage mit
  `v4l2-ctl --get-ctrl horizontal_flip,vertical_flip` während Snapshot läuft. Die Tabellen sind fast symmetrisch,
  ein Fehler wäre also klein.
- Graufelder, Ecken und Kunst-/Tageslicht gegen die Front und gegen Android vergleichen. Nachts prüfen, ob das
  Farbrauschen in den Ecken durch die Ecken-Verstärkung ×4,2–4,7 sichtbar wird; falls ja, `gainFadeStart` anpassen.
