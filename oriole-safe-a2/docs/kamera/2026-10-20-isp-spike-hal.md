# ISP-Spike, Teil 2: Kamera-Software der Stock-vendor-Partition (2026-10-20)

Agentenbericht (Android 17, CP3A.261005.002.A1), nur als Daten gelesen, nichts ausgeführt. Rohdaten und dekodierte
Abstimmung (Google-proprietär, **nicht im Repo**): `stock/kamera-tuning/` auf dem Baurechner
(`desc/` = Schemas + dekodierte Dateien, `apex-camhal/` = entpackte Kamera-APEX, `lyric_hwl.strings`, `props.txt`).
Decoder (eigener Code): `tools/lyric-tuning/` (siehe README dort).

**Wichtigster Befund:** Die HAL-Bibliotheken enthalten die vollständigen protobuf-Schemas (200 .proto als
FileDescriptorProto). Damit sind alle Abstimmungsdateien mit Feldnamen dekodierbar – Schwarzwert, Farbmatrizen,
Weißabgleich-Graupunkte und Linsenschattierung der Frontkamera liegen lesbar vor.

## 1. HAL, Dienst, Gerätedateien
- Die ganze HAL steckt in der APEX `/vendor/apex/com.google.pixel.camera.hal.apex` (164 MB, Version 1915780552,
  per GoogleCamera-App aktualisierbar). „Lyric“-HAL; gs101 heißt darin „whi“/„whitechapel“, die Plattform „slider“.
  Kein `camera.gs101*.so`, keine eigene libgcam-HAL.
- Wichtige Dateien: `bin/hw/android.hardware.camera.provider@2.7-service-google` (AIDL ICameraProvider v4),
  `lib64/libgooglecamerahal.so` (AOSP-Rahmen), **`liblyric_hwl.so` (21,4 MB, Hardware-Schicht)**, `liblyric_base.so`,
  `libg3a.so` (10,7 MB: gABC Belichtung, gAF Fokus, gHAWB Weißabgleich), `libgcam_ae.so`, `libgoog_catpipe.so` (37 MB,
  Nachverarbeitung GPU/TPU), `libgcam_frsdk.so` (Gesichter), `libgoog_pdaf2_core.so`, `libtflite.so`, protobuf 6.33.5.
- 98 Bibliotheken in der APEX; von außen nur LLNDK/System (libEGL, GLES, binder, liblog, nativewindow, sync …). Per
  dlopen aus vendor: `lib_aion_buffer.so`, `libedgetpu_client.google.so`, `libedgetpu_util.so`; catpipe lädt OpenCL.
- Dienst `vendor.camera-provider-2-7-google` (user/group system, `namespace mnt`, SYS_NICE, rtprio 10, memlock 256 MiB).
  ueventd `/dev/lwis* 0660 system`. Gerätedateien der HAL: `/dev/lwis-{top,csi,pdp,ipp,g3aa,itp,mcsc,scsc,gdc0,gdc1,
  gtnr-align,gtnr-merge,votf,dpm,slc,test}`, Sensoren `lwis-sensor-{gn1,imx386,imx355}`, `lwis-act-ak7377`,
  `lwis-ois-lc898128`, EEPROMs, `lwis-flash-lm3644`, außerdem `/dev/mali0`, `/dev/trusty-ipc-dev0`.
- Kernelmodul `vendor_dlkm/lib/modules/lwis.ko` (6.1-android14), Quelle google-modules/lwis.

## 2. Abstimmung der Frontkamera
- `slider_*.binarypb` (APEX `etc/lib64/camera/`, 28 Dateien) = `apcamera.TuningUsecaseData`. Sensor-IDs: 5 = Front
  „medusa“, 7 = Haupt „nagual“ (GN1), 8 = Weitwinkel „sandworm“ (IMX386). **medusa = IMX355** nur indirekt belegt
  (einziger Front-Sensor `/dev/lwis-sensor-imx355`; `front_medusa_normal`/„OrioleFront“ in libgcam_ae).
- Dateien: `slider_front_medusa_normal.binarypb` (450 KB, Basis), `…_1080p_30fps_video_recording` (nur gtnr/sharpener),
  `…_golden_sensor_factory_calibration_data` (Golden-LSC 33×25 je R/Gr/Gb/B, Flat-Field Mitte R 493 / G 804 / B 430),
  `etc/camera/ghawb_para_lut_front_normal.binarypb` (AWB-Tabelle), in `libg3a.so` 13 Blobs
  `ghawb_tuning_medusa_{snapshot,video,nightsight}_{basic,color_control}`, in `libgcam_ae.so`
  `google_oriole_front.binarypb`.
- **Dekodierte Werte:**
  - **Schwarzwert** (BlcDynamicParam): 64,02 bei 1×, 64,1 bei 16× – passt zu K.3 (64).
  - **Farbmatrix:** im ISP-Tuning leer, gHAWB setzt sie zur Laufzeit; `ghawb_tuning_medusa_snapshot_color_control`
    (sRGB) nach Helligkeit (BV) und Farbtemperatur (CCT), z. B. BV 1200–1299:
    - CCT 5100–7100: [1.7499 −0.7304 −0.0195; −0.0708 1.0738 −0.0029; 0.0369 −0.7098 1.6729]
    - CCT 2500–3400: [1.4331 −0.5693 0.1362; −0.2866 1.2941 −0.0075; −0.0775 −0.6383 1.7158]
  - **Weißabgleich-Graupunkte** (`…_snapshot_basic`, R/G und B/G):

    | CCT | R/G | B/G |
    |---|---|---|
    | 7500 | 0,417 | 0,758 |
    | 6500 | 0,442 | 0,698 |
    | 5500 | 0,485 | 0,620 |
    | 5000 | 0,490 | 0,574 |
    | 4100 | 0,513 | 0,440 |
    | 3800 | 0,589 | 0,458 |
    | 2800 | 0,777 | 0,384 |
    | 2300 | 0,956 | 0,321 |

    Startwerte R 1,979 / B 2,228 bei 4100 K.
  - **Linsenschattierung:** 8 Gain-Tabellen 33×25 nach BV/CCT (Ecke ≈ 4,3, Mitte 1,0), dazu Farbprofile 17×13.
  - Rauschen: gtnr `noise_factors`/`noise_scale_gains`, gtnr_sharpener `noise_model_lut_level_1..3`; RGB→YUV BT.601
    Vollbereich.
- Gerätespezifische Kalibrierung liegt auf dem Handy unter `/mnt/vendor/persist/camera` (nicht im Factory-Image; unter
  pmOS nicht eingehängt – Partition `persist` prüfen, bevor sie angefasst wird).

## 3. Verarbeitungsweg
- Keine Konfigurationsdatei: der Graph ist C++ (`socs/whi/subgraphs/whi_isp_front_end_subgraph.cc`,
  `whi_like_isp_backend_core_subgraph.cc`, `…_post_proc_subgraph.cc`). Logformate: `Active path : CSIS LINK(…) -> CSIS
  WDMA(…) -> PDP CH(…) -> IPP CH(…)`, `Camera ID:{}, CSIS LINK:{}, CSIS EBUF:{}, …`; Property
  `csi_fcam_ebuf_force_disable` → die Front nutzt CSIS-EBUF.
- Blöcke laut Treiberpfaden: IPP (blc, bpc, cgras, gp, reconst, sensor_gamma, wbg), G3AA (Statistik, blc, ccm, csc, dg,
  dpc, gamma, gtm, lsc, Skalierer), ITP (clut, dmsc, dns_rdma, edgedet, gamma_rgb, hqdns, ltm, nfltr, sharpen, stk),
  GTNR align/merge, MCSC, GDC. Tuning-Bäume der Front: blc, ccm, clut, disparity, dmsc, dpc, edgedet, gamma, gtnr,
  hqdns, lsc, ltm, nfltr, nsmix, prc, rgb_yuv, sensor_gamma, snadd, sharp, skind, stk, wb → Front nutzt ITP und TNR.
- Welche Blöcke Vorschau und Foto genau nutzen, ist statisch nicht belegbar (REA oder Logzeile unter Stock-Android).

## 4. Abhängigkeiten, Debug
- Grafik: Allocator-Dienst + `mapper.pixel.so`, **Mali-Blob** EGL/GLES/OpenCL (verträgt sich nicht mit panfrost).
  dma-heap nur `system`/`system-uncached`. **EdgeTPU** (`/dev/abrolhos`, `edgetpu_*`-Dienste, `abrolhos.ko`,
  `edgetpu-abrolhos.fw`). AoC über `usf_spectral_api` (`/dev/acd-com.google.usf`); Gyro/OIS über SensorService
  (system_server). Trusty nur für Secure-/FaceAuth. Dazu thermal, power, pixel-power-ext, suspend, statsd, media ECO,
  image_processing-HAL, Pixel Camera Services (system_ext), perfetto.
- **Debug:** 805 Properties (`vendor.camera.*`/`persist.vendor.camera.*`), u. a. `lwis_io_entry_debug_mode_enable`,
  `lwis_debug_io_history_target`, `enable_gtnr_merge_register_dump`, `cam_data_dump*` (`isp_register_dump.binarypb`,
  Proto `IspRegisterDump{block,offset,data[]}`), `force.sensor.test_pattern_mode`, `sensorless_mode`,
  **`csi_rdma_bayer_raw_injection_image_path`** (RAW-Datei per CSIS-RDMA in den ISP einspeisen), `redirect_tuning_binary`.
  lwis.ko: debugfs `io_history` u. a. → **unter Stock-Android wäre ein Registermitschnitt je LWIS-Gerät möglich.**

## Einschätzung bionic-Chroot
Bräuchte zusätzlich: Downstream-LWIS mit Androids DT-Knoten, gralloc-Allocator/-Mapper mit Mali-Blob, service-,
vndservice- und hwservicemanager, SensorService aus system_server, Thermal-/Power-HALs, EdgeTPU-Dienste, eingehängte
APEX. **Deutlich mehr als bei GPS** (und Mali-Blob gegen panfrost). Sofort verwertbar: die Werte aus Abschnitt 2.
