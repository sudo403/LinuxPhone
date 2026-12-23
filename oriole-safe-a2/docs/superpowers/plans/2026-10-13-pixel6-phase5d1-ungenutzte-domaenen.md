# Phase 5d.1: Ungenutzte Energiedomänen abschalten – Umsetzungsplan

> **Ausführung:** Der Koordinator führt die Tasks selbst aus (kleiner Umfang, fremder geprüfter Code). Geräteschritte (Power-Taste, Kabel, Urteil über das Bild) macht der Nutzer. Abschluss-Review durch einen frischen Subagenten.

**Ziel:** Der Kernel schaltet beim Start die 13 Energiedomänen ab, die kein Linux-Treiber nutzt (Kamera ×9, TPU, G2D, MFC, BO). Gemessen wird der Strom bei Display aus gegen r25.

**Architektur:** Linaro-Serie „pmdomain: samsung: add support for Google GS101“ v8, Patches 5–10 (nur `drivers/pmdomain/samsung/exynos-pm-domains.c`), unverändert per `git am`. Dazu Gerätebaum: Domänen als Kinder des PMU-Knotens, DTZPC-Adressknoten. genpd schaltet Domänen ohne Nutzer nach `sync_state` ab.

**Spec:** `docs/superpowers/specs/2026-10-13-pixel6-phase5d-energiedomaenen-design.md` (Abschnitte 3–5)

## Globale Vorgaben

Wie Plan 5c („Globale Vorgaben“, „Paket, Gerät, Rückweg“ G1–G9, SR, GL, FZ), mit diesen Änderungen:
- Kurzformen: `R=~/Projekte/pixel6`, `Q=$R/quellen/gs101-pd-v8`, `ar()`/`ph()` als Funktionen, `S=<Scratchpad>`.
- Geflasht ist **r25**; der neue Kernel heißt **r26** (`#27-postmarketOS`).
- `/dev/mem`: in 5d.1 nicht nötig. PMU nur über regmap-debugfs (SMC) lesen.
- W=1 für den Domänen-Treiber: `make … W=1 drivers/pmdomain/samsung/`.

**PMU-Domänen lesen (PD)** – Status aller Unterblöcke per SMC (nur lesend, Spec 2.1):
```bash
ph "echo <PIN> | sudo -S -p '' dd if=/sys/kernel/debug/regmap/17460000.system-controller-pmu_regs/registers bs=15 skip=212 count=434 2>/dev/null" > $S/pmu-pd-<name>.txt
awk -F': ' '{ v[$1] = $2 } END { split("2300 g2d 2380 mfc 2400 csis 2480 pdp 2500 dns 2580 g3aa 2600 ipp 2680 itp 2700 mcsc 2780 gdc 2800 tnr 2880 bo 2900 tpu 2200 dpu 2280 disp 1e00 g3d 2080 hsi0 1880 aoc 1c00 eh", a, " "); for (i = 1; i < length(a); i += 2) { s = sprintf("%04x", strtonum("0x" a[i]) + 4); printf "%-5s STATUS %s\n", a[i+1], v[s] } }' $S/pmu-pd-<name>.txt
```
(Die Zeilenposition `skip=212` stimmt, solange sich die Regmap-Bereiche des PMU nicht ändern; der erste Ausgabewert muss Register `1800` sein.)

**genpd-Zusammenfassung (GS):**
```bash
ph "echo <PIN> | sudo -S -p '' cat /sys/kernel/debug/pm_genpd/pm_genpd_summary"
```

---

### Task 0: Stand und Ausgangsmessung r25

- [ ] **Schritt 1: Bäume** – Laptop `linux/` `5772c4d39`, Baurechner `ef8ae32c3`, beide sauber, GL gleich; pmaports Baurechner `local/x1-akku`, `pkgrel=25`; tmux `pixel6-build` vorhanden.
- [ ] **Schritt 2: Ausgangsmessung r25, Display aus** (Nutzer: Power-Taste aus; Agent: `ph 'systemd-run --user --unit=strom-5d0 sh ~/stromkurz.sh'`; Nutzer zieht das Kabel binnen 30 s, wartet ~3 min, steckt ein, entsperrt, „Developer“). Auswertung wie Plan 5c Schritt 10 → `docs/phase5/2026-10-13-strom-r25-aus.log`, Mittel/Median ins Logbuch.

### Task 1: Treiber (Linaro v8, Patches 5–10)

- [ ] **Schritt 1:** Laptop: `git -C $R/linux am $Q/p5.patch $Q/p6.patch $Q/p7.patch $Q/p8.patch $Q/p9.patch $Q/p10.patch`. Baurechner: dieselben Dateien per `scp` nach `/tmp/gs101-pd-v8/` und dort `git am`. Erwartet: 6 Commits, Autor André Draszik.
- [ ] **Schritt 2: W=1** auf dem Baurechner (`drivers/pmdomain/samsung/`): `exit=0`, keine Warnung.

### Task 2: Gerätebaum

- [ ] **Schritt 1:** `linux/arch/arm64/boot/dts/exynos/google/gs101.dtsi` (Laptop): PMU-Knoten `#address-cells`/`#size-cells`/`ranges` (Spec 3.2), 13 Knoten `pd_<name>: power-domain@<off>` (DNS → ITP, IPP → PDP), 13 Knoten `dtzpc_<name>: dtzpc@<adr>` unter `soc` (nach Adresse einsortiert). Werte aus Spec-Tabelle 2.1.
- [ ] **Schritt 2:** SY (nur die Datei), auf dem Baurechner `make … dtbs` für `exynos/google/gs101-oriole.dtb`: keine Warnung zu den neuen Knoten; `fdtdump` bzw. `dtc -I dtb -O dts` zeigt 13 `google,gs101-pd`-Knoten unter `system-controller@17460000`.
- [ ] **Schritt 3:** Commit auf beiden Bäumen („arm64: dts: gs101: ungenutzte Energiedomänen (Phase 5d.1)“), GL.

### Task 3: Paket r26, RAM-Boot, Prüfung

- [ ] **Schritt 1:** `scripts/export-gs101-display.sh` um `0009-pmdomain-gs101.patch` (`drivers/pmdomain`) erweitern; Betreff 0008 „Anzeigekette, Panel und Energiedomänen“. APKBUILD: `0009-…` in `source=`, pkgrel 26, `pmbootstrap checksum`. G3 bauen (Nutzer auf den Log-Bereich hinweisen), G4, G5, G6, G7, G8.
- [ ] **Schritt 2: Probe** – `ph 'journalctl -k -b --no-pager | grep -iE "exynos-pd|power-domain|subdomain|SMC for power"'`: 13 Domänen ohne Fehler, „has as child subdomain“ für DNS und IPP. Domänen mit `-ENOENT` (immer an) notieren.
- [ ] **Schritt 3: Zustand** – GS: 13 Domänen `off`; PD: deren STATUS `00000000`, DPU/DISP/G3D/HSI0/AOC/EH `00000001`. Abweichungen: stoppen, Ursache suchen.
- [ ] **Schritt 4: Rückschritte** – Nutzer: Bild normal; 5 Aus/An (Power-Taste), FZ = 0; Stillstand 0–2 Bilder; glmark2 ≥ 800 (offene SSH-Sitzung, Plan 5c Schritt 11); Akku/Laden (`max170xx_battery` capacity/status, Kabel ziehen/stecken).
- [ ] **Schritt 5: Messung r26, Display aus** – wie Task 0 Schritt 2 → `docs/phase5/2026-10-13-strom-r26-aus.log`; Vergleich mit r25 (Mittel und Median).
- [ ] **Schritt 6:** Logbuch, CLAUDE.md-Status, SR, Repo-Commit + Push.

### Task 4: Abnahme, Flashen

- [ ] **Schritt 1: Neustart/Ausschalten** (RAM-gebootet r26): `reboot` → bootet geflashten r25, Bild da (Module passen dann nicht: Google-Logo bleibt möglich → Plan 5c „Stolperfalle Module“; dafür zählt nur, dass der Bootloader durchläuft); erneut RAM-Boot r26; `reboot bootloader` → Fastboot-Bild sichtbar; `poweroff` → aus, Power+Leiser → Fastboot sichtbar.
- [ ] **Schritt 2: 30 min Nutzung** (Nutzer), danach FZ und `journalctl -k -b | grep -ci "pd\b.*fail"` = 0.
- [ ] **Schritt 3: Abschluss-Review** (frischer Subagent: DT gegen Spec-Tabelle, Export, Ledger).
- [ ] **Schritt 4: Freigabe** „ja, flash r26“ → Slot a `fastboot flash boot_a`/`vendor_boot_a`, `fastboot reboot`; Prüfung wie Schritt 3 von Task 3 (kurz).
- [ ] **Schritt 5:** Logbuch, CLAUDE.md (Status + Fakten: Domänen, Notschalter `status = "disabled"` – nicht `pd_ignore_unused`, Review I1 –, PD-Lesebefehl), Roadmap (5d.1 erledigt, 5d.2 offen), patches/pmaports, Commit + Push.
