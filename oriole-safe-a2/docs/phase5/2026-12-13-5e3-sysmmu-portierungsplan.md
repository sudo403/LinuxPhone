# 5e.3 – SysMMU der Anzeige (DPU) wie Android – Portierungsplan

Stand 2026-12-13, nur aus dem Quelltext und den vorhandenen Messprotokollen erarbeitet (kein Gerätezugriff, nichts gebaut).
Kernel-Bezug: `linux-k4`, Zweig `haupt-r193`, HEAD `59664c0b1`.

Kennzeichnung: **[B]** = aus dem Quelltext/Protokoll belegt (Datei:Zeile), **[V]** = Vermutung/Schluss, am Gerät zu prüfen.

Pfade: `A/` = `quellen/soc/gs/`, `D/` = `quellen/devices-gs101/dts/`, `P/` = `quellen/display/samsung/`, `K/` = `linux-k4/`.

## 0. Kurzfassung

- **Anlass:** `gs101-dpp 1c0b0000.dpp: swiotlb buffer is full (sz: 2097152 bytes)` beim App-Start. phoc will einen Client-Puffer (panfrost/shmem, verstreut, oberhalb 4 GiB) direkt auf die Ebene legen; der Import bildet ihn gegen den DPP mit 32-Bit-Maske ab (`K/drivers/gpu/drm/gs101/gs101_dpp.c:359, 409`), ohne IOMMU geht das nur über den Bounce-Puffer und scheitert. Android gibt dieselben Puffer über die DPU-SysMMU direkt aus.
- **Empfehlung: Option B** – Androids `samsung-iommu` (v8) als eigenen Treiber portieren, Hardware-Teil unverändert, Anbindung an den IOMMU-Kern nach dem Muster von Mainline-`exynos-iommu` neu (Androids Treiber ist gegen die 6.1-Schnittstelle geschrieben). Begründung in Abschnitt 4.
- **Kein Secure-Teil nötig.** Den nichtsicheren Registersatz programmiert Android direkt aus EL1; SMC gibt es nur zum Lesen sicherer Fehlerinfos bei geschützten Inhalten (TZMP). Die S2MPU der DPU steht laut Messung auf „aus“ (CTRL0 = 0), auch nach Domäne aus/an. `secure_base` und der Secure-IRQ werden nicht benutzt.
- **Kern des Risikos** ist ein einziger Augenblick: das erste Einschalten der Übersetzung, während der DMA noch das Bootloader-Bild bei physisch 0xFAC00000 liest. Lösung: dieser Bereich wird vor dem Einschalten 1:1 abgebildet (reservierter Bereich `IOMMU_RESV_DIRECT`, Androids Gegenstück `samsung,iommu-identity-map`).
- **Nach jedem Domänen-An** programmiert `samsung_sysmmu_runtime_resume` die SysMMU vollständig neu (CFG, TLB, Tabellenbasis, CTRL); gesichert werden muss nichts. Der Gerätelink DECON → SysMMU sorgt für die Reihenfolge. Das passt ohne Umbau zur vorhandenen Hibernation und zu deep.
- **9 Schritte (0–8).** Bis einschließlich Schritt 4 wird kein Register der SysMMU geschrieben; Schritt 1 liest gezielt vier Register. Erst Schritt 5 schaltet die Übersetzung ein, hinter einem Schalter, dessen Vorgabe bis zum Abschluss „Durchlass“ bleibt.
- **Umfang:** etwa 1900–2200 Zeilen (Treiber ~1350, KUnit ~250, DT ~60, gs101-drm ~120, Doku/Skripte Rest).

## 1. Hardware und Gerätebaum

### 1.1 Welche SysMMUs gehören zur DPU

[B] `D/gs101-sysmmu.dtsi:185–247`:

| Knoten | Register | Secure-Basis | IRQ NS / S / S2 (SPI) | Ports | TLB-Einträge im DT |
|---|---|---|---|---|---|
| `sysmmu_dpu0` | 0x1C100000 (64 KiB) | 0x1C130000 | 370 / 371 / 372 | „DPU L0/L1“ | 5, nur lesend |
| `sysmmu_dpu1` | 0x1C110000 | 0x1C140000 | 373 / 374 / 375 | „DPU L2/L3“ | 5, nur lesend |
| `sysmmu_dpu2` | 0x1C120000 | 0x1C150000 | 376 / 377 / 378 | „DPU L4/L5/W“ | 9 (5 lesend, 4 schreibend = Writeback) |

- [B] IRQ-Nummern: `A/include/dt-bindings/interrupt-controller/gs101.h:387–395`. Der dritte IRQ je Block (`…_S2_DPU`) gehört der S2MPU (`D/gs101-s2mpu.dtsi:83–102`, 0x1C160000/0x1C170000/0x1C180000).
- [B] Allen gemeinsam: `compatible = "samsung,sysmmu-v8"`, `qos = <15>`, `sysmmu,secure-irq`, `power-domains = <&pd_dpu>`, `sysmmu,default_tlb = TLB_CFG(BL16, PREFETCH_PREDICTION)`, `panic-action = <GO_S2D_ID>`, **kein** `sysmmu,async-fault` (also Stall-Modus), kein Takt.
- [B] Zuordnung Ebene → Port: `D/gs101-drm-dpu.dtsi` – `drmdpp0/1` `port = <0>`, `drmdpp2/3` `port = <1>`, `drmdpp4/5` und Writeback `port = <2>`. Unser Treiber nutzt nur L0 (`dpp0`, 0x1C0B0000), also läuft aller Verkehr über `sysmmu_dpu0`.
- [B] Kunde ist der DECON, nicht der DPP: `drmdecon0` trägt `iommus = <&sysmmu_dpu0>, <&sysmmu_dpu1>, <&sysmmu_dpu2>`, `samsung,iommu-group = <&iommu_group_dpu>`, `samsung,tzmp` (`D/gs101-drm-dpu.dtsi`, Knoten `drmdecon0`); die DPP-Knoten haben kein `iommus`.
- [B] Takte: Die Gates `gout_dpu_sysmmu_dpud{0,1,2}_clk_s1/_s2` gibt es in `K/drivers/clk/samsung/clk-gs101.c:2175–2197`; CMU_DPU läuft im Auto-Gating (`auto_clock_gate = true`, `:2216`), die Q-Kanal-Register `QCH_CON_SYSMMU_DPUD*_QCH_S1/S2` (CMU_DPU 0x3050–0x3064) sichert `exynos-pd` schon heute über das Aus (`K/drivers/pmdomain/samsung/exynos-pd-gs101-cal.h:87–92`, Android `flexpmu_cal_local_gs101.h:712–717`). Der SysMMU-Knoten braucht wie bei Android keinen Takt.

### 1.2 Secure-Teil, TZ, S2MPU

- [B] Der nichtsichere Registersatz wird aus EL1 direkt beschrieben: `A/drivers/iommu/samsung-iommu.c:182–233` (`__sysmmu_init_config`, `__sysmmu_enable_vid`, `__sysmmu_enable`) – reine `readl/writel` auf `sfrbase`.
- [B] `secure_base` wird nie per MMIO angefasst, nur als Adresse an zwei SMCs gereicht: `SMC_DRM_SEC_SMMU_INFO` 0x820020D0 (Lesen) und `SMC_DRM_SEC_SYSMMU_INT_CLEAR` 0x820020D7 (`A/drivers/iommu/samsung-iommu-fault.c:47–78`), und nur im Fehlerpfad des Secure-IRQ. Ohne `CONFIG_EXYNOS_CONTENT_PATH_PROTECTION` sind beide Attrappen (`:80–90`).
- [B] pKVM-Kopplung (`pkvm_s2mpu_of_link`, `samsung-iommu.c:1542–1548`) nur mit `CONFIG_PKVM_S2MPU`. Wir starten ohne pKVM (`kvm-arm.mode=nvhe`, Spec 5d Abschnitt 2.4).
- [B] S2MPU DPU0–2 am Gerät gemessen: Version 1.1, `CTRL0 = 0` (aus), `CTRL1 = 3`, `CFG = 0` – im Bootloader-Stand **und** nach eigenem DPU/DISP-Aus/An (`docs/superpowers/specs/2026-10-13-pixel6-phase5d2-anzeige-stromlos-design.md` Abschnitt 2, Protokolle `docs/phase5/2026-10-13-vorab-5d2/reg-probe-*.log`). Stufe 2 lässt also alles durch.
- [B] TZPC: den SMC `0x82000410` mit DTZPC_DPU + 0x204 setzt `exynos-pd` schon bei jedem Aus/An (`samsung,dtzpc = <&dtzpc_dpu>`, `K/arch/arm64/boot/dts/exynos/google/gs101.dtsi:2463–2472`); danach sind die DPU-Register aus EL1 erreichbar („kein SError: EL3 stellt die Zugriffsrechte her“, Spec 5d.2).
- **Schluss:** kein Secure-Teil nötig. Bewusste Abweichungen von Android: Secure-IRQ wird nicht angefordert, `samsung,tzmp` entfällt (keine geschützten Inhalte), S2MPU bleibt unverwaltet.
- [V] Offen bleibt nur, ob die S2MPU auch nach echtem deep (BL2-Warmstart) auf `CTRL0 = 0` steht – bisher nur für Domäne aus/an gemessen (Abschnitt 8, Frage 5).

### 1.3 Zustand, den der Bootloader hinterlässt

- [B] Der DMA liest das Bootbild physisch: `RDMA_BASEADDR_Y8 = 0xFAC00000` (Spec 5a Zeile 53) – die SysMMU ist nicht eingeschaltet (Durchlass).
- [B] Für die baugleiche SysMMU der Kamera gemessen: `SYSMMU_CSIS0 MMU_CTRL = 0x24` (Bit 0 = aus), auch nach Aus/An von `pd_csis` (`docs/kamera/2026-10-20-isp-spike-inventar.md:60`). [V] Die DPU-SysMMUs stehen genauso (Reset-Wert, Durchlass nach jedem Domänen-An).
- [B] Der alte Hänger: `scripts/dpu-regdump.py` las per `/dev/mem` bei `SYSMMU_DPU0` die Bereiche 0x000–0x040, 0x870–0x878, 0x8000–0x8010 am Stück; das Gerät hing, bevor eine Zeile gesichert war (`logbuch.md:221`, Skriptstand `449ee22e`). Welches Register schuld war, ist unbekannt. [V] Naheliegend sind die Lücken zwischen 0x010 und 0x034 (Android liest dort nichts) oder 0x8000 ff. bei einer SysMMU ohne VM-Registersatz; bei CMU_DISP war die Ursache nachweislich das Lesen nicht vorhandener Adressen. Der CSIS-Treiber liest `MMU_CTRL` (0x000) und `MMU_INT_STATUS` (0x060) seit K.3 ohne Hänger (`K/drivers/media/platform/samsung/gs101-csis/gs101_csis_dma.c:86`).
- Regel für den Port: nur Register lesen, die Androids Treiber im selben Zustand auch liest, immer über den Treiber bei eingeschalteter Domäne, nie per `/dev/mem`, nie `secure_base`, nie S2MPU +0x68/+0x100.

### 1.4 Registerunterschiede Mainline v7 ↔ Android v8

[B] `K/drivers/iommu/exynos-iommu.c` gegen `A/drivers/iommu/samsung-iommu.{c,h}`, `samsung-iommu-fault.c`.

| Register / Thema | Mainline `exynos-iommu` (v7) | Android `samsung-iommu` (v8) |
|---|---|---|
| `MMU_CTRL` 0x000 | schreibt Festwerte: `CTRL_ENABLE` 0x5, `CTRL_BLOCK` 0x7, `CTRL_DISABLE` 0 (`:131–133`, `:648–661`) | liest und ändert nur Bits: Block = `\| BIT(1)`, An = `\| BIT(0)`; übrige Bits (Reset 0x24) bleiben (`samsung-iommu.c:218–233`) |
| Abschalten | `CTRL = 0`, `CFG = 0` (`:605–618`) = Durchlass | Bit 0 löschen **und Block setzen** (`:144–154`) = Verkehr steht; bei `no_block_mode` nur TLB leeren |
| `MMU_CFG` 0x004 | überschreibt: `QOS(15) \| FLPDCACHE (Bit 20) \| ACGEN (Bit 24) \| EAP (Bit 2)` (`:620–634`) | ändert nur QoS: Bits 7–10 + Übersteuerung Bit 11 aus DT `qos` (`:182–200`); EAP nie |
| `MMU_STATUS` 0x008 | wartet nach Block auf Bit 0 (`sysmmu_block`) | wird nicht gelesen |
| `MMU_VERSION` 0x034 | Major/Minor aus Bits 28–31/21–27 | dieselben Bits, zusätzlich Revision Bits 17–20 (`samsung-iommu.h:203–206`) |
| `CAPA0` 0x870 / `CAPA1` 0x874 | `CAPA0` Bit 11 → `CAPA1` Bit 14 (VCR) | liest nur `CAPA1`: VCR Bit 14, **kein Blockmodus Bit 15**, **TLB-Anzahl Bits 4–11** (`:88–119`, `:1368–1384`) |
| Tabellenbasis | 0x00C bzw. 0x800C, Wert `pgd >> 12` | gleich; je VID + 0x1000 |
| TLB leeren | alles 0x010/0x8010; Einzelseite 0x014/0x8014; Bereich 0x018/0x020/0x024 (+0x8000) | alles und Bereich gleich; Einzelseite wird nie benutzt |
| `CTRL_VM` 0x8000 | An + Stall immer (`:636–646`) | An; Stall nur ohne `sysmmu,async-fault` (`:202–216`); bis 8 VIDs |
| Interrupt | Status 0x060, Löschen 0x064 | gleich |
| Fehleradresse/-info | 0x070/0x078 bzw. 0x1000/0x1004 | gleich; je VID + 0x10 |
| **TLB-Konfiguration** `TLB_CFG(n)` 0x2004 + n·0x20, `TLB_MATCH_CFG(n)` 0x2008 + …, `TLB_MATCH_ID(n)` 0x2014 + … | fehlt | aus DT `sysmmu,default_tlb` / `sysmmu,tlb_property` (`:27–29`, `:156–180`) |
| `S2PF_ENABLE` 0x7000 | fehlt | nur bei `sysmmu,no-s2pf` (DPU: nein) |
| TLB/SBB auslesen 0x8000… bzw. 0x3000… | fehlt | nur im Fehler-Dump (`samsung-iommu-fault.c`) |
| Seitentabelle Stufe 1 | 4096 Einträge (16 KiB), leere Einträge zeigen auf eine Null-Tabelle (`ZERO_LV2LINK`) | 65536 Einträge (256 KiB), leere Einträge = 0 (`samsung-iommu.h:143`) |
| PTE-Bits | Schutzbits Stufe 1 Bits 4–5, Stufe 2 Bits 2–3 (`:71–94`), wirksam durch `CFG_EAP` | keine Schutzbits; bei `IOMMU_CACHE` „shareable“ Stufe 1 Bit 6, Stufe 2 Bit 4 (`samsung-iommu.c:21–22`) |
| Seitengrößen, Adressschiebung | 4 K / 64 K / 1 M, `>> 4` | gleich |
| Takte | Pflicht (`sysmmu` oder `aclk`+`pclk`, sonst `-ENOSYS`, `:751–765`) | keiner nötig |
| Kunden | ein Master je SysMMU, mehrere SysMMUs je Master | Gruppen, mehrere Geräte, mehrere SysMMUs |
| Systemschlaf | `pm_runtime_force_suspend` in der normalen Phase | späte Phase, nur wenn nicht schon Runtime-suspendiert, `must_resume` (`:1670–1692`) |
| Fehler | `report_iommu_fault`, sonst Panik | Meldung an den Kunden, Dump, dann `panic-action` |

Die Registeradressen decken sich fast; die Abweichungen liegen in **dem, was geschrieben wird** (CTRL/CFG als Festwert gegen Bit-Änderung, EAP und Schutzbits, Abschalten = Durchlass gegen Block) und in den fehlenden TLB-Eigenschaften.

## 2. Androids Treiber `samsung-iommu`

### 2.1 Aufbau

[B] Dateien in `A/drivers/iommu/`: `samsung-iommu.c` (1712 Zeilen), `samsung-iommu-fault.c` (600), `samsung-iommu.h` (228), `samsung-iommu-group.c` (51), `iovad-best-fit-algo.c` (146), `samsung-secure-iova.c` (87). Die `-v9`- und `exynos-pcie-iommu`-Dateien gehören zu anderen SoCs bzw. zu PCIe.

| Teil | Stelle [B] | für die DPU nötig? |
|---|---|---|
| Hardware erkennen (`sysmmu_get_hw_info`) | `samsung-iommu.c:1368–1384` | ja |
| DT lesen (QoS, TLB-Eigenschaften, async, `panic-action`) | `:1386–1503` | ja, ohne Secure-IRQ |
| An/Aus-Folgen (`__sysmmu_enable/_disable/_init_config/_set_tlb/_enable_vid`) | `:121–233` | ja, unverändert |
| Seitentabelle (zwei Stufen, 1 M / 64 K / 4 K, Zähler je Stufe-2-Tabelle) | `:528–827`, `samsung-iommu.h:120–190` | ja, unverändert |
| TLB-Pflege (`flush_iotlb_all`, `iotlb_sync`, `iotlb_sync_map`) | `:829–900` | ja |
| Anbindung an den IOMMU-Kern (`domain_alloc`, `attach/detach_dev`, `probe_device`, `device_group`, `of_xlate`) | `:251–526`, `:926–1106` | ja, aber neu gegen 7.3 |
| Reservierte Bereiche (`samsung,iommu-identity-map`, `samsung,iommu-reserved-map`) | `:1285–1338` | ja (Bootbild), über Mainline-Mittel |
| Runtime-PM und Systemschlaf | `:1642–1692` | ja, unverändert |
| Fehlerbehandlung und Dump | `samsung-iommu-fault.c` | ja, ohne Secure-Zweig |
| PASID/VID 1–7 (`set_dev_pasid`, `remove_dev_pasid`) | `:1108–1266` | nein (nur AoC/TPU) |
| `dma-window` | `:329–406` | nein (DPU hat keins) |
| Gruppenknoten `samsung,sysmmu-group` | `samsung-iommu-group.c` | nein – ein einziger Kunde (decon0) |
| Best-Fit-IOVA | `iovad-best-fit-algo.c` | **nein** – greift nur bei `iommu-best-fit-algo`/`lwis,…` (`:122–129`), im DT nur am LWIS-Knoten (`D/gs101-isp.dtsi:380`) |
| Secure-IOVA, pKVM-S2MPU | `samsung-secure-iova.c`, `:1542–1548` | nein |

### 2.2 Einschaltfolge (`__sysmmu_enable`, `:218–233`)

[B] In dieser Reihenfolge, unter `drvdata->lock`:
1. `MMU_CTRL` lesen; wenn Blockmodus vorhanden: `CTRL | BLOCK` schreiben.
2. `__sysmmu_init_config`: `MMU_CFG` lesen, QoS eintragen (DPU: 15 mit Übersteuerung), TLB-Eigenschaften schreiben (`TLB_CFG(0)` = Vorgabe, dann je DT-Eintrag `TLB_CFG`, `TLB_MATCH_CFG`, `TLB_MATCH_ID`), `MMU_CFG` schreiben.
3. Je VID mit Tabelle: Tabellenbasis `>> 12` schreiben, TLB ganz leeren, `CTRL_VM` mit Stall-Bit und An-Bit.
4. `MMU_CTRL` = gelesener Wert `| ENABLE` (der Block fällt damit wieder weg).

Abschalten (`:144–154`): An-Bit löschen und Block setzen. **Folge für uns:** ein nach Android „abgeschalteter“ Block lässt nichts durch. Der heutige Durchlass ist der Reset-Zustand, kein Zustand, den Androids Treiber herstellt (wichtig für den Notschalter, Abschnitt 6).

### 2.3 Kopplung an Energiedomäne und Kunden

- [B] `probe_device` legt je SysMMU einen Gerätelink Kunde → SysMMU mit `DL_FLAG_STATELESS | DL_FLAG_PM_RUNTIME` an (`:948–962`). Runtime-Resume des DECON weckt also zuerst die drei SysMMUs, deren Domäne (`power-domains = <&pd_dpu>`) genpd vorher einschaltet.
- [B] `samsung_sysmmu_runtime_resume` (`:1656–1668`): `rpm_resume = true`; ist ein Kunde angebunden (`attached_count[0] > 0`), läuft die ganze Einschaltfolge aus 2.2 mit den im Treiber gemerkten Werten. **Das ist die Neu-Programmierung nach jedem Wiedereinschalten von `pd_dpu`**; SysMMU-Register werden nirgends gesichert.
- [B] `samsung_sysmmu_runtime_suspend` (`:1642–1654`): `rpm_resume = false`, Abschaltfolge. Solange `rpm_resume` falsch ist, fassen `flush_iotlb_all`/`iotlb_sync` die Hardware nicht an (`:844`, `:895`) – Abbilden und Lösen bei ausgeschalteter Domäne ändern nur die Tabelle im RAM, das nächste Resume leert den TLB ohnehin.
- [B] `attach_dev` schreibt nur, wenn die SysMMU gerade läuft (`pm_runtime_active`, `:467–468`); sonst merkt es sich die Tabelle.
- [B] Systemschlaf (`:1670–1692`): späte Phase; ist das Gerät schon Runtime-suspendiert, geschieht nichts, sonst `must_resume` und dieselben Rückrufe.
- [B] Probe liest `VERSION` und `CAPA1` ohne Runtime-PM-Referenz (`:1584`) – Android verlässt sich darauf, dass die Domäne beim Start an ist. Bei uns schaltet der Plattformbus die Domäne für die Dauer des Probes ein; der Port nimmt zusätzlich ausdrücklich eine Referenz.

### 2.4 IOVA-Verwaltung und Puffer

- [B] Android nutzt für die DPU die gewöhnliche DMA-Domäne des Kerns (`IOMMU_DOMAIN_DMA`, `:255–257`) mit dem Standard-IOVA-Allokator. Der DECON setzt die 32-Bit-Maske (`P/exynos_drm_decon.c:2207`), die IOVA liegen also unter 4 GiB – passend zum 32-Bit-Register `RDMA_BASEADDR`.
- [B] Puffer: jeder GEM ist ein importierter dma-buf, abgebildet gegen `priv->iommu_client` = DECON (`P/exynos_drm_decon.c:1606`, `P/exynos_drm_gem.c:202`); die Geräteadresse ist `sg_dma_address(sgt->sgl)` (`P/exynos_drm_gem.c:58`), d. h. Android verlässt sich darauf, dass der Kern den ganzen Puffer als **einen** zusammenhängenden IOVA-Bereich abbildet. Dumb-Puffer kommen aus dem System-Heap und werden genauso importiert (`:120–165`).
- [B] Die DPP rechnet nur `dma_addr + Offset` (`P/exynos_drm_fb.c:205–217`, `P/exynos_drm_dpp.c:430–463`).

### 2.5 Fehlerbehandlung

- [B] `samsung_sysmmu_irq` (`samsung-iommu-fault.c:476–500`) meldet und gibt den Dump aus; der Thread (`:527–600`) hält die SysMMU per `pm_runtime_get_sync` wach, meldet den Fehler an die Kunden der Gruppe und führt – wenn keiner `-EAGAIN` liefert – `panic-action` aus (DPU: `GO_S2D_ID`).
- [B] Der Kunde DECON registriert `dpu_sysmmu_fault_handler` (`P/exynos_drm_decon.c:1521–1534`, `:1608`): nur Ereignisprotokoll und `decon_dump_all`, Rückgabe 0 – also folgt bei Android auf jeden DPU-Seitenfehler die Panik-Politik.
- Im Stall-Modus steht der DMA, bis der Interrupt gelöscht ist; ein nicht behandelter Fehler heißt eingefrorenes Bild.

### 2.6 Wie Android das Bootbild übergibt

- [B] Der Mechanismus `fb_handover` (`memory-region` am DECON, `P/exynos_drm_fb.c:476–546`) ist auf gs101 nicht verdrahtet: kein `memory-region` an `drmdecon0` in `D/`, und in den ABL/BL2-Dekompilaten (`quellen/abl-rea/`) keine Fundstelle für `memory-region`, `sysmmu` oder die SysMMU-Adressen. Der DECON startet im Zustand `DECON_STATE_INIT` (`P/exynos_drm_decon.c:2246`).
- [B] Beim ersten Einschalten: `pm_runtime_get_sync` (weckt die SysMMUs → Übersetzung an, Tabelle leer), dann sofort `_decon_stop_locked(decon, true, …)` mit Reset, dann die eigene Init (`:1279–1289`).
- [B] Android kann sich das leisten, weil der Bootloader den Hardware-Trigger maskiert hinterlässt (`0x3070`, CLAUDE.md „Anzeige-Hardware“) – der DMA liest in dem Augenblick nichts.
- **Bei uns anders:** der Initramfs-Haken `00-enable-fb.sh` stellt auf Dauerübertragung (0x3061), und gs101-drm übernimmt den laufenden Zustand („übernommen“) bis zum ersten eigenen Commit. Der DMA liest also 0xFAC00000, während die SysMMU eingeschaltet würde → Seitenfehler im Stall-Modus. Deshalb die 1:1-Abbildung (Abschnitt 5.2) – eine begründete Abweichung, die aus unserer eigenen früheren Abweichung (Bootbild weiter anzeigen) folgt.

## 3. Ist-Zustand im Port

| Thema | Stelle [B] | Stand |
|---|---|---|
| SysMMU-/S2MPU-Knoten | `K/arch/arm64/boot/dts/exynos/google/gs101.dtsi` | keine; nur die CSIS liest ihre SysMMU zur Diagnose mit (`gs101-oriole-camera.dtsi:204`) |
| DMA-Gerät der DRM-Karte | `gs101_dpp.c:359` `drm_dev_set_dma_dev(drm, dpp)`; `:409` 32-Bit-Maske | DPP, ohne IOMMU, Puffer aus CMA (`cma=128M` bei 0xf0800000) |
| GEM | `gs101_drm_drv.c:201–211` `DRM_GEM_DMA_DRIVER_OPS`, `DRM_FBDEV_DMA_DRIVER_OPS` | DMA-Helfer; Import verlangt einen zusammenhängenden Geräteadressbereich |
| Adressprüfung | `gs101_dpp.c:184–189`, `:206–212` | Puffer muss unter 4 GiB liegen; bleibt mit IOVA richtig |
| Energiedomänen | `gs101_drm.h:35–41`, `gs101_drm_drv.c:60–135` | DECON, DPP, DSIM halten je eine Runtime-PM-Referenz; Probe setzt „aktiv“ ohne Resume-Rückruf (`pm_runtime_set_active`, `:80`) |
| Hibernation | `gs101_hiber.c`, `gs101_decon.c:368–420` | DECON und DPP geben ihre Referenzen ab, genpd schaltet DPU/DISP aus; beim An schreibt der genpd-Melder CMU_DISP zurück |
| Systemschlaf | `gs101_decon.c:718–795`, `gs101_dpp.c:320–343` | späte Phase, `pm_runtime_force_suspend/_resume` |
| Mainline-IOMMU | `CONFIG_EXYNOS_IOMMU=y`, `CONFIG_IOMMU_DMA=y`, `CONFIG_IOMMU_DEFAULT_DMA_STRICT=y` (Paket-Config) | gebaut, ohne Geräte |
| Bootbild | `gs101-pixel-common.dtsi:124–129`, `gs101-oriole.dts:61–65` | `cont_splash_mem` 0xFAC00000, 1080·2400·4 Byte, `no-map` |

Wichtig für die Reihenfolge: `pm_runtime_set_active()` holt die Lieferanten eines Geräts (`rpm_get_suppliers`). Hängt der DECON per Gerätelink an den SysMMUs, laufen deren Resume-Rückrufe also **im DECON-Probe** – dort wird die Übersetzung zum ersten Mal eingeschaltet, bei laufendem Bootbild.

## 4. Option A gegen Option B

**Option A – Mainline `exynos-iommu` um v8 erweitern.** Vorteil: die Anbindung an den IOMMU-Kern von 7.3 steht (`domain_alloc_paging`, Identitätsdomäne, `iommu_dma_get_resv_regions`), der VM-Registersatz ist da. Nötig wären aber: CTRL und CFG als Bit-Änderung statt Festwert, EAP und Schutzbits weg, „shareable“-Bits, TLB-Eigenschaften aus dem DT, QoS aus dem DT, `no_block_mode`, Stall/Async, Abschalten mit Block, Betrieb ohne Takt, späte Schlafphase, Fehler-Dump. Das sind fast alle Stellen, an denen der Treiber Hardware anfasst – am Ende stünde in jeder Hardware-Funktion ein v8-Zweig, und geprüft wäre der v7-Pfad auf gs101 trotzdem nicht (Mainline-v7 wurde für Exynos850 geschrieben; der sysmmu-v8-RFC wurde abgelehnt, `docs/kamera/2026-10-20-isp-spike-inventar.md:52`).

**Option B – Androids `samsung-iommu` portieren.** Der Hardware-Teil (Abschnitt 2.1, Zeilen „unverändert“) wird wörtlich übernommen, die DT-Eigenschaften gelten 1:1, das Verhalten bei Domäne aus/an ist das von Android erprobte. Neu zu schreiben ist die Kern-Anbindung, weil Androids Fassung die 6.1-Schnittstelle nutzt (`domain_alloc(type)`, `detach_dev`, `iommu_register_device_fault_handler`, `struct iommu_fault_event`); Vorlage dafür ist `exynos-iommu.c` aus demselben Baum.

**Empfehlung: B.** Gründe:
1. Projektregel „wie Android, Android-Teile als Ganzes übernehmen“ – die Schreibfolgen auf die Hardware sind genau der Teil, bei dem Abweichen Hänger kostet.
2. Die Unterschiede zwischen A und Android liegen in den geschriebenen Werten (Tabelle 1.4), nicht in den Adressen; A wäre eine Versuchsreihe darüber, welche Mainline-Werte v8 verträgt.
3. Der neu zu schreibende Teil (Kern-Anbindung) ist bei B hardwarefern und ohne Gerät prüfbar; bei A wäre der neu zu schreibende Teil hardwarenah.
4. Nichts geht upstream, ein gemeinsamer Treiber mit Exynos850 bringt uns nichts.
5. Spätere Nutzer (ISP, MFC, G2D, AoC) haben dieselben DT-Eigenschaften und brauchen teils PASID und `dma-window` – das lässt sich bei B aus Androids Quelle nachziehen.

`CONFIG_EXYNOS_IOMMU` bleibt gebaut, bindet aber an nichts (`samsung,exynos-sysmmu` kommt in unserem DT nicht vor).

## 5. Entwurf des Ports

### 5.1 Treiber `K/drivers/iommu/samsung-iommu.c` (+ `samsung-iommu-fault.c`, `samsung-iommu.h`)

- `compatible = "samsung,sysmmu-v8"`, DT-Eigenschaften wie Android (`qos`, `sysmmu,default_tlb`, `sysmmu,tlb_property`, `sysmmu,async-fault`, `sysmmu,no-s2pf`, `port-name`); Bindungskopf `dt-bindings/soc/samsung,sysmmu-v8.h` aus `A/include/` übernehmen.
- Unverändert aus Android: Registersätze (`sysmmu_reg_set`), An/Aus-Folgen, TLB-Eigenschaften, Seitentabellen-Code samt 65536 Einträgen in Stufe 1 (256 KiB je Domäne; so belassen – die IOVA ist 32 Bit, aber die Tabellengröße ist Teil dessen, was die Hardware erwartet), TLB-Pflege, Runtime-PM- und Schlaf-Rückrufe, Fehler-Dump ohne Secure-Zweig.
- Neu gegen 7.3 (Muster `exynos-iommu.c:893–1490`): `domain_alloc_paging`, `attach_dev` mit Vorgänger-Domäne, statische Identitätsdomäne, `release_domain`, `probe_device`/`release_device` mit Gerätelinks, `of_xlate` (mehrere SysMMUs je Kunde wie Android), `device_group = generic_single_device_group`, `get_resv_regions = iommu_dma_get_resv_regions`, `map_pages`/`unmap_pages`.
- Cache der Seitentabellen: Android spült über ein Attrappen-Gerät (`pgtable_flush`, `:240–244`); im Port wie Mainline über `dma_map_single`/`dma_sync_single_for_device` gegen das erste SysMMU-Gerät – dieselbe Wirkung.
- **Identitätsdomäne = Hardware nicht anfassen.** Anbinden an die Identitätsdomäne schreibt nichts, Resume schreibt nichts: die SysMMU bleibt im Reset-Durchlass wie heute. Das ist der Notschalter und zugleich der Zustand der Schritte 2–4. (Androids „Abschalten“ mit Block wird nur beim Lösen einer Übersetzungsdomäne benutzt.)
- Schalter `samsung_iommu.durchlass` (Modulparameter, lesbar; Vorgabe bis Schritt 8 = 1): bei 1 liefert `def_domain_type` `IOMMU_DOMAIN_IDENTITY`. Gleichwertig von der Kernel-Zeile: `iommu.passthrough=1`.
- Secure-IRQ nicht anfordern, `secure_base` nicht lesen (Abweichung, 1.2).
- Fehler: wie Android melden und Dump ausgeben; statt `panic-action` Vorgabe „Interrupt löschen, weiterlaufen, zählen“ mit Schalter `samsung_iommu.fehler_panik` (Abweichung: wir haben kein Scan-to-DRAM; eine Panik nimmt nur das Protokoll weg). Dem Kunden wird der Fehler über `report_iommu_fault` gemeldet; gs101-drm hängt dort einen Handler ein, der wie `dpu_sysmmu_fault_handler` den DECON-/DPP-Zustand ausgibt.
- debugfs (root) `samsung-iommu/<Gerät>`: Version, VCR, Blockmodus, TLB-Anzahl, Zustand (Durchlass/an/aus), Zähler Resume/Suspend/Fehler, zuletzt geschriebene CTRL/CFG. Registerwerte nur aus dem Treiber gemerkt bzw. gelesen, wenn die SysMMU Runtime-aktiv ist – sonst „Domäne aus“.
- KUnit (ohne Hardware, Registermodell wie `gs101_seq`): PTE-Bildung für 1 M / 64 K / 4 K, Zähler der Stufe-2-Tabellen, `unmap_pages` über Abschnittsgrenzen, Schreibfolge von `__sysmmu_enable` gegen die Reihenfolge aus 2.2, Auswertung der TLB-Eigenschaften der drei DPU-Knoten.

### 5.2 Gerätebaum

- `sysmmu_dpu0…2` nach `gs101.dtsi` (Adressen, IRQ 370/373/376, `power-domains = <&pd_dpu>`, `#iommu-cells = <0>`, TLB-Eigenschaften und `qos` wörtlich aus `D/gs101-sysmmu.dtsi:185–247`), ohne Secure-IRQ und `secure_base`.
- `decon0`: `iommus = <&sysmmu_dpu0>, <&sysmmu_dpu1>, <&sysmmu_dpu2>;` wie Android.
- Bootbild: `cont_splash_mem` bekommt `iommu-addresses = <&decon0 0x0 0xfac00000 0x0 Größe>;`, `decon0` bekommt `memory-region = <&cont_splash_mem>;`. Der Kern macht daraus einen `IOMMU_RESV_DIRECT`-Bereich und bildet ihn beim Anlegen der Vorgabe-Domäne 1:1 ab – **bevor** ein Gerät angebunden und die Hardware eingeschaltet wird. (Androids Gegenstück wäre `samsung,iommu-identity-map`; der Mainline-Weg leistet dasselbe ohne eigenen Code.) Der Bereich bleibt dauerhaft für die IOVA-Vergabe gesperrt (10 MiB von 4 GiB).
- Notschalter im DT: `status = "disabled"` an den drei SysMMU-Knoten – der Kern behandelt den Kunden dann wie ohne IOMMU.

### 5.3 gs101-drm

- DMA-Gerät der Karte wird der DECON (`drm_dev_set_dma_dev(drm, decon)`), wie Androids `priv->iommu_client`; 32-Bit-Maske und `dma_set_max_seg_size(dev, UINT_MAX)` am DECON. Ohne IOMMU verhält sich das wie heute am DPP (CMA).
- GEM bleibt bei den DMA-Helfern: Mit IOMMU liefert `dma_alloc_wc` Seiten von überall und eine IOVA; der Import (`drm_gem_dma_prime_import_sg_table`) verlangt einen zusammenhängenden Geräteadressbereich, und genau das liefert die DMA-Domäne (ein IOVA-Bereich je Abbildung) – dieselbe Annahme wie Androids `sg_dma_address(sgt->sgl)`. [V] Am Gerät in Schritt 7 zu belegen.
- `gs101_dpp_check_addr` und das Schreiben von `RDMA_BASEADDR_Y8` bleiben; die Adresse ist dann eine IOVA.
- Reihenfolge An/Aus: Der Gerätelink hängt am DECON. Der DMA der Ebene darf nur laufen, solange der DECON Runtime-aktiv ist. Laut `gs101_drm.h:35–41` halten DECON und DPP eigene Referenzen; im Code prüfen, dass (a) beim Einschalten der DECON vor dem ersten DPP-Start aktiv ist und (b) beim Ausschalten/Hibernation der DPP gestoppt ist, bevor der DECON seine Referenz abgibt. Wo das nicht hart gilt: Gerätelink DPP → DECON wie schon beim DSIM (`gs101_decon_device()`).
- Übergang „übernommen“: nichts zu tun – die 1:1-Abbildung trägt, bis der erste eigene Commit eine IOVA setzt.
- Fehler-Handler am DECON (5.1).
- Notschalter `gs101_drm.pd_keep=1` wirkt weiter: der DECON hält seine Referenz, die SysMMUs bleiben an.

### 5.4 Domäne aus/an, Display aus/an, Hibernation, deep

| Vorgang | Ablauf mit Port |
|---|---|
| Display aus / Hibernation | DPP und DECON stoppen, geben ihre Referenzen ab → DECON Runtime-suspendiert → Lieferanten: `sysmmu_runtime_suspend` (An-Bit weg, Block) → genpd schaltet DPU, dann DISP aus (TZPC-SMC, Sicherungsliste samt `QCH_CON_SYSMMU_*`) |
| Display an / Hibernation-Ende | DECON-Resume → zuerst Lieferanten: genpd schaltet DISP/DPU ein (Rückschreiben, CMU_DISP über den Melder), `sysmmu_runtime_resume` programmiert CFG, TLB, Tabellenbasis, CTRL neu → erst dann DECON-/DPP-Init |
| Abbilden/Lösen bei Domäne aus | nur Tabelle im RAM (`rpm_resume` falsch), kein Registerzugriff |
| s2idle / deep | Display ist aus, SysMMUs Runtime-suspendiert → späte Schlaf-Rückrufe tun nichts. Nach deep bleibt die Domäne dank Patch 0086 aus; das erste Display-an programmiert neu. Ein Zurücksetzen durch den BL2-Warmstart ist damit ohne Belang |
| Schlaf bei laufender Anzeige | DECON stoppt in seiner späten Phase, danach (Lieferant) schaltet die SysMMU ab; beim Aufwachen umgekehrt |

## 6. Umsetzungsplan

Allgemein: jeder Schritt ein eigener Kernel-Stand, Abnahme zuerst im RAM mit Rettungsmarke (`sudo touch /var/lib/oriole-testboot; sync`), Akkustand vorher prüfen, SSH zusätzlich über WLAN, passendes Kernelpaket nach dem Test zurückspielen, Logbuch-Eintrag. Geflasht wird frühestens nach Schritt 6, der erste Kaltstart danach im Beisein des Nutzers.

### Schritt 0 – Bestandsaufnahme am Gerät, ohne Kernel-Änderung

- **Tun:** Fehlerbild festhalten (App-Start, `journalctl -k | grep swiotlb`, Anzahl je Start); `pm_genpd_summary` (dpu/disp an bei Display an); `debugfs exynos-pd/dpu` bei Display an lesen → gesicherte Werte `QCH_CON_SYSMMU_DPUD0–2_QCH_S1/S2`; `clk_summary | grep sysmmu_dpu`; `/proc/interrupts` (370/373/376 frei); `gs101-drm/dpp` (BASEADDR = CMA-Adresse); `CmaFree` in `/proc/meminfo`; glmark2-Bezugswert (offene Sitzung, Display an).
- **Risiko:** keins (nur Dateien, die laut CLAUDE.md bei Display an sicher sind).
- **Ergebnis:** Bezugswerte für Schritt 7; Antwort, ob die Q-Kanäle der SysMMU-Takte freigegeben sind.

### Schritt 1 – SysMMU nur lesen

- **Änderung:** DT-Knoten `sysmmu_dpu0…2` (ohne Kunden). Treiber-Gerüst: Probe bildet nur ab, schreibt nichts, liest nichts. debugfs-Datei `lesen`: `echo version|capa1|ctrl|cfg` liest **ein** Register (0x034, 0x874, 0x000, 0x004) unter `pm_runtime_resume_and_get` und meldet es im Kernel-Protokoll. Kein IRQ, keine Anmeldung beim IOMMU-Kern.
- **Risiko:** Hänger beim Lesen wie am 2026-10-13. Gemildert: nur Register, die Android beim Probe bzw. Einschalten liest; eines je Befehl; der Befehl wird vorher auf dem Rechner protokolliert, damit das schuldige Register feststeht; Hardware-Watchdog (60 s) und Rettungsmarke holen das Handy zurück.
- **Abnahme (RAM, Display an):** je SysMMU in der Reihenfolge `version` → `capa1` → `ctrl` → `cfg`, zuerst nur `dpu0`. Erwartet: Version 8.x, `ctrl` = 0x24 [V], `capa1` liefert VCR, Blockmodus, TLB-Anzahl (≥ 6 bei dpu0/1, ≥ 10 bei dpu2, sonst verwirft Android DT-Einträge). Danach Display aus/an und `ctrl` erneut (Reset-Durchlass nach Domäne an?). Bei Display aus muss `lesen` die Domäne selbst einschalten und danach wieder freigeben (`dpu off-0`).
- **Notschalter:** Knoten `status = "disabled"`; ohne Schreibzugriff auf die Datei geschieht nichts.

### Schritt 2 – Treiber vollständig, ohne Kunden

- **Änderung:** vollständiger Port nach 5.1 samt KUnit; Anmeldung beim IOMMU-Kern; IRQ anfordern; Probe liest `VERSION`/`CAPA1` (jetzt belegt). Kein `iommus` an `decon0`.
- **Risiko:** gering – ohne Kunden wird nichts geschrieben; mögliches Problem: ein anstehender Interrupt beim Anfordern.
- **Abnahme:** KUnit auf dem Baurechner; RAM: Startmeldung „initialized IOMMU. Ver …“, `/sys/class/iommu/1c1?0000.sysmmu`, Runtime-PM der drei Geräte „suspended“, Bild/Touch/Hibernation/Display aus-an unverändert, `dpu off-0` bei Display aus wird weiter erreicht (die neuen Geräte halten die Domäne nicht).
- **Notschalter:** Knoten `status = "disabled"`.

### Schritt 3 – gs101-drm vorbereiten (noch ohne IOMMU)

- **Änderung:** DMA-Gerät → DECON, Maske und Segmentgröße am DECON, Prüfung/ggf. Gerätelink für die Reihenfolge DPP ↔ DECON (5.3), Fehler-Handler vorbereitet.
- **Risiko:** gering; Bild bleibt dunkel, wenn die Puffer-Anlage am DECON scheitert (CMA-Zuordnung hängt am Gerät – prüfen, dass der DECON denselben CMA-Bereich bekommt).
- **Abnahme:** Bild ab Start, `gs101-drm/dpp` zeigt weiter eine CMA-Adresse, glmark2 wie Bezugswert, Hibernation 20 Zyklen, Display aus/an, s2idle und deep je einmal (`scripts/aufwach-loop.sh`), Kamera-Snapshot.
- **Notschalter:** Rückfall auf das alte Paket.

### Schritt 4 – Kunde anbinden, Übersetzung aus (Durchlass)

- **Änderung:** `iommus` an `decon0`, `memory-region`/`iommu-addresses` für das Bootbild; `samsung_iommu.durchlass=1` (Vorgabe) → Identitätsdomäne, kein Registerschreiben. Im Resume-Rückruf zur Diagnose `CTRL` nur lesen und mit dem Reset-Wert vergleichen (Zähler in debugfs).
- **Zweck:** die ganze PM-Kette (Gerätelink, Resume/Suspend der SysMMUs im DECON-Probe, bei Hibernation, Display aus/an, s2idle, deep) läuft, ohne dass ein Fehler darin das Bild kosten kann; belegt zugleich „nach jedem Domänen-An steht die SysMMU im Durchlass“.
- **Risiko:** mittel. (a) DECON probt nicht, wenn die SysMMU als Lieferant fehlt (fw_devlink) → kein Bild, SSH bleibt. (b) Domäne geht nicht mehr aus, weil eine SysMMU-Referenz hängen bleibt → Stromfund, kein Hänger. (c) Registerzugriff der SysMMU bei ausgeschalteter Domäne, falls die Reihenfolge nicht stimmt → Hänger (Watchdog).
- **Abnahme:** Bild; debugfs: Resume-/Suspend-Zähler der drei SysMMUs laufen mit den An/Aus-Zählern des DECON mit, `CTRL` nach jedem Resume = Reset-Wert; `dpu off-0`/`disp off-0` bei Display aus und in der Hibernation; 50 Hibernation-Zyklen; s2idle und deep mit Aufwachen; Schlafstrom gegen Schritt-0-Wert.
- **Notschalter:** SysMMU-Knoten `status = "disabled"` (Neubau).

### Schritt 5 – Übersetzung einschalten

- **Änderung:** keine am Code; Test mit `samsung_iommu.durchlass=0` (RAM-Abbild mit geänderter Kernel-Zeile). Der DECON bekommt die DMA-Domäne mit 1:1-Abbildung des Bootbilds; beim DECON-Probe läuft `__sysmmu_enable`.
- **Risiko:** hoch – der kritische Schritt.
  - Seitenfehler im Stall-Modus (1:1-Bereich falsch/zu klein, Bootloader liest über das Bild hinaus) → Bild friert ein, Fehler-IRQ meldet Adresse; SSH bleibt.
  - Falsche TLB-/CFG-Werte → Bildfehler oder stehender DMA.
  - Schreiben auf ein nicht vorhandenes Register (z. B. VM-Satz bei SysMMU ohne VCR – durch Schritt 1 ausgeschlossen) → Hänger.
  - Interrupt-Sturm bei Dauerfehler → Fehler-IRQ nach dem ersten Dump drosseln.
- **Abnahme (RAM):** Bootbild bleibt ohne Flackern stehen, bis Phosh kommt; `sysfs …/iommu_groups/*/reserved_regions` zeigt `0xfac00000 … direct`; debugfs: Zustand „an“, `CTRL` Bit 0 = 1, Fehlerzähler 0; `gs101-drm/dpp` zeigt als BASEADDR eine IOVA (nahe 0xFFxxxxxx statt CMA 0xF08…); `frame_count` läuft; `CmaFree` höher als in Schritt 0; Touch/Scrollen ohne Bildfehler; glmark2.
- **Notschalter:** `samsung_iommu.durchlass=1` bzw. `iommu.passthrough=1` auf der Kernel-Zeile (Vorgabe bleibt 1, d. h. der geflashte Stand ist unberührt).

### Schritt 6 – Domäne aus/an mit Übersetzung

- **Änderung:** keine (nur wenn Schritt 4/5 eine Reihenfolge-Korrektur verlangen).
- **Risiko:** hoch – nach dem Wiedereinschalten muss die SysMMU programmiert sein, bevor der DMA die erste IOVA liest; sonst liest er im Durchlass eine IOVA als physische Adresse (Bildmüll oder Busfehler/Hänger).
- **Abnahme (RAM):** Display aus/an 20×; Hibernation 200 Zyklen (stehendes Bild, Berührung); debugfs: je Resume ein vollständiges Neuprogrammieren, Fehlerzähler 0, `dpu off-0`/`disp off-0` erreicht; s2idle 10× über `scripts/aufwach-loop.sh`; deep 5× (`exynos_pmu.gs101_deep=1`, Drop-in `MemorySleepMode=deep`), danach Bild und `scripts/deep-gpu.sh`; Kamera bei Display aus (CAM-DVFS-Fall) einmal; Schlafstrom deep und s2idle gegen Schritt-0-Wert.
- **Notschalter:** wie Schritt 5; zusätzlich `gs101_drm.pd_keep=1` (Domäne und SysMMU bleiben an) und `gs101_drm.hibernation=0`.
- Danach darf der Stand mit Vorgabe `durchlass=1` geflasht werden (Kaltstart prüfen).

### Schritt 7 – Direktausgabe fremder Puffer

- **Änderung:** voraussichtlich keine; ggf. Nacharbeit am Import (Segmentgröße, Ausrichtung) oder an der Format-/Modifier-Meldung der Ebene, falls phoc den Puffer aus anderem Grund ablehnt.
- **Risiko:** mittel – Seitenfehler, wenn ein Puffer gelöst wird, während die Ebene ihn noch liest (Lebensdauer hält der DRM-Kern über die Framebuffer-Referenz; Schattenregister beachten: die alte Adresse gilt bis zum nächsten Bildanfang).
- **Abnahme:** App-Start ohne `swiotlb buffer is full`; `/sys/kernel/debug/dri/*/state` zeigt bei Vollbild-App einen Framebuffer des Clients auf der Ebene; `gs101-drm/dpp` BASEADDR wechselt je Bild zwischen Client-Puffern; Fehlerzähler 0 über 30 min Benutzung (Apps starten/schließen, Drehen, Tastatur, Video); glmark2 Vollbild gegen Bezugswert; GPU-Last im Leerlauf einer Vollbild-App gegen vorher; Speicher: keine wachsende IOVA-Belegung (`/sys/kernel/debug/iommu`-Zähler bzw. eigene debugfs-Zahl).
- **Notschalter:** wie Schritt 5.

### Schritt 8 – Fehlerpfad, Vorgabe, Abschluss

- **Änderung:** Vorgabe `samsung_iommu.durchlass=0`; Fehlertest über debugfs (nur RAM: eine gültige Abbildung der laufenden Ebene kurz lösen → Dump, Interrupt löschen, Weiterlaufen bzw. Aus/An-Rettung über `gs101-drm/recover`); Notschalter in CLAUDE.md; Ledger; offene Tests in `docs/offene-tests.md` (Alltag, Nachtlauf, Strom).
- **Risiko:** mittel (Vorgabe-Wechsel betrifft den Kaltstart).
- **Abnahme:** RAM wie Schritt 5–7 ohne Kernel-Parameter; Notschalter einmal ausprobiert; flashen; erster Kaltstart mit dem Nutzer; `scripts/kaltstart-rettung.sh` mit frisch gesicherten Abbildern.
- **Folgethemen (nicht Teil von 5e.3):** `cma=128M` verkleinern, weitere Ebenen L1–L5 als Overlays, SysMMU für ISP/MFC.

### Notschalter (Übersicht)

| Schalter | Wirkung | braucht |
|---|---|---|
| `samsung_iommu.durchlass=1` / `iommu.passthrough=1` | Identitätsdomäne, SysMMU wird nie beschrieben = heutiger Weg | Kernel-Zeile (`kernel-cmdline.conf`, vendor_boot) |
| SysMMU-Knoten `status = "disabled"` | Kunde ohne IOMMU, Treiber bindet nicht | Neubau |
| `gs101_drm.pd_keep=1` | Domänen und SysMMU bleiben an (kein Aus/An-Pfad) | Laufzeit |
| `gs101_drm.hibernation=0` | keine Hibernation-Zyklen | Laufzeit |
| `samsung_iommu.fehler_panik` | Panik statt Weiterlaufen bei Seitenfehler (Androids Verhalten) | Laufzeit |
| Notbremse `gs101-drm-aus.conf` | simpledrm; DECON probt nicht, SysMMUs bleiben unberührt | Datei + Neustart |

## 7. Risiken und Abnahme je Schritt

| Schritt | Schreibt SysMMU? | schlimmster Fall | Erkennung | Rückweg |
|---|---|---|---|---|
| 0 | nein | – | – | – |
| 1 | nein (liest 4 Register) | Hänger beim Lesen | letzter protokollierter Befehl | Watchdog/Rettungsmarke, Register streichen |
| 2 | nein | IRQ-Sturm | dmesg | Knoten aus |
| 3 | nein | kein Bild | SSH, dmesg | altes Paket |
| 4 | nein | Hänger durch Zugriff bei Domäne aus; Domäne bleibt an | Watchdog; `pm_genpd_summary` | Knoten aus |
| 5 | ja | eingefrorenes Bild / Hänger beim Einschalten | Fehler-IRQ, debugfs | `durchlass=1` |
| 6 | ja | Bildmüll oder Hänger nach Domäne an | Zähler Resume gegen An | `durchlass=1`, `pd_keep=1` |
| 7 | ja | Seitenfehler im Betrieb | Fehlerzähler | `durchlass=1` |
| 8 | ja | Kaltstart ohne Bild | Sicht, SSH | Kernel-Zeile, altes Abbild |

Größte Risiken insgesamt:
1. **Einschalten bei laufendem Bootbild** (Schritt 5) – hängt an der 1:1-Abbildung und daran, dass der Bootloader nicht außerhalb 0xFAC00000 + 1080·2400·4 liest.
2. **Reihenfolge nach Domäne an** (Schritt 6) – DMA darf erst nach dem Neuprogrammieren lesen; DPP und DECON haben heute getrennte Referenzen.
3. **Registerlesen der DPU-SysMMU** (Schritt 1) – der einzige bisherige Versuch hing; Ursache unbekannt.
4. **Hardware-Annahmen** (VCR-Registersatz, Blockmodus, TLB-Anzahl) – bis Schritt 1 unbelegt.
5. **Kaltstart** nach dem Vorgabe-Wechsel (Schritt 8) – die RAM-Abnahme deckt ihn nicht ab.

## 8. Offene Fragen, nur am Gerät zu klären

1. Version und `CAPA1` der drei DPU-SysMMUs: VCR-Registersatz (0x8000 ff.) oder einfacher Satz? Blockmodus vorhanden? TLB-Anzahl ≥ DT-Einträge? (Schritt 1)
2. Welches Register ließ am 2026-10-13 das Gerät hängen – oder war es ein Zustand (Takt/Q-Kanal)? Lassen sich 0x034/0x874/0x000/0x004 lesen? (Schritt 0/1)
3. Steht `MMU_CTRL` nach jedem DPU-An wieder auf dem Reset-Wert (Durchlass), wie bei CSIS0 gemessen? (Schritt 1/4)
4. Liest der DMA im Zustand „übernommen“ ausschließlich innerhalb des 1:1-Bereichs (Zeilenüberhang, Vorabruf `BL16` des TLB)? Reicht die Bildgröße oder braucht der Bereich Luft nach oben? (Schritt 5)
5. S2MPU DPU0–2 nach echtem deep: weiter `CTRL0 = 0`? (Schritt 6, über den Treiber bei eingeschalteter Domäne, nur +0x000)
6. Ist der DECON immer Runtime-aktiv, wenn der DPP-DMA läuft (Hibernation-Eintritt/-Austritt, `pd_keep`, späte Schlafphase)? (Schritt 4, Zähler)
7. Nimmt phoc den Client-Puffer nach gelungenem Import wirklich als Direktausgabe (Format, Modifier, Größe = Bildschirm), oder fehlt dafür noch etwas an der Ebene? (Schritt 7)
8. Bildet die DMA-Domäne jeden panfrost/shmem-Puffer als einen zusammenhängenden IOVA-Bereich ab (Segmentgröße, Ausrichtung)? (Schritt 7)
9. Läuft `gs101_drm` aus der Initramfs oder aus dem Rootfs – d. h. wo muss ein Modul-Notschalter stehen, falls der SysMMU-Treiber als Modul gebaut wird? (Vorgabe im Plan: fest eingebaut, Schalter über die Kernel-Zeile.)
10. Stromwirkung: ändert die eingeschaltete SysMMU den Wachstrom bei stehendem Bild bzw. den Schlafstrom? (Schritt 6)

## 9. Umfang (Schätzung)

| Teil | Zeilen |
|---|---|
| `samsung-iommu.c` (Hardware-Teil aus Android ~650, Kern-Anbindung neu ~450, debugfs ~120) | ~1200 |
| `samsung-iommu-fault.c` (ohne Secure-Zweig) | ~300 |
| `samsung-iommu.h`, Bindungskopf, Kconfig/Makefile | ~230 |
| KUnit | ~250 |
| Gerätebaum (drei Knoten, Kunde, Bootbild-Bereich) | ~60 |
| gs101-drm (DMA-Gerät, Fehler-Handler, Reihenfolge) | ~120 |
| **Summe Kernel** | **~2150** |
| Ledger, CLAUDE.md, Testskript | ~150 |

Zum Vergleich: Androids drei Dateien haben 2540 Zeilen; weg fallen PASID/VID, `dma-window`, Gruppenknoten, Secure-Zweig (~700), hinzu kommen debugfs und Tests.

## Nachtrag 2026-12-13 23:30 – Ergebnis Schritt 0 (Gerät, r288 + Gerät r43, nur lesend)

- **Fehlerbild:** `swiotlb buffer is full` nur bei App-Starts (13.12. 22:48: 21× beim Anmelden + Console/Firefox), in Starts ohne App-Start 0.
- **Hibernation:** bei Display an und stehendem Bild `dpu off-0`, `disp off-0` – SysMMU-Zugriffe müssen die Domäne selbst halten (Runtime-PM), wie im Plan vorgesehen.
- **Takte:** `clk_summary` – alle `gout_dpu_sysmmu_dpud{0,1,2}_clk_s{1,2}` (399,36 MHz) mit enable 0, prepare 0, Hardware „N“, `deviceless`. Linux schaltet die Gatter also ab (keine Nutzer). **Wahrscheinliche Ursache des Hängers vom 2026-10-13** (`/dev/mem`-Lesen an 0x1C100000 bei abgeschaltetem Gatter). → Schritt 1: Der Treiber muss `clocks = <&cmu_dpu CLK_GOUT_DPU_SYSMMU_DPUD{n}_CLK_S1>` (und ggf. S2) holen und vor jedem Registerzugriff einschalten (Android: `clocks`/`clock-names = "gate"` am sysmmu-Knoten prüfen).
- **exynos-pd/dpu** (Hibernation kurz aus, Display an): 53× zurückgeschrieben; CMU_DPU-Q-Kanäle 0x1C003010–0x1C003068 alle 0x003F0002; Zuordnung zu den SysMMU-Q-Kanälen in Schritt 1 klären.
- **CMA:** 128 MiB gesamt, 94,3 MiB frei.
- glmark2-Bezugswert noch offen (braucht eine offene Sitzung mit Display an).

## Nachtrag 2026-12-13 23:35 – Schritt 1 bestanden (Kernel r289, nur RAM)

- r289 = r288 + Patch 0168 (Kernel `d6c17f80b`, pmaports `061fc4d819`, Export 0249): Treiber-Gerüst `samsung-iommu` (fest eingebaut, `CONFIG_SAMSUNG_IOMMU`), Knoten `sysmmu_dpu0..2` ohne Kunden, Takt `gate` = `…DPUD{n}_CLK_S1`, debugfs `/sys/kernel/debug/samsung-iommu/1c1{0,1,2}0000.sysmmu/lesen`, Notschalter `samsung_iommu.lesen=0`.
- **Korrektur zu Schritt 0:** CMU_DPU läuft mit Auto-Clock-Gating; „enable 0 / N“ im `clk_summary` heißt nur „gerade im Leerlauf“. Das Gatter war also nicht die Ursache des Hängers vom 13.10. (dort: `/dev/mem` bei vermutlich stromloser Domäne oder ohne CMU-Runtime-PM).
- **Gelesen (Display an, je ein Register, alle drei SysMMUs gleich):** `VERSION` 0x80200001 (v8.1.0 nach Androids Dekodierung; „v8.2“ war falsch gelesen), `CAPA1` 0x0000E0A1 (VCR = 1, kein Blockmodus, 10 TLBs – genug für Androids TLB-Einträge), `CTRL` 0x24, `CFG` 0x0. Kein Hänger.
- Bei Display aus (`dpu off-0`) liest `ctrl` korrekt (Runtime-PM schaltet die Domäne kurz ein, danach wieder `off-0`); nach Display aus/an weiter `CTRL` 0x24 (Reset-Zustand nach Domäne an).
- Danach Paket r288 zurückgespielt (geflasht bleibt r288 + Gerät r43). Weiter mit Schritt 2 (vollständiger Treiber ohne Kunden).

## Nachtrag 2026-12-13 23:55 – Schritt 2 bestanden (Kernel r290, nur RAM)

- r290 = r289 + Patches 0169 (dt-bindings TLB-Konstanten) und 0170 (vollständiger Treiber ohne Kunden; Kernel `fa78b109a`/`abac38408`, pmaports `90f8c6e880`, Export 0250). `samsung-iommu.c` 1532 Zeilen, `-fault.c` 472, Header 246, KUnit 769 (15/15, Gegenprobe rot). Bewusste Abweichungen von Android: Bericht im Commit (Secure-Teil fehlt, Kern-Anbindung 7.3, IOVA 32 Bit, Identitätsdomäne fasst die Hardware nicht an – `samsung_iommu.durchlass` Vorgabe 1, Seitenfehler melden statt Panik – `samsung_iommu.fehler_panik=1`, Interrupt ohne Kunden sperrt die Leitung ohne Registerzugriff, Takt `gate` zwischen Runtime-Resume und -Suspend an).
- **Befund für Schritt 5/6:** Ohne Blockmodus (CAPA1 Bit 15) stoppt Androids Abschalten den Verkehr nicht (nur TLB leeren, CTRL bleibt an) – Abschnitt 2.2 „Abschalten = Block“ gilt für die DPU nicht.
- **Abnahme (RAM, 23:52–23:55):** dreimal „initialized IOMMU. Ver 8.1.0, gate clock“ / „VCR 1, Blockmodus 0, 10 TLBs, Vorgabe Durchlass“; `/sys/class/iommu/` drei Einträge, Runtime-PM `suspended`, Interrupts 0; `status` (dpu2: TLB 1–9 wie DT, Zustand „Durchlass (unberührt)“, 0 Ein-/Abschaltfolgen, 0 Fehler); `ctrl` 0x24, `cfg` 0 unverändert; Display aus → `dpu`/`disp off-0`; deep 2/2 ohne UFS-Fehler; danach Display an, Hibernation 28 Eintritte, 0 Fehler. Paket r288 zurückgespielt.

## Nachtrag 2026-12-14 00:35 – Schritte 3 und 4 bestanden (r291/r292, nur RAM)

- **r291** (Schritt 3, Patch 0171, Kernel `b1cc2ecfb`, pmaports `fed409ddbd`, Export 0251): DMA-Gerät der Anzeige ist der DECON (`drm_dev_set_dma_dev`, 32-Bit-Maske, `max_seg_size`), Gerätelink DPP → DECON (`STATELESS|PM_RUNTIME|RPM_ACTIVE`), Fehler-Handler vorbereitet (`include/linux/samsung-iommu.h`: eigene Anmeldung, weil `iommu_set_fault_handler` die DMA-Domäne ablehnt). Abnahme 00:20–00:23: Bild ab Start, DPP-Adressen weiter CMA, 20 Hibernation-Zyklen (135 Eintritte, 0 Fehler), Display aus → `dpu`/`disp off-0`, deep 1/1, Bild danach.
- **r292** (Schritt 4, Patch 0172, Kernel `19034b89c`, pmaports `5e8c936565`, Export 0252): `iommus` an `decon0` (Reihenfolge wie Androids `drmdecon0`), `memory-region = <&cont_splash_mem>` mit `iommu-addresses = <&decon0 0xfac00000 (1080*2400*4)>` (Zellen nach dem Bus des Kunden). Abnahme 00:24–00:31: Bild ab Start, Gruppe `identity`, `reserved_regions` 0xFAC00000–0xFB5E33FF `direct`, SysMMU „Durchlass (unberührt)“, 0 Ein-/Abschaltfolgen, Fehler-Handler angemeldet, 0 Seitenfehler; 50 Hibernation-Zyklen (287 Eintritte, 0 Fehler, `exynos-pd -110` 0); Display aus → `off-0`, SysMMUs `suspended`; deep 2/2. CTRL nach Resume 311× 0x24.
- **Offen für Schritt 5:** je SysMMU **2× CTRL = 0x00000000 statt 0x24** im Resume, beide beim Start (0,58 s im Probe der SysMMU-Anbindung, 16,78 s beim Probe von gs101-drm), danach nie mehr. Bedeutung: Das Register liest 0, obwohl Runtime-PM aktiv ist – vermutlich ist dann die Domäne/der Q-Kanal noch nicht wirklich bereit (Domäne vom Bootloader „übernommen“, CMU_DPU-Runtime-PM noch nicht aktiv?). Vor dem ersten Schreiben (Schritt 5) klären: ein Schreiben in diesem Zustand ginge verloren oder hängt.
- Noch nicht geprüft: s2idle und Einschlafen bei laufender Anzeige, Schlafstrom gegen Schritt 0, Kamera-Snapshot, glmark2.

## Nachtrag 2026-12-14 01:45 – CTRL = 0 geklärt, Schritte 5–7 im RAM bestanden, r293 geflasht (Durchlass)

- **CTRL = 0 beim Start** (Analyse Fable, r293 Patch 0173, Kernel `a51b32ada`, pmaports `89be6e4d5d`, Export 0253): Registerinhalt im vom Bootloader eingeschalteten `pd_dpu`, kein unerreichbarer Block – r293 liest bei Abweichung zusätzlich VERSION: dreimal je SysMMU „zweites Lesen 0x00000000, VERSION 0x80200001: Block erreichbar“ (Resume Nr. 1 im Probe, Nr. 2 beim Probe von gs101-drm). Nach dem ersten Domänen-Aus/An immer 0x24. Androids Einschaltfolge schriebe in diesem Zustand 0x01 (ohne `CTRL_INT_ENABLE`); r293 ergänzt die Reset-Bits 0x24 (bewusste Abweichung, `samsung_iommu.ctrl_reset=0` = wörtlich Android).
- **Schritt 5** (RAM, `stock/haupt-r293-ue/` = r293 + Gerät r43 + `samsung_iommu.durchlass=0`): Gruppe `DMA`, CTRL 0x25, „Reset-Bits ergänzt 1“, Bild läuft (frame_count), 0 Seitenfehler, 0 Interrupts, CmaFree 94 → 125 MiB (Puffer nicht mehr aus CMA). **Sichtprüfung durch den Nutzer offen.**
- **Schritt 6** (RAM, 01:15–01:32, `hiber-abnahme.sh regress 20`, `hiber0 100`, `deep 5`): 20× Display aus/an, 559 Hibernation-Eintritte, 5× deep mit Bild danach; je SysMMU 640 Einschalt-/639 Abschaltfolgen, Fehler 0, `exynos-pd -110` 0. s2idle und Schlafstrom (01:41–02:23): deep 23 mA, s2idle 58 mA mit gegen 52 mA ohne Übersetzung (1 mAh = Zählerauflösung), 0 Fehler.
- **Schritt 7 ohne Oberfläche** (`scripts/prime-import-test.py`, neu): verstreuter Puffer aus `/dev/dma_heap/system` per PRIME in gs101-drm, dann ADDFB2 1080×2400 XR24 – **r293 mit Übersetzung 3/3**, Gegenprobe r288 0/3 (`EIO`, „swiotlb buffer is full“). Direktausgabe durch phoc mit echten Apps noch offen (Nutzer).
- **Geflasht r293** (01:38, Vorgabe Durchlass = Verhalten von r292; Abbilder `stock/haupt-r293/`, Rückweg `stock/haupt-r288-g43/` bzw. Paket r288), Kaltstart-Rettung mit r288 „USB eingerichtet“ 01:40.
- **Schritt 8 (offen, mit Nutzer):** Sichtprüfung mit Übersetzung (Bild, Scrollen, Video, App-Start ohne swiotlb), dann Gerätepaket r44 mit `samsung_iommu.durchlass=0` auf der Kernel-Zeile (Kernel bleibt mit Vorgabe 1 – Rückweg nur vendor_boot).
