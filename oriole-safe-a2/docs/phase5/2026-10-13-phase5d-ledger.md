# Ledger — Phase 5d (Energiedomänen)
Spec: docs/superpowers/specs/2026-10-13-pixel6-phase5d-energiedomaenen-design.md
Plan 5d.1: docs/superpowers/plans/2026-10-13-pixel6-phase5d1-ungenutzte-domaenen.md
Setup: Ruling: Nutzer 2026-10-13 „zweistufig“ – 5d.1 ungenutzte Domänen (Linaro v8), 5d.2 DPU/DISP bei Display aus — Kosten falls falsch: keine, 5d.1 ist Grundlage für 5d.2
Setup: Ruling: Koordinator führt 5d.1 selbst aus (fremder, geprüfter Code + DT), Abschluss-Review durch frischen Subagenten — Kosten falls falsch: weniger Zwischenreviews
Task 0: complete (Bäume gleich, GL c2165da2…; pmaports local/x1-akku pkgrel 25; Ausgangsmessung r25 Display aus 235 mA Mittel/Median, 40 Werte)
Task 0: Ruling: Messung mit neuem Logger `~/stromlog5d.sh` (10 min, mit `dpms`) statt `stromkurz.sh` – Phosh schaltet beim Kabelziehen das Display ein, nur Werte mit Kabel 0 und `Off` zählen — Kosten falls falsch: keine
Task 1: complete (Linaro v8 Patches 5–10 per git am auf beiden Bäumen, W=1 sauber)
Task 2: complete (DT 13 Domänen + 13 DTZPC, dtb W=1 0 Warnungen, 13 gs101-pd-Knoten; Kernel 88ba54b28 / 3c9e7d454, GL 903e809f…)
Task 3: complete (r26: 13 Domänen off laut genpd und PMU, kein -ENOENT, keine neuen Fehler, 5× Aus/An ok, glmark2 1163, Display aus 201 mA statt 235 mA)
Task 4: Neustart/Ausschalten (a) reboot bootloader, (b) poweroff + Power/Leiser, (c) reboot → r25 – alle ok; Bootloader schaltet die Domänen beim Warmstart wieder an
Task 4: Ruling: Nutzung verkürzt akzeptiert (Nutzer 2026-10-13: […]; laut Uhren ~2,5 min statt 30 min, Journal sauber, 13 Domänen weiter aus, CMA frei 98 MB) — Kosten falls falsch: seltene Spätfehler erst im Alltag sichtbar
Task 4: Abschluss-Review (frischer Subagent): „With fixes“, nur Doku. Linaro-Commits = p5–p10, 0009 = Baum-Diff, DT (13 Domänen, DTZPC, Eltern) = Android/Mainline, sha512 ok, Messung nachgerechnet. I1 (`pd_ignore_unused` wirkt nicht, `of_genpd_sync_state` schaltet direkt ab) – nachgeprüft in core.c, Spec/Plan korrigiert. M1/M4/M5 Spec korrigiert, M3 CLAUDE.md beim Abschluss. M2 (Autor im Export-Kopf) bewusst so gelassen, Herkunft steht im Betreff. M6 Touch/Akkuanzeige beim Kurz-Check nach dem Flashen. M7 Probe-SMC setzt „Domäne an“ voraus – für 5d.2 merken. M8 glmark2 nach dem Flashen wiederholen.
Task 4: complete (Freigabe „ja, flash r26“; geflasht boot_a fa2337e1… / vendor_boot_a 51a53acd…; #27, 13 Domänen off, 0 Fehler; Touch, Laden ok; glmark2 858 – 1163 war Ausreißer, M8 erledigt)
5d.1: abgeschlossen 2026-10-13. Weiter mit 5d.2 (Spec 5d Abschnitt 6, zuerst Vorab-Messungen 6.2).

## 5d.2 (Spec docs/superpowers/specs/2026-10-13-pixel6-phase5d2-anzeige-stromlos-design.md)
Setup: Ruling: kein eigener Plan für 5d.2 – Vorab-Tests (Spec 5d 6.2) haben das Design bestimmt, Umsetzung direkt nach Spec 5d.2, Koordinator setzt selbst um, Abschluss-Review durch frischen Subagenten — Kosten falls falsch: weniger Zwischenprüfungen
Vorab 1/2: CMU_DISP lesbar (nur vorhandene Register), S2MPU DPU0–2 v1.1 CTRL0 0; Hänger beim Lesen von S2MPU 0x100 (nur v2) → Hard-Reset
Vorab 3: Messhilfe pd-test (r27): DPU/DISP aus/an per TZPC-SMC + PMU ohne Hänger; verloren nur CMU_DPU/CMU_DISP (DIV/MUX/OPTION) + SYSREG_DPU DRCG; S2MPU bleibt aus; Bild nach Rückschreiben + Init 5b/5c normal
Ruling: Variante A (genpd + Runtime-PM, CMU_DPU über Mainline-Takttreiber mit Runtime-PM, sysreg_dpu ohne clocks) statt B (alles selbst zurückschreiben) – A macht clk_summary bei Display aus sicher — Kosten falls falsch: Start-Risiko im Takttreiber (RAM-Boot zeigte keins)
r28: complete (Kernel 75c813ae6/74a67f9a3, KUnit 39/39 mit Gegenprobe, W=1 sauber; Gerät: Domänen off bei Display aus, ~20 Zyklen unter Last 0 Fehler, clk_summary sicher, pd_keep ok, glmark2 1088 + 3× recover ok, reboot/bootloader/poweroff/Phosh-Leerlauf ok; Strom im Rauschen)
Ruling: Abnahme 8 – Schwelle „≤ 201 mA“ formal erfüllt (194,4), im gleichen Zeitfenster wie r26 aber 200,9 = r26 → Gewinn nicht nachgewiesen, ehrlich dokumentiert — Kosten falls falsch: keine
Lehre: Nach einer KUnit-Gegenprobe auf dem Baurechner die Quellen anfassen (`touch`) – rsync -a übernimmt die ältere Laptop-mtime, make hielt das Gegenprobe-Objekt für aktuell (KUnit zeigte scheinbar rot)
Review: „With fixes“ – I1 (Registerzugriff nach gescheitertem Domänen-An beim nächsten Aus) behoben in r29; M1 (devm-Aufräumen) behoben; M2–M7 in Spec 5d.2 Abschnitt 6 und CLAUDE.md dokumentiert (M3 System-Sleep-Ops → Suspend-Phase)
r29: gebaut (Kernel 2719d9f59/863bdadd3, GL 9fbaf3d2…, KUnit 39/39, W=1 sauber; pmaports d4a3d53ef1 / 483838a6ae, pkgrel 29)
Ruling: Nutzung – r28 lief 8½ h über Nacht ohne Fehler (Display meist aus), aktive Nutzung kurz; Nutzer […] — Kosten falls falsch: Fehler bei aktiver Nutzung erst im Alltag
r29: complete (RAM-Test 3 Zyklen ok; Freigabe „ja, flash r29“, geflasht boot_a 8a5ccd7a… / vendor_boot_a 000b357d…, #30 ok). 5d abgeschlossen 2026-10-14.
