# Pixel 6 (google-oriole) – Phase 5d: Energiedomänen

Datum: 2026-10-13
Status: 5d.1 umgesetzt und abgenommen (r26, Abschluss-Review „With fixes“, nur Doku); 5d.2 als Rahmen (Details nach den Vorab-Messungen in Abschnitt 6.2)
Roadmap: `docs/roadmap.md` (Teil D „Display richtig“, Vorarbeit Suspend). Vorgänger: Spec 5c `docs/superpowers/specs/2026-10-13-pixel6-phase5c-decon-dsc-dpp-design.md`, Ledger 5c `docs/phase5/2026-10-13-phase5c-ledger.md`
Grundlagen: Domänen-Bestandsaufnahme `docs/phase5/2026-10-13-pmu-domaenen-r25.txt` (Logbuch 2026-10-13 21:25), Linaro-Serie „pmdomain: samsung: add support for Google GS101“ v8 (André Draszik, 2026-03-18, nicht gemergt; Patchwork-Serie 1068717, lokal `quellen/gs101-pd-v8/`), Android `kernel/google-modules/soc/gs` + `kernel/devices/google/gs101` Zweig `android-gs-raviole-6.1-android16` (lokal `quellen/`, gitignored)

## 1. Ziel und Rahmen

**Ziel 5d:** Energiedomänen des gs101 werden vom Kernel geschaltet. Zwei Stufen (Nutzerentscheidung 2026-10-13, „zweistufig“):

- **5d.1 – ungenutzte Domänen aus:** Der Kernel bekommt einen Energiedomänen-Treiber (Linaro v8, privat übernommen) und schaltet beim Start die 13 Domänen ab, die kein Linux-Treiber nutzt: Kamera (CSIS, PDP, DNS, G3AA, IPP, ITP, MCSC, GDC, TNR), TPU, G2D, MFC, BO. Billig, nur RAM-Boot-Risiko, möglicherweise der größere Strom-Gewinn.
- **5d.2 – Anzeige stromlos:** Bei „Display aus“ schaltet `gs101-drm` die Domänen DPU und DISP ab, bei „an“ wieder ein und stellt alles wieder her, was dabei verloren geht (Abschnitt 6).

**Warum der Zuschnitt sich geändert hat:** Die Roadmap ging davon aus, dass der große Stromanteil in den Takten und Domänen der Anzeige liegt. Die Messungen sprechen dagegen:
- 5c hat DECON/DSC/DPP gestoppt und zurückgesetzt, DSIM-PLL ist seit 5b aus: 233 mA statt 237 mA, also praktisch nichts.
- CMU_DPU läuft im Mainline-Kernel schon mit automatischer Taktabschaltung (HWACG, `auto_clock_gate`, `CONTROLLER_OPTION`). Ein ruhender Block hat damit kaum noch Taktverbrauch; übrig bleibt Leckstrom, den nur das Abschalten der Domäne beseitigt.
- Der Bootloader lässt **alle** Domänen an (Bestandsaufnahme, Abschnitt 2.1), auch die 13 ohne Nutzer. Unter Android schaltet der Kernel sie kurz nach dem Start ab. Bei uns laufen sie dauerhaft mit.

**Rahmen (unverändert):**
- privat, **nichts upstream**; die Linaro-Patches werden nur lokal übernommen (GPL-2.0, Herkunft im Patch-Kopf genannt), alles als `local:`-Patches in pmaports, Export nach `patches/pmaports/`
- schreibende Gerätebefehle (Flashen) nur nach Freigabe; jeder Geräteversuch ins Logbuch
- Code auf dem Laptop x1, KUnit/Build/Commit auf dem Baurechner mit sichtbarem Fortschritt (tmux `pixel6-build` + `pmbootstrap log`)
- getestet wird per RAM-Boot, geflasht erst nach der Abnahme

**Nicht Teil von 5d:**
- GPU-Domänen G3D/EMBEDDED_G3D per Runtime-PM (eigener Schritt; EMBEDDED_G3D braucht PLL-Schritte in CMU_G3D, das Mainline nicht kennt)
- AOC, EH, HSI1, BUS0–2, CORE abschalten (Abschnitt 5.3)
- Domänen-Regler (`domain-supply`, z. B. eigene Schienen für TPU/G3D)
- System-Suspend selbst (danach, eigene Phase)

## 2. Ausgangslage (Kernel r25, geflasht 2026-10-13)

### 2.1 Bestandsaufnahme der Domänen (2026-10-13 21:25, nur lesend)

Gelesen per SMC über die PMU-Regmap (`/sys/kernel/debug/regmap/17460000.system-controller-pmu_regs/registers`, Lesen geht bei gs101 nur über EL3). Alle Domänen mit Steuerung durch Linux sind **an** (`CONFIGURATION` 1, `STATUS` 1, `STATES` 0x10):

| PMU-Offset | Domäne | Nutzer unter Linux (r25) | DTZPC (Android `need_smc` − 0x204) | Elternteil |
|---|---|---|---|---|
| 0x1880 | AOC | keiner (Firmware evtl. aktiv) | 0x1A010000 | – |
| 0x1A00/0x1A80/0x1B00/0x1B80 | BUS0/BUS1/BUS2/CORE | System | – / 0x1F010000 / 0x20010000 / – | – |
| 0x1C00 | EH | keiner | 0x17010000 | – |
| 0x1E00 / 0x2000 | G3D / EMBEDDED_G3D | panfrost | 0x1C410000 / – | – / G3D |
| 0x2080 / 0x2100 / 0x2180 | HSI0 / HSI1 / HSI2 | USB / – / UFS | 0x11010000 / – / 0x14410000 | – |
| 0x2200 / 0x2280 | DPU / DISP | gs101-drm | 0x1C010000 / 0x1C210000 | DISP / – |
| **0x2300** | **G2D** | keiner | 0x1C610000 | – |
| **0x2380** | **MFC** | keiner | 0x1C810000 | – |
| **0x2400** | **CSIS** | keiner | 0x1A410000 | – |
| **0x2480** | **PDP** | keiner | 0x1AA10000 | – |
| **0x2500** | **DNS** | keiner | 0x1B010000 | **ITP** |
| **0x2580** | **G3AA** | keiner | 0x1A810000 | – |
| **0x2600** | **IPP** | keiner | 0x1AC10000 | **PDP** |
| **0x2680** | **ITP** | keiner | 0x1B410000 | – |
| **0x2700** | **MCSC** | keiner | 0x1B710000 | – |
| **0x2780** | **GDC** | keiner | 0x1BA10000 | – |
| **0x2800** | **TNR** | keiner | 0x1BC10000 | – |
| **0x2880** | **BO** | keiner | 0x1CA10000 | – |
| **0x2900** | **TPU** | keiner | 0x1CC10000 | – |

Fett: Domänen von 5d.1. Quellen: Offsets aus `flexpmu_cal_local_gs101.h` und `exynos-regs-pmu.h` (Mainline), DTZPC und Eltern aus Android `gs101-pm-domains.dtsi`. Android benennt den HSI2-Knoten fälschlich `pd-hsi2@17462080`; sein `reg` ist mit 0x17462180 richtig (Mainline-Header, gelesener Status).

### 2.2 Wie Android eine Domäne schaltet

`exynos-pd.c` → `cal_pd_control()` → `pmucal_local_enable/disable()` (`cal-if/pmucal_local.c`), Abläufe in `cal-if/gs101/flexpmu_cal_local_gs101.h`:

- **Aus:** (1) Register sichern, die das Abschalten löscht (Liste `*_save`: CMU-Register der Domäne, SYSREG, einige IP-Register; nur gelesen, wenn `STATUS` = 1), (2) SMC `0x82000410` (`SMC_CMD_PREPARE_PD_ONOFF`) mit `EXYNOS_GET_IN_PD_DOWN` (0), DTZPC-Adresse + 0x204, `RUNTIME_PM_TZPC_GROUP` (2) – EL3 sichert die Zugriffsrechte der Domäne, (3) `CONFIGURATION` = 0, auf `STATUS` = 0 warten.
- **An:** (1) `CONFIGURATION` = 1, auf `STATUS` = 1 warten, (2) SMC mit `EXYNOS_WAKEUP_PD_DOWN` (1) – EL3 stellt die Zugriffsrechte wieder her, (3) gesicherte Register zurückschreiben.
- Für alle 5d.1-Domänen und für DPU/DISP besteht der PMU-Teil nur aus „`CONFIGURATION` schreiben, auf `STATUS` warten“. Nur EMBEDDED_G3D hat zusätzliche PLL-Schritte.
- Ohne den SMC sind nach dem Wiedereinschalten die Zugriffsrechte (DTZPC) auf Reset-Werten; Linux-Zugriffe auf die Blöcke enden laut Linaro in SErrors.

### 2.3 Linaro-Serie v8

Zehn Patches, davon sechs für den Treiber `drivers/pmdomain/samsung/exynos-pm-domains.c` (5 Regmap, 6 Register-Offsets, 7 `google,gs101-pd`, 8 `dev_err`, 9 TZPC-SMC, 10 `domain-supply`), vier für Bindings. Geprüft 2026-10-13: Patches 5–10 lassen sich in Reihe sauber auf unseren Baum (7.3-rc6, `tensor-master` `e8f42849`) anwenden.

Verhalten:
- Domänen sind Kindknoten des PMU-Knotens (`google,gs101-pd`, `reg` = Offset im PMU, `label`), Zugriff über die SMC-Regmap des PMU (`syscon_node_to_regmap`).
- `samsung,dtzpc` zeigt auf einen Knoten mit der DTZPC-Basisadresse; der Treiber ruft den SMC mit Basis + 0x204. Beim Probe schickt er einen Test-SMC „sichern“; antwortet EL3 mit `-ENOENT` (Domäne kennt den SMC nicht, laut Linaro z. B. HSI2), wird die Domäne `GENPD_FLAG_ALWAYS_ON`.
- Reihenfolge wie Android: SMC vor dem Aus, SMC nach dem An.
- Unterdomänen über `power-domains` im Domänenknoten (`of_genpd_add_subdomain`); fw_devlink sorgt dafür, dass das Elternteil zuerst probt.
- genpd schaltet Domänen ohne Nutzer in `sync_state` ab (Kern 7.3: `stay_on` bis `sync_state`; `of_genpd_sync_state()` ruft `genpd_power_off()` direkt, schon in `late_initcall`). Der Kernel-Parameter `pd_ignore_unused` wirkt nur auf `genpd_power_off_unused()` (`late_initcall_sync`) und verhindert das Abschalten hier **nicht** (Review 5d.1, I1).

### 2.4 Weitere Befunde (für 5d.2)

- **S2MPU der Anzeige** (`0x1C160000`, `0x1C170000`, `0x1C180000`, Android `gs101-s2mpu.dtsi`): Laut Google-Hypervisor-Code (`pkvm-s2mpu/common/hyp/s2mpu.c`) **muss eine S2MPU nach dem Einschalten im Zustand „an, alles blockieren“ starten**; unter Android stellt pKVM sie bei jedem Domänen-An wieder her (`s2mpu_resume`). Wir haben kein pKVM (`kvm-arm.mode=nvhe`). Nach einem DPU-Aus/An liest der DPU-DMA also vermutlich nichts mehr, bis jemand die S2MPU freigibt. Ob EL3 das beim SMC mit erledigt (die Android-DT-Knoten tragen `power-domain-id` = DTZPC-ID, ein Rest aus der EL3-Zeit), ist offen.
- **CMU_DISP** (`0x1C200000`) hat kein Mainline-Gegenstück. Der Hänger in 5a (Logbuch 2026-10-13 12:00) kam vermutlich vom Lesen nicht vorhandener Register (gelesen wurden 0x608–0x61C, 0x804–0x82C, 0x1804–0x183C, 0x2028–0x20FC). Vorhanden laut `cmucal-sfr.c` sind nur 0x600, 0x604, 0x800, 0x1800, 0x2000–0x2024, 0x3004–0x3018 (+ Debug 0x7004–0x7018); Android liest genau diese aus EL1.
- **CMU_DPU** und **SYSREG_DPU** pflegt der Mainline-Takttreiber (Register-Sicherung über Runtime-PM, sobald der CMU-Knoten eine Domäne hat – in 5d.2 zu prüfen).

## 3. Design 5d.1

### 3.1 Treiber

- Linaro-Patches 5–10 unverändert in den Kernel-Arbeitsbaum `linux/` (per `git am`, ein Commit je Patch mit Original-Betreff, Autor und `Signed-off-by`; die Herkunft nennt der Betreff des pmaports-Patches 0009). Bindings (Patches 1–4) und `MAINTAINERS` werden nicht übernommen.
- Neuer pmaports-Patch **0009-pmdomain-gs101.patch** (Export von `drivers/pmdomain/samsung`), `scripts/export-gs101-display.sh` bekommt die Zeile dazu. Config `CONFIG_EXYNOS_PM_DOMAINS=y` ist schon gesetzt, ebenso `PM_GENERIC_DOMAINS(_OF)`.
- Kein eigener Code außer DT. Abweichungen vom Linaro-Stand nur, wenn der Bau oder das Gerät es erzwingen; jede Abweichung als eigener Commit mit Begründung.

### 3.2 Gerätebaum (`gs101.dtsi`, Export wie bisher in 0008)

- PMU-Knoten `pmu_system_controller`: `#address-cells = <1>`, `#size-cells = <1>`, `ranges = <0x0 0x17460000 0x10000>` (bestehende Kinder `syscon-poweroff`/`syscon-reboot` haben kein `reg`, bleiben gleich).
- 13 Kindknoten `power-domain@<offset>` mit `compatible = "google,gs101-pd"`, `reg = <offset 0x80>`, `#power-domain-cells = <0>`, `label` (klein: `g2d`, `mfc`, `csis`, `pdp`, `dns`, `g3aa`, `ipp`, `itp`, `mcsc`, `gdc`, `tnr`, `bo`, `tpu`), `samsung,dtzpc = <&dtzpc_…>`; `dns` mit `power-domains = <&pd_itp>`, `ipp` mit `power-domains = <&pd_pdp>`.
- 13 Knoten `dtzpc@<adresse>` unter `soc` mit `compatible = "google,gs101-dtzpc"`, `reg = <adresse 0x10000>`. Kein Treiber bindet sie; sie liefern nur die Adresse. Die im Binding verlangte `clocks`-Eigenschaft fehlt (Kamera-/TPU-CMUs gibt es in Mainline nicht; der Treiber nutzt sie nicht).
- **Nicht beschrieben** werden alle übrigen Domänen (Abschnitt 2.1). Was nicht im DT steht, fasst Linux nicht an – sie bleiben wie vom Bootloader gesetzt an. Insbesondere DPU/DISP erst in 5d.2: Ohne Nutzer im DT würde genpd sie sonst als „ungenutzt“ abschalten und das Bild wäre weg.

### 3.3 Erwarteter Ablauf beim Start

Probe je Domäne: Test-SMC „sichern“ (Domäne an) → Status lesen (an) → `pm_genpd_init(…, an)`. Nach `sync_state` schaltet genpd die 13 Domänen ab (Kinder vor Eltern): je SMC „sichern“, `CONFIGURATION` 0, `STATUS` 0 (≤ 1 ms, Treiber-Zeitlimit). Bild, Touch, USB, GPU unbeteiligt.

### 3.4 Notschalter, Rückfall

- **RAM-Boot:** Ein Neustart ohne RAM-Boot startet den geflashten r25. Ein Hänger beim Start oder Neustart: Power-Taste lang (Hard-Reset) → r25.
- **Ohne Abschalten testen:** `pd_ignore_unused` wirkt hier nicht (Abschnitt 2.3). Stattdessen alle Domänenknoten `status = "disabled"` (Neubau) oder, ungeprüft, `initcall_blacklist=exynos4_pm_init_power_domain` über `kernel-cmdline.conf` (Treiber startet gar nicht, Domänen bleiben an).
- **Einzelne Domäne ausnehmen:** Knoten im DT `status = "disabled"` (Neubau).

## 4. Abnahmekriterien 5d.1

| # | Kriterium | Prüfung |
|---|---|---|
| 0 | Kernel baut, W=1 für `exynos-pm-domains.c` ohne neue Warnungen, DT übersetzt ohne Warnungen | Baurechner |
| 1 | 13 Domänen proben, keine Probe-Fehler, Unterdomänen DNS→ITP, IPP→PDP gemeldet | `dmesg` |
| 2 | Nach dem Start sind die 13 Domänen **aus**: genpd-Zusammenfassung „off“ **und** PMU-`STATUS` 0 (Gegenprobe über regmap-debugfs wie Abschnitt 2.1); alle übrigen Domänen weiter an | `/sys/kernel/debug/pm_genpd/pm_genpd_summary`, Regmap-Dump |
| 3 | Kein SMC-Fehler; Domänen mit `-ENOENT` (immer an) werden benannt und dokumentiert | `dmesg` |
| 4 | Keine Rückschritte: Bild, Touch, Aus/An des Displays (5 Zyklen), glmark2 ≥ 800, USB-Netz/SSH, Laden, Akkuanzeige | wie Abnahme 5c |
| 5 | Neustart (`reboot`), `reboot bootloader` (Fastboot-Bild) und Ausschalten mit anschließendem Einschalten funktionieren | Gerät |
| 6 | **Strom Display aus** (Akku, `stromkurz.sh`, ≥ 20 Werte) gemessen, gegen eine frische r25-Messung unter gleichen Bedingungen; Differenz dokumentiert. Kein Mindestwert (Nutzen ist die offene Frage), aber **nicht höher** als r25 | Logbuch |
| 7 | 30 min Nutzung ohne Hänger, keine neuen Fehlerzeilen | Journal |

Danach: Freigabe zum Flashen, Logbuch, CLAUDE.md, Roadmap.

## 5. Risiken 5d.1

| Risiko | Folge | Gegenmaßnahme |
|---|---|---|
| Ein Block ist doch aktiv (Firmware, Bus-Master), Abschalten hängt den Bus | Hänger beim Start | RAM-Boot, Hard-Reset → r25; Domäne im DT ausnehmen, einzeln eingrenzen |
| EL3 lehnt den SMC für eine Domäne ab | Domäne bleibt „immer an“ (Treiberlogik) | dokumentieren, kein Fehler |
| Bootloader greift beim Neustart auf eine abgeschaltete Domäne zu | Hänger beim `reboot` | Android schaltet dieselben Domänen ab und startet neu – unwahrscheinlich; Abnahme 5 prüft es, Hard-Reset hilft |
| `sync_state` kommt nie (fw_devlink wartet auf einen Verbraucher) | Domänen bleiben an, kein Schaden | `pm_genpd_summary` zeigt es; dann Ursache suchen |
| Nutzen gering | 5d.1 bringt kaum mA | trotzdem Grundlage für 5d.2 und Suspend; Ergebnis ehrlich dokumentieren |

### 5.3 Bewusst nicht in 5d.1

- **AOC:** Firmware des Always-on-Prozessors läuft evtl. schon (Bootloader); Abschalten ohne Treiber ungeprüft.
- **EH, HSI1:** ohne Nutzer, aber EH hängt am Speicherpfad (Kompression) und HSI1 an PCIe/Modem; erst nach 5d.1-Ergebnis einzeln prüfen.
- **G3D/EMBEDDED_G3D:** GPU-Runtime-PM, eigener Schritt.

## 6. 5d.2 – Anzeige stromlos (Rahmen)

### 6.1 Was beim DPU/DISP-Aus verloren geht und wer es herstellt

| Teil | Herstellung |
|---|---|
| DTZPC (Zugriffsrechte) | EL3 per SMC (Treiber aus 5d.1) |
| CMU_DPU, SYSREG_DPU (DRCG/MEMCLK) | Mainline-Takttreiber, wenn `cmu_dpu` `power-domains = <&pd_dpu>` bekommt (Runtime-PM-Sicherung prüfen) |
| CMU_DISP (0x600/0x800/0x1800/QCH 0x3004–0x3018), SYSREG_DISP (0x104/0x108) | eigener Code (Liste wie Android `disp_save`), erst nach Lese-Test (6.2) |
| DPU_DMA DYNAMIC_GATING_EN, GLB_CGEN (Android `dpu_save`) | eigener Code bzw. DPP-Init |
| DECON/DSC/DPP/DSIM-Register | eigene Init aus 5b/5c, ergänzt um die 5c-Kandidaten (Spec 5c 3.4), die nur ein Domänen-Aus löscht |
| **S2MPU DPU0–2** | **offen** – EL3 beim SMC oder eigener Code (freigeben/abschalten); erst nach Lese-Test (6.2) |
| SysMMU DPU0–2 | vermutlich Bypass nach Reset; prüfen |

### 6.2 Vorab-Messungen (vor der Spec 5d.2, je mit Ankündigung im Logbuch)

1. **CMU_DISP** einzeln lesen, nur die vorhandenen Register, je Register `fsync`; zuerst `CONTROLLER_OPTION` 0x800.
2. **S2MPU DPU0** einzeln lesen (Version, CTRL0, CFG, Ausschnitt der L1-Attribute), Hänger-Risiko wie SysMMU → letzte Zeile zeigt den Schuldigen.
3. Einmaliges **DPU/DISP-Aus/An von Hand** im Zustand „Display aus“ (Testschalter im Treiber oder debugfs), danach Register-Dumps gegen 5c-Init: Was ist weg, was stellt EL3 her, liest der DMA?

### 6.3 Aufbau (vorläufig)

DT: `pd_disp`/`pd_dpu` (DPU Kind von DISP), `power-domains` an DECON, DPP, DSIM, `cmu_dpu`, `sysreg_dpu`; `gs101-drm` mit Runtime-PM (`pm_runtime_get_sync` vor der Init bei „an“, `put` nach dem Stopp bei „aus“); Wiederherstellung CMU_DISP/S2MPU als Ablauf-Daten im bestehenden `gs101_seq`-Format mit KUnit. Notschalter `gs101_drm.pd_keep=1` = Domäne bleibt an (Verhalten 5c).

## 7. Dokumentation

Logbuch je Geräteversuch; Ledger `docs/phase5/2026-10-13-phase5d-ledger.md`; nach 5d.1 CLAUDE.md (Status, Fakten: Domänen, Notschalter) und Roadmap (5d.1/5d.2, ggf. neue Zeilen für GPU-Domänen, AOC/EH/HSI1).
