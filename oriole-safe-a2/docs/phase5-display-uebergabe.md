# Übergabe: Phase 5 – echter Display-Treiber (gs101 / Pixel 6)

Stand 2026-10-13. Für eine eigene Sitzung mit hohem Aufwand („max effort“). Vorher `superpowers:brainstorming` → Spec → Plan.

## Ziel
simpledrm durch einen echten Display-Pfad ersetzen, damit „Display aus“ wirklich abschaltet (Panel + Display-Controller) – Hebel für den Akku. Nebeneffekte: Helligkeitsregelung, keine CPU-Kopie in den Framebuffer (GPU-Puffer direkt scannen).

## Ausgangslage (gemessen)
- Kernel r12 geflasht (Gerätepaket r6). Anzeige: simple-framebuffer (`chosen:framebuffer-0`, `cont_splash_mem` 0xfac00000, 1080×2400 a8r8g8b8), Panel-Versorgungen `vci_disp` (ldo22m) und `vddi` (bucka) hält simple-framebuffer an.
- Strom im Akkubetrieb, Display „aus“ (schwarz): **313 mA**; mit abgeschalteter Panel-Versorgung (`simple-framebuffer` unbind → `vci_disp` aus): **237 mA** → Panel ≈ 76 mA. Rest: Display-Controller liest weiter 60 Hz aus dem RAM + SoC-Blöcke ohne Suspend.
- Messwerkzeug: `~/paneltest.sh`, `~/stromkurz.sh` auf dem Handy (per `systemd-run`, überleben das Abziehen), Auswertung siehe Logbuch 2026-10-13.
- Bootloader-Kommandozeile enthält `exynos_drm.panel_name=samsung-s6e3fc3` → Panel: Samsung **S6E3FC3** (AMOLED, DSI).

## Bekannte Quellen (nur lesen, Lizenz GPL-2.0)
- Android-Display-Treiber (Samsung/Google, downstream): https://android.googlesource.com/kernel/google-modules/display – DECON, DSIM, DPP inkl. gs101-CAL, Panel `panel-samsung-s6e3fc3`.
- Android-Gerätebaum gs101: https://android.googlesource.com/kernel/devices/google/gs101 (Zweig `android-gs-raviole-6.1-android16`, `dts/`).
- Mainline-Vorarbeiten (2026): gs101-Energiedomänen (`pmdomain: samsung`, linux-devicetree März 2026), S2MPG1x-Regler für gs101-Pixel (Feb. 2026) → auf lore.kernel.org nach „gs101“, „decon“, „s6e3fc3“ suchen.
- Mainline-Exynos-DRM (`drivers/gpu/drm/exynos`: DECON5433/7, DSIM) als mögliche Basis.

## Offene Fragen für die Spec
1. Mainline-Exynos-DRM erweitern (DECON/DSIM für gs101) oder Downstream-Treiber portieren?
2. Reicht als Zwischenschritt ein minimaler Treiber, der nur DPMS (Panel aus/an über DSI-Kommandos + Scanout stoppen) kann, und simpledrm bleibt für das Bild?
3. Energiedomänen für DISP/DPU (gs101-pmdomain-Serie) nötig?
4. Panel-Init-Sequenzen und Timings aus dem Downstream-Panel-Treiber.
5. Rückweg/Absicherung: RAM-Boot, simpledrm als Fallback.

## Regeln
- Nichts upstream einreichen (postmarketOS-KI-Verbot), alles lokal in pmaports (`local:`-Commits, `patches/pmaports/`).
- Gerät: schreibende Befehle nur mit Freigabe; jeder Versuch ins Logbuch.
