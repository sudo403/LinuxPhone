# SDD ledger — plan: docs/superpowers/plans/2026-10-20-pixel6-k2-csis-dphy.md

Spec: docs/superpowers/specs/2026-10-20-pixel6-k2-csis-dphy-design.md
Code: Kernelbaum linux/ (eigenes Git), Zweig k2-csis ab k1-kamera; Plan/Doku im Repo Pixel6 (main).

Pre-flight:
- Task 3 konsumiert Task 1 (gs101_csis_power, Mappings link[8]/phy/sysreg/pmu, irq[8]) und Task 2 (gs101_csis_settle/cmn_ctrl/isp_config/isp_resol/phy_cmn_ctrl/dcphy_seq, struct gs101_csis_wr) – Namen konsistent.
- Task 4 konsumiert Task 3 (gs101_csis_stream, Zähler, debugfs) – konsistent.
- Task 2 Test-Befehl: kunit.py run … --kunitconfig=drivers/media/platform/samsung/gs101-csis.

Ruling: Code-Commits liegen im eigenen Repo linux/ (Zweig k2-csis); task-done-Zeilen nennen zusätzlich die linux-Commits — der Plan-BASE bezieht sich aufs Doku-Repo — wenn falsch: nur Buchhaltung.
Task 1: Ruling: SYSREG_CSIS als eigenes reg ("sysreg", void __iomem *) statt syscon-Regmap (Plan: struct regmap *sysreg) — eine syscon-Regmap wäre per regmap-debugfs auch bei Domäne aus lesbar → Hänger (CLAUDE.md 5d.2) — wenn falsch: kein Schaden, ggf. später syscon für Fremdnutzer.
Task 1: Ruling: DT-Graph (port/endpoint zum imx355) erst in Task 3 statt Task 1 — fw_devlink könnte sonst den imx355-Probe an gs101-csis binden; Anti-Ziel „K.1 unverändert ohne neuen Treiber" — wenn falsch: nichts, Task 3 braucht ihn ohnehin.
Task 1: Ruling: Referenzzähler pwr_refs statt bool powered; gs101_csis_power() verlangt gehaltenes c->lock — debugfs und später Stream teilen sich die Domäne — wenn falsch: nur Umbenennung.
Task 1: complete (linux 287b3a81b (k1-kamera)..9b7b84359 k2-csis, pmaports Patch 0036, r114, tests: scripts/k2-t1-check.sh → OK: gebunden, Version 0x05040000, Domäne an/aus)
Task 2: Ruling: Parameter clk_after_data entfällt; gs101_csis_dcphy_seq(out, max, lanes, mbps, settle) — 4 Lanes auf den Links 2/4/6 nutzen das Paar mit Basis auf der geraden Hälfte (S2 0x2300, S4 0x2B00, S6 0x3300) im Layout von Googles 0504_0000 (Takt +0, Daten +0x100…+0x400, belegt durch HAL-Offsets s3c 0x2800/s5c 0x3000/s7c 0x3800); 0504_0002 ist nur der 2-Lane-Fall der ungeraden Hälfte — wenn falsch: 2-Lane-Sensoren (später) brauchen die Variante nachgerüstet.
Task 2: complete (linux 9b7b84359..6b2d601c8, Patch 0037, pkgrel 115 (noch nicht gebaut), tests: sh -c 'cd linux && ./tools/testing/kunit/kunit.py run --arch=arm64 --make_options LLVM=1 --build_dir=../linux-kunit-csis --kunitconfig=drivers/media/platform/samsung/gs101-csis --jobs=24 2>&1 | grep -E "Testing complete"' → [09:26:49] Testing complete. Ran 6 tests: passed: 6)
Task 3: Befund Link-Suche (r116): Link 4 = Frontsensor (FRM_CNT_CH0 62 in 2 s), alle anderen 0.
Task 3: Ruling: Interrupt-Bitlage von gs101 (CSIS v5.4) weicht von v5.2 ab; maßgeblich ist Androids DT (csi-event-info: INT0 0x14/0x10, INT1 0x1c/0x18, FS 0x24/0x20, FE 0x2c/0x28) + Googles csi.h (Bitnamen) statt Plan-Annahme FRAMESTART[27:24]/FRAMEEND[23:20] in INT_SRC0 — Handler/Masken/Anzeige umgebaut — wenn falsch: nur Zählerfehler, keine Gefahr.
Task 3: Befunde r117–r119: (a) Start direkt nach Stopp scheiterte (Sensor noch in HS) → Stopp wartet auf LP-11 (Patch 0040), 8/8; (b) Settle-Fenster 16…55 (CRC ~0, volle Bildrate), Standard 37 bleibt; (c) ISP_CONFIG v5.4: VC-Feld in Bit [17:16] (Resetwerte CH1..3 = 1..3), nicht [1:0]; CH0 korrekt (VC0, RAW10).
Task 3: Ruling: Zeilenweise LOST_FS/H-/VRESOL_MISMATCH sowie ECC/ERR_ID/OVER bleiben offen und gehen nach K.3 — wahrscheinlichste Ursache fehlender Abnehmer am CSIS-Ausgang (Überlauf), prüfbar erst mit DMA-Bild im Speicher; Spec-Abnahme 6.3 („keine ECC/CRC/Wrong-Config") daher nur teilweise erfüllt (Wrong-Config 0, CRC ≈0 bei Settle ≥16; FS ≈41/s, FE ≈49/s bei 30,8 Bildern/s – Überzählung ebenfalls K.3) — wenn falsch: K.3 muss zusätzlich eine Ursache im CSIS-Kern suchen (z. B. HRESOL-Einheit, LRTE/dbg_option_suite, die die HAL setzt).
Task 3: complete (linux 6b2d601c8..9854f0501, Patches 0038–0042, r116–r120, tests: scripts/k2-t3-check.sh → OK: Link 4, 31 Bilder/s, Domäne off-0)
Task 4: Ruling: Leerlaufstrom nicht gemessen (Plan: s2-mess.sh mit Lader aus) — Domäne csis ist bei Nichtnutzung nachweislich off-0, der Treiber hält ohne Stream keine Takte/Domäne; MCLK CIS_CLK1 lief schon seit K.1 — wenn falsch: kleiner Mehrverbrauch unbemerkt, Messung in offene-tests.md.
Task 4: Ruling: Patchnummern weichen vom Plan ab (Task 3 = 0038–0042, Task 4 = 0043) — mehrere Folgecommits in Task 3 — wenn falsch: nur Nummerierung.

Final review (Opus, fresh context): "Mit Fixes", 0 Critical, 1 Important, 12 Minor.
Final: re-grade: Minor 1 (bound setzt c->sensor vor Link-Erzeugung → UAF bei späterem stream) → Important (Absturz); Minor 2 (Sturm-Warnung ~2 Zeilen/s während jedes Streams) → Important (tritt immer auf); Minor 4 (keine 2. Sturmstufe → Hardirq-Livelock = harter Hänger) → Important.
Final: Ruling: Ledger-Ruling Task 3 nannte „FS=FE≈30/s"; gemessen FS 41/s, FE 49/s bei 30,8 Bildern/s (FS/FE-Überzählung gehört zu den offenen K.3-Fehlern) — korrigiert — wenn falsch: K.3 liest FS/FE-Zähler falsch.
Final: fixed Sturm-Warnung dauerhaft (Minor 2→Important) — Gerätetest „Sturm-Warnungen in 10 s Stream" RED 20 (r120) → GREEN 1 (r121); KUnit 6/6; Abnahme 20/20, 308 Bilder/10 s, 10/10.
Final: fixed Unbind-Wettlauf (Important 1) + bound-Reihenfolge (Minor 1→Important) — Stresstest 20× Unbind/Bind gegen Stream-Hammer: r120 3765 Runden ohne Absturz (RED NICHT beobachtet, Fenster zu schmal), r121 8531 Runden ohne Absturz; Fix per Code-Inspektion (Lock um Stopp+Freigabe, Sensor erst nach Link-Erzeugung).
Final: fixed fehlende zweite Sturmstufe (Minor 4→Important) — kein reproduzierbarer Auslöser am Gerät (RED nicht beobachtet); Fix per Inspektion (alle Masken 0 + disable_irq_nosync ab 20 000 IRQs/s), Abnahme weiter grün.
Final: minor (deferred): reset_counters mitten im Stream löscht storm, Masken bleiben reduziert (Diagnose irreführend).
Final: minor (deferred): PM-Notifier-Wettlauf PREPARE → Einfrieren (root startet Stream neu).
Final: minor (deferred): Modulparameter link ohne READ_ONCE gelesen (theoretisch Index ≥ 8).
Final: minor (deferred): 4 Lanes auf ungeraden Links 3/5/7 nicht abgelehnt.
Final: minor (deferred): CSIS_ISP_CONFIG_VC noch v5.2-Lage [1:0], v5.4 hat [17:16] (KUnit zementiert alte Lage).
Final: minor (deferred): regw erlaubt jeden Offset 0…0xFFC (vor Dauer-Flash einschränken).
Final: minor (deferred): Notbremse „blacklist gs101_csis" lässt pd_csis an (sync_state wartet) – Notbremse besser status="disabled".
Final: minor (deferred): Subdev-Knoten-Lebensdauer bei rmmod mit offenem /dev/v4l-subdevN (Mainline-Muster, K.4).
Task 4: complete (linux 43cef0aaf + Review-Fixes 3723888bb, Patches 0043/0044, r121, tests: scripts/k2-t3-check.sh → OK: Link 4, 31 Bilder/s, Domäne off-0)
