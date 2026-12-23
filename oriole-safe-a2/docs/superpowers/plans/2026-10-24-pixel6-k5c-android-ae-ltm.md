# Kamera K.5c – Androids Belichtung und LTM exakt nachbauen (Plan)

Stand 2026-10-24. Nutzer: […]. Grundlage: Analysen in `docs/kamera/k5c/` (gcam-AE-ABI, AE-Aufruf in libg3a, LTM-Hardware, catpipe/HDRnet),
Ledger `docs/kamera/2026-10-24-k5a-ledger.md`.

## Was Android in der Front-Vorschau tut (belegt)
1. ISP-AE-Statistik (64×48 je Bayer-Kanal: Summe/Anzahl nicht gesättigt und gesättigt, nach LSC, ohne WB, ohne
   Schwarzwert) → `gcam::ae::driver::ProcessAeStats` (libgcam_ae.so, ux_mode 5 = Dritt-App) → kurze/lange TET.
2. gABC (libg3a): Sensor bekommt low ≈ kurze TET (zeitlich geglättet), Zerlegung über Zeit/Gain-Tabelle +
   `RunFactorizeTet`, Vorschau bis 66,7 ms (15 fps); `drc_gain` = mid/low (Front ≤ 4), `dark_boost` = high/mid.
3. LTM: HDRnet (catpipe, Modell 0, 411 k Parameter) auf dem 256×192-Tapout (lineares RGB) + Y·hdr_ratio
   (hdr_ratio = lange/kurze TET) → Gitter 16×12×8 × (s, b) → A = s·(hdr_ratio−1)+1, B = b → 3×3-Gauß σ1 → zeitlich
   mix(neu, alt′, 0,75) mit A_alt′ = (A_alt−1)·hdr_neu/hdr_alt+1 → Delta-Y-LUT (17³) auf B → A ·= additional_gain →
   Hardware: Y = BT.601-Luma (0,298828/0,586914/0,114258), g = Führung(Y) mit g(x) = ln(1+64x)/ln 65 (128 Werte,
   Gain-Skalierung), (A,B) trilinear, Y′ = A·Y + B, RGB′ = RGB·Y′/(Y+1e-6); im linearen RGB nach CCM, vor RGB-Gamma.
4. Danach RGB-Gamma (65 Punkte) und CLUT (17³) – schon in libcamera r9 (Patch 0013 `Look`).

## Bauweise bei uns
- **gcam-AE-Dienst** (Bionic, NDK): `libgcam_ae.so` über den Bionic-Linker der GNSS-Chroot (später eigenes Paket),
  Unix-Socket, Anfrage = Belichtung/Gain/WB/CCM/Statistik, Antwort = ProcessAeStats-Ausgabe + RunFactorizeTet.
  Systemd-Benutzer-Socket-Aktivierung (Kamera läuft in WirePlumber der Benutzersitzung).
- **Statistik** (SwStatsCpu): zusätzlich AE-Raster 64×48 je Bayer-Kanal (A/B) und 256×192-RGB-Vorschau (Mittel der
  abgetasteten 2×2-Blöcke) im gemeinsamen Speicher; IPA zieht Schwarzwert ab, wendet LSC je Zone an.
- **IPA-Algorithmus `GcamAe`** (ersetzt `Agc`, wenn im Tuning): Dienst fragen, kurze TET glätten (gABC-Filter),
  Sensor = kurze TET über RunFactorizeTet (max. 66,7 ms) → Belichtung/Gain/VBLANK; hdr_ratio = lang/kurz (≤ 4).
- **IPA-Algorithmus `Ltm`**: HDRnet-Vorwärtsrechnung in C++ (feste Architektur, Gewichte aus Datei, aus dem
  entschleierten frozen_graph.pb konvertiert – proprietär, nur im privaten Paket), Nachbearbeitung wie Android,
  Gitter + Führungskurve in `DebayerParams`.
- **Shader**: LTM-Stufe nach CCM (lineares RGB), vor Tonkurve/CLUT; Gitter als Textur (16-Bit-Genauigkeit über
  zwei 8-Bit-Kanäle, Trilinear von Hand).

## Aufgaben (Reihenfolge)
1. Dienst + Protokoll + Test gegen das Testprogramm (`tools/gcam-ae/`), Laufzeit < 5 ms.
2. Statistik-Erweiterung (Raster + Vorschau), KUnit-artiger Offline-Test mit einem RAW-Bild.
3. `GcamAe` in der IPA, am Gerät: TET-Verlauf plausibel, Bildrate 15–30 fps, keine Pendelei.
4. Gewichte-Konverter (Python, `python3 -I`) + C++-HDRnet, Abgleich mit `hdrnet_np.py` (gleiche Eingabe → gleiches
   Gitter bis auf float-Rundung).
5. LTM-Shader-Stufe, Identitätstest (A = 1, B = 0 → Bild unverändert), dann echtes Gitter.
6. Delta-Y-LUT, zeitliche Filter, additional_gain/dark_boost; Vergleich am Gerät (Nutzer, Pixel 10 als Referenz).

## Offene Punkte aus den Analysen
- sensor_id der Front (vermutlich 1), min_iso, f_number; Bitausrichtung/Farbraum des 256×192-Tapouts; bool-Eingang
  der Modellwahl (Vermutung Video → Front-Vorschau Modell 0); Rolle von dark_boost/additional_gain; gcam aktiv in
  Dritt-App-Vorschau (nur per logcat unter Stock belegbar).
