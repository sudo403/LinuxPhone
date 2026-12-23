# Pixel 6 (google-oriole) – Phase 5d.2: Anzeige stromlos (DPU/DISP bei Display aus)

Datum: 2026-10-13
Status: umgesetzt (r28, Review-Fixes r29); Abweichungen und offene Punkte in Abschnitt 6
Vorgänger: Spec 5d `docs/superpowers/specs/2026-10-13-pixel6-phase5d-energiedomaenen-design.md` (5d.1 abgeschlossen, r26 geflasht; Abschnitt 6 = Rahmen für 5d.2), Ledger `docs/phase5/2026-10-13-phase5d-ledger.md`
Grundlagen: Vorab-Tests (Logbuch 2026-10-13 22:10–22:25, Dumps `docs/phase5/2026-10-13-vorab-5d2/`)

## 1. Ziel und Rahmen

**Ziel:** Bei „Display aus“ schaltet der Kernel die Energiedomänen DPU und DISP ab, bei „an“ wieder ein. Danach muss das Bild wie in 5c wiederkommen. Der Weg führt über genpd und Runtime-PM, nicht über eigene PMU-Schreibzugriffe. Das ist auch die Grundlage für System-Suspend.

**Rahmen:** wie 5d.1 (privat, nichts upstream; RAM-Boot vor dem Flashen; Bau auf dem Baurechner; jeder Geräteversuch ins Logbuch).

**Nicht Teil von 5d.2:** ULPS/Hibernation, System-Suspend, GPU-Domänen, ACPM-DVFS „disp“ (400 MHz, Spannung der Anzeige), die Messhilfe `pd-test` (fliegt wieder raus).

## 2. Befunde aus den Vorab-Tests (r26/r27, 2026-10-13)

| Frage | Ergebnis |
|---|---|
| CMU_DISP aus EL1 lesbar? | ja, alle 26 vorhandenen Register; der 5a-Hänger kam von nicht vorhandenen Adressen |
| S2MPU DPU0–2 beim Bootloader-Stand | v1.1, **CTRL0 = 0 (aus)**, CTRL1 3, CFG 0; Lesen von 0x100 (nur v2) hängt das Gerät auf |
| DPU/DISP aus/an per TZPC-SMC + PMU | geht, alle SMCs 0, je 0,15–0,27 ms, `STATES` 0x80 im Aus |
| Zugriff nach dem An | kein SError: EL3 stellt die Zugriffsrechte her |
| **S2MPU nach dem An** | **CTRL0 weiter 0** – blockiert nicht, nichts zu tun |
| verloren (CMU/SYSREG) | CMU_DISP 0x1800 (1), 0x600 (0x10), 0x800 (0xF1000000); CMU_DPU dieselben drei; SYSREG_DPU DRCG_EN (0x8003FFFF); QCH-Register, SYSREG_DISP, DMA-Gating behalten ihre Werte |
| verloren (Anzeigeblöcke) | gegenüber dem 5c-Zustand „aus“ nur Zähler/Debug, WIN5 FUNC_CON_0/END_POSITION, DSIMIF0_SEL (0 → 4) und zwei DSIM-Register – alles schreibt die Init aus 5b/5c; alle 5c-Kandidaten (Spec 5c 3.4) unverändert |
| Bild nach eigenem Aus/An + Rückschreiben + Init 5b/5c | **normal** (Nutzer) |

Ergebnis: Wiederhergestellt werden müssen nur CMU_DPU (samt SYSREG_DPU) und CMU_DISP. Alles Übrige erledigen EL3 (TZPC) und die vorhandene Init.

## 3. Design

### 3.1 Domänen und Verbraucher (DT, Export 0008)

- `pd_disp: power-domain@2280` und `pd_dpu: power-domain@2200` (`power-domains = <&pd_disp>`) unter dem PMU-Knoten, `samsung,dtzpc` auf neue Knoten `dtzpc_disp` (0x1C210000) und `dtzpc_dpu` (0x1C010000).
- `power-domains = <&pd_dpu>` an **decon0, dpp0, dsim0 und cmu_dpu**. DECON und DSIM liegen physisch in DISP; über das Elternteil ist DISP an, solange DPU an ist (Android hängt den DECON ebenfalls an `pd_dpu`).
- `sysreg_dpu`: Eigenschaft `clocks` entfernen. Sonst hält der Syscon `gout_dpu_sysreg_dpu_pclk` dauerhaft vorbereitet (am Gerät gesehen), damit CMU_DPU dauerhaft aktiv und `pd_dpu` nie aus. Der Zugriff braucht den Takt nicht, die Gates laufen automatisch (HWACG).
- decon0 bekommt zwei weitere Registerbereiche: `cmu-disp` (0x1C200000, 0x4000) und `sysreg-disp` (0x1C220000, 0x1000). Kein anderer Treiber beansprucht sie.

### 3.2 CMU_DPU: Mainline-Takttreiber mit Runtime-PM (lokaler Patch `clk-gs101.c`)

- Für `google,gs101-cmu-dpu` `exynos_arm64_register_cmu_pm(pdev, true)` statt `exynos_arm64_register_cmu()`, Treiber mit `SET_RUNTIME_PM_OPS(exynos_arm64_cmu_suspend, exynos_arm64_cmu_resume, NULL)`. Die übrigen gs101-CMUs bleiben ohne Runtime-PM; ihre PM-Ops laufen nie.
- Damit sichert der Takttreiber beim Runtime-Suspend alle `dpu_clk_regs` (MUX, DIV, OPTION, Gates, PCH, QCH) und SYSREG_DPU (DRCG/MEMCLK) und stellt sie beim Resume wieder her. Das ist Androids `dpu_save`-Liste und mehr.
- Der Takt-Kern weckt CMU_DPU vor jedem Zugriff (`clk_pm_runtime_get`). `clk_summary` bei Display aus schaltet die Domäne also kurz ein, statt das Gerät aufzuhängen.
- Beim Start schaltet genpd nichts ab, solange nicht alle Verbraucher gebunden haben (`stay_on` bis `sync_state`). Wird `gs101_drm` nie geladen (Notbremse), bleibt die Domäne an, und simpledrm funktioniert weiter.

### 3.3 CMU_DISP: eigene Wiederherstellung (kein Mainline-Treiber)

- Ablauf als Daten im `gs101_seq`-Format, neue Bereiche `GS101_RG_CMUDISP` und `GS101_RG_SYSREGDISP`. Schreibt die Bootloader-Werte aus dem Dump in Androids `disp_save`-Reihenfolge: 0x1800 = 1, 0x600 = 0x10, QCH 0x3018…0x3004 = 0x003F0002, 0x800 = 0xF1000000; SYSREG_DISP 0x104 = 0, 0x108 = 1.
- **Wann:** genpd-Benachrichtigung `GENPD_NOTIFY_PRE_ON` der Domäne `pd_dpu`, angemeldet vom DECON (`dev_pm_genpd_add_notifier`). Zu diesem Zeitpunkt ist DISP (Elternteil) schon an, DPU noch nicht, genau wie bei Android (erst DISP an + Rückschreiben, dann DPU).
- Nur wenn nötig: Steht `0x600` auf 0x10 und `0x800` auf 0xF1000000, ist nichts verloren (reine Prüfung, KUnit). Sonst den Ablauf schreiben, mitzählen und in debugfs `decon` ausgeben.

### 3.4 Runtime-PM in gs101-drm

Gemeinsame Helfer in `gs101_drm_drv.c`: `gs101_pd_get(dev, &held)` und `gs101_pd_put(dev, &held)`; Modulparameter **`pd_keep`** (bool, 0644, Standard 0).

| Gerät | Probe | Display aus (Ende des Stopps) | Display an (vor dem ersten Registerzugriff) |
|---|---|---|---|
| DECON | `pm_runtime_set_active`, `get_noresume`, `devm_pm_runtime_enable`; `held = true`; Notifier anmelden | nur wenn Zustand `aus` (gestoppt + zurückgesetzt): Takte `clk_bulk_disable_unprepare`, `gs101_pd_put` | `gs101_pd_get` (schaltet beide Domänen an, Notifier stellt CMU_DISP her), Takte an (weckt CMU_DPU) |
| DPP | wie DECON | in `atomic_disable` nach dem Stopp: Takte aus, `put` | in `atomic_update`, Zustand `aus`: `get`, Takte an, dann Init |
| DSIM | wie DECON (ohne Takte) | nach Stopp und Isolation: `put` | Encoder-enable: `get` vor der PHY/Init |

- `put` unterbleibt bei `pd_keep = 1` (dann Verhalten 5d.1) und in allen Fehlerfällen, in denen ein Block noch laufen könnte: DECON `aus-ohne-reset` oder `fehler`, DPP ohne Stopp (bei `decon_keep`), DSIM mit `dsim_keep`. Wer seine Referenz behält, hält beide Domänen an.
- `held` verhindert doppeltes `get`/`put`, auch wenn `pd_keep` zur Laufzeit umgeschaltet wird.
- Fehlschlag von `get` (Domäne geht nicht an): Fehler melden, Zustand `fehler`, kein Registerzugriff.

### 3.5 Zugriffe bei stromloser Domäne absichern

Registerlesen bei Domäne aus = SError, das Gerät hängt. Abgesichert über `pm_runtime_get_if_active()` (> 0 → lesen, `put`; sonst nicht lesen):
- sysfs `frame_count` (für alle lesbar): gibt dann 0 aus
- debugfs `decon`, `decon-regs`, `dpp`, `dpp-regs`, `dsim`, `dsim-regs`: Zeile `# Domäne aus: nicht gelesen`, Zähler/Zustände weiter ausgeben
- Log-Zeilen nach dem Stopp (`gs101_decon_log`, DPP-/DSIM-Stopp-Meldung) lesen vor dem `put`
- DSI-Befehle: der DSIM lehnt im Zustand `aus` schon ab (`-ENODEV`), dabei bleibt es
- `recover`: läuft nur bei aktivem CRTC (Domäne an)

### 3.6 Messhilfe `pd-test` entfernen

`gs101_pdtest.{c,h}` und die debugfs-Datei fliegen raus (sie würde an genpd vorbei schalten). `scripts/reg-probe.py` bleibt.

### 3.7 KUnit

- CMU_DISP-Ablauf auf Registermodell mit den Reset-Werten aus dem Vorab-Test (0 bei 0x1800/0x600/0x800, QCH 0x003F0002, SYSREG 0/1): danach alle Werte = Dump `reg-probe-1-cmu-disp-s2mpu0.log`
- Entscheidung „nötig“: Bootloader-Werte → nein; Reset-Werte → ja; einzelne Abweichung → ja
- Helfer `gs101_pd_should_put(state…, pd_keep)` für DECON/DPP/DSIM (wie `gs101_decon_may_reset_dpp`)

## 4. Abnahmekriterien

| # | Kriterium | Prüfung |
|---|---|---|
| 0 | W=1 ohne Warnungen (gs101-drm, clk-gs101, pmdomain), KUnit grün, dtb ohne Warnungen | Baurechner |
| 1 | Boot wie bisher: Bootloader-Bild bleibt, DECON/DPP/DSIM `übernommen`; `pd_dpu`/`pd_disp` proben ohne Fehler; genpd: beide `on`, Geräte aktiv | dmesg, `pm_genpd_summary` |
| 2 | Display aus → beide Domänen `off` (genpd **und** PMU-STATUS 0) | GS, PD |
| 3 | Display an → Bild normal, Init-Fehler 0, CMU_DISP-Rückschreiben gezählt | Nutzer, debugfs |
| 4 | Bei Display aus: `frame_count`, alle debugfs-Dateien und **`clk_summary`** lesen ohne Hänger | Gerät |
| 5 | 20 Aus/An-Zyklen unter Last (Helligkeitsschleife + Leseschleife wie 5c), 0 Fehler, Bild jedes Mal normal | Gerät |
| 6 | glmark2 ≥ 800; `recover` während glmark2 ok | wie 5c |
| 7 | `pd_keep = 1` zur Laufzeit → nächstes Aus lässt beide Domänen an; zurück auf 0 → wieder aus | GS |
| 8 | **Strom Display aus** (≥ 20 Werte, `stromlog5d.sh`) ≤ 201 mA, Differenz dokumentiert | Logbuch |
| 9 | `reboot`, `reboot bootloader`, `poweroff` aus Display aus (Domänen aus); Phosh-Leerlauf schaltet aus | Gerät |
| 10 | Nutzung 30 min ohne neue Fehler | Journal |

## 5. Risiken

| Risiko | Folge | Gegenmaßnahme |
|---|---|---|
| CMU_DPU mit Runtime-PM verhält sich beim Start anders | kein Bild ab Laden des Moduls, Übernahme scheitert | RAM-Boot; genpd `stay_on`; Rückfall: Variante B (cmu_dpu ohne Domäne, CMU_DPU-Liste selbst zurückschreiben wie `pd-test`) |
| Ein Leseweg bei stromloser Domäne übersehen | Hänger | Abschnitt 3.5, Abnahme 4; Hard-Reset |
| CMU_DISP-Rückschreiben zu spät (DPU-An braucht DISP-Takte) | DPU-An scheitert | PRE_ON-Zeitpunkt wie Android |
| Weitere Verbraucher halten CMU_DPU (z. B. andere Syscons) | Domäne geht nicht aus | `clk_summary`, `pm_genpd_summary` zeigen es |
| Gewinn klein | wenige mA | trotzdem Grundlage für Suspend, Ergebnis ehrlich dokumentieren |

## 6. Umsetzung und Abweichungen (r28/r29, Abschluss-Review 2026-10-13)

- **Helfer:** In gs101-drm heißen sie `gs101_pd_init/on/off/active/idle` (statt `get`/`put`). Ein gemeinsamer Helfer `gs101_pd_should_put` fehlt. Es gibt nur `gs101_decon_may_power_off()` (KUnit). DPP und DSIM geben ab, sobald sie gestoppt sind. `pd_keep` prüft `gs101_pd_off()` selbst. Diese beiden Entscheidungen haben keinen KUnit-Test.
- **Kein Registerzugriff ohne Referenz (Review I1, r29):** Scheitert das Einschalten der Domäne, fassen `gs101_decon_quiesce()`, das CRTC-Abschalten und der DSIM-Stopp nichts an, solange `pd.held` falsch ist. Der Zustand bleibt `fehler`, das nächste An versucht es erneut.
- **Probe-Fehler (Review M1, r29):** `gs101_pd_init()` gibt Takte und Referenz per devm wieder ab. Die Domänen bleiben trotzdem an, denn genpd schaltet vor `sync_state` nichts ab.
- **CMU_DPU-Wiederherstellung (Review M4):** Der Mainline-Takttreiber schreibt in der Reihenfolge von `dpu_clk_regs`: MUX, OPTION, DIV, Gates, PCH, QCH. Android schreibt die OPTION zuletzt. Am Gerät war das in > 20 Zyklen ohne Folgen.
- **DT-Bindung (Review M5):** `sysreg_dpu` ohne `clocks` verletzt `samsung,exynos-sysreg.yaml`, dort ist `clocks` für `google,gs101-dpu-sysreg` Pflicht. Die Abweichung ist bewusst (Abschnitt 3.1); `dtbs_check` würde sie melden.
- **System-Suspend (Review M3):** `gs101_cmu_pm_ops` enthält nur Runtime-Ops. Für Suspend fehlt noch `SET_NOIRQ_SYSTEM_SLEEP_PM_OPS(pm_runtime_force_suspend, pm_runtime_force_resume)` wie bei exynos5433. Das gehört in die Suspend-Phase.
- **Ungeprüft (Review M7):** Vorab-Test 3 hat nur Androids Liste gemessen. Die CMU_DISP-Gates 0x2000–0x2024 und 0x604 sind nach dem An nicht gelesen. Wegen des globalen Auto-Gatings (OPTION 0xF1000000) ist das wohl harmlos.
- **Neue Gefahr bei Display aus (Review M2):** Nicht nur gs101-drm, auch andere Lesewege erreichen die stromlosen Blöcke:
  - regmap-debugfs der Syscons `sysreg_dpu` (0x1C020000) und `sysreg_disp` (0x1C221000)
  - `/dev/mem`-Skripte (`dpu-regdump.py`, `reg-probe.py`)

  Sie hängen das Gerät auf. Nur bei Display an oder mit `pd_keep=1` benutzen.
- **Strom:** Kein messbarer Gewinn. Im gleichen Zeitfenster wie r26 liegt r28 bei 200,9 statt 200,6 mA; der Gewinn durch DPU/DISP aus liegt also im Rauschen. Die Schwelle in Abnahme 8 (= Ausgangswert r26) war ungeeignet. Der Nutzen von 5d.2 ist die Grundlage für Suspend und ein sauberer Zustand.

