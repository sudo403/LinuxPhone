# Kamera-Reset bei Display aus: Ursache CAM-DVFS (Spannung) – 2026-11-12

Vorgeschichte: `docs/mif/2026-11-12-mif-kamera-reset.md`. Belege: `2026-11-12-kamera-reset-cam-dvfs.log`, `2026-11-12-oops-csis-minimalfall.log`, `2026-11-12-oops-csis-wait-lp11.log` (alle in `docs/kamera/`).

## Ergebnis
- **Ursache:** Der CSIS-Treiber stellt den CSIS-Bustakt je Sensor direkt in CMU_TOP um (`gs101_csis_set_bus`: `mout_cmu_csis_bus`/`dout_cmu_csis_bus`), **ohne die DVFS-Domäne CAM der ACPM-Firmware anzuheben**. Die steht seit dem Booten auf 67 MHz, also auf der niedrigsten Spannungsstufe. Solange das Display an ist, hält die Domäne DISP (400 MHz) die gemeinsame Versorgung hoch genug. Sind DPU/DISP stromlos, fällt sie auf die 67-MHz-Stufe, und der CSIS-Block läuft mit 465 MHz unterversorgt → `synchronous external abort` beim Registerzugriff → je nach Kontext Oops oder Neustart.
- **Beleg (A/B im selben Boot, Display aus, `pd_keep` aus):**
  | CAM-Stufe (ACPM) | CSIS-Bustakt | Ergebnis |
  |---|---|---|
  | 664 MHz | 465 MHz (GN1), 134 (IMX355), 233 (IMX386) | 8 von 8 Starts gut, davon 5× GN1 |
  | 67 MHz | 134 MHz (IMX355) | gut |
  | 67 MHz | 465 MHz (GN1) | Reset |
- **„Kamerawechsel“ war ein Scheinmerkmal:** Entscheidend ist der Sensor. GN1 (465 MHz) fällt bei Display aus immer aus (4 von 4, auch als erste Kamera nach dem Booten und zweimal hintereinander), IMX386 (233 MHz) nie (6 von 6). In den früheren Läufen war „Kamera 1“ zufällig die IMX386; die libcamera-Nummern wechseln von Boot zu Boot.
- **Ausgeschlossen:** GPU-Domäne (mit `power/control=on` weiter Reset), Regler (keine Regler-Ereignisse vor dem Absturz), Zustand der Taktquellen (CMU_TOP-Register bei Display an und aus gleich), PHY-Isolation (Android: DSIM 0x3eb8 und CSIS 0x3ebc getrennt), Speichertakt-Regler.

## Wie Android es macht
- DVFS-Domänen CAM, INTCAM, TNR als devfreq-Geräte (`gs101.dtsi`, `devfreq_domain_name = "CAM"`, `dfs_id = ACPM_DVFS_CAM`), gesteuert über PM-QoS `PM_QOS_CAM_THROUGHPUT`; `freq_info` Start/Leerlauf/Minimum 67000, Maximum 664000 kHz. DISP: 134000 … 664000.
- Die Firmware stellt beim Stufenwechsel **Spannung und Takt gemeinsam**: `clk_set_rate` auf den ACPM-Takt `cam` schreibt selbst Mux und Teiler von `CLKCMU_CSIS_BUS` (gemessen: 664 MHz → MUX 1/DIV 0, 67 MHz → MUX 5/DIV 5).

## Korrektur (Kernel r191, 2026-11-12 im RAM getestet: 92 von 92 Starts bei Display aus ohne `pd_keep`)
Kernel-Commit `2c4660cff` (`mif-last`), pmaports `local/mif` Patch `0096-media-gs101-csis-cam-dvfs.patch`. Noch nicht auf `local/e2-aoc` (r188).

`gs101_csis_set_bus` setzt die Stufe über den ACPM-Takt `cam` (`GS101_CLK_ACPM_DVFS_CAM`) statt über Mux und Teiler; beim Stream-Stopp zurück auf 67000 kHz. Achtung: Schreibt die Firmware Mux/Teiler, stimmt der Linux-Taktbaum für `mout_cmu_csis_bus`/`dout_cmu_csis_bus` nicht mehr (gesehen: Treiber schrieb nach einem ACPM-Wechsel nicht neu, Stream lief mit 67 MHz leer) – beide Wege nicht mischen.

## Nebenbefunde
- `dout_cmu_shared1_div4` hängt im Mainline-Takttreiber an `mout_pll_shared1` statt an `dout_cmu_shared1_div2`; `clk_summary` zeigt deshalb 930 statt 465 MHz. Die Hardware läuft richtig, nur die Anzeige ist doppelt.
- `gout_cmu_cis_clk1` (IMX355-MCLK) stand nach Stunden im Leerlauf noch auf enable 1 – ungeprüft.
- CMU_TOP läuft mit automatischer Taktabschaltung (`CONTROLLER_OPTION` 0xf1000000, Gates 0x00200000 = automatisch).
- Der Reset ist ein Kernel-Absturz (externer Abbruch), kein Hardware-Reset: mit laufender Ereignis-Spur blieb es beim Oops.

## Nachstellen ohne Reset-Risiko für den Alltag
Notbehelf bis zur Korrektur: `gs101_drm.pd_keep=1` oder CAM-Stufe von Hand anheben (`insmod dvfsrate.ko id=10 khz=664000`).

## Werkzeuge
- `tools/dvfsrate` – ACPM-DVFS-Takt lesen/setzen (`insmod dvfsrate.ko [id=<n> khz=<kHz>]`, Index 10 = cam). Bau: `make ARCH=arm64 LLVM=1 LOCALVERSION= KBUILD_MODPOST_WARN=1 O=../linux-out-r188 M=$PWD/../tools/dvfsrate modules` in `linux-k4`.
- `scripts/cmutop.py` – CMU_TOP-Register (PLL, CSIS/DISP/DPU-Bus) lesen.
- `scripts/kamera-dvfs-test.sh <kHz> <Sensor…>` – Display aus, CAM-Stufe setzen, Sensoren streamen (Sensor = Teil des I²C-Pfads: `109000c0` GN1, `109200c0` IMX386, `109100c0` IMX355).
- `scripts/kamera-sensor.sh`, `scripts/csis-minimal.sh`, `scripts/csis-dvfs-minimal.sh` – Sensorprobe und Minimalfall über debugfs `gs101-csis/power`.
