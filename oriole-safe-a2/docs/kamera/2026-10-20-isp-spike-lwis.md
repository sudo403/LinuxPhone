# ISP-Spike, Teil 3: LWIS-Portierbarkeit auf Mainline 7.3 (2026-10-20)

Agentenbericht, nur gelesen. Kürzel: **L** = `quellen/gm-lwis` (Googles LWIS, `android17-6.18-gs101` @`58216d95`,
2025-08-19, flach geklont, vollständig), **K** = `linux-k4`, **S** = `quellen/soc/gs`, **D** = `quellen/devices-gs101/dts`.

**Kurzfassung:** Den LWIS-Kern selbst zu portieren ist überschaubar: drei Google-Header lassen sich durch leere
Ersatzfunktionen ersetzen, dazu kommen zwei kleine Kernel-Patches. Schwer sind zwei Dinge außerhalb von LWIS: die SysMMU
(ohne sie läuft die HAL nicht) und die Takte/Muxe/DVFS-Stufen der ISP-Blöcke. Ein Registermitschnitt entsteht nur, wenn
die HAL tatsächlich läuft.

## 1. Aufbau
- 33 .c + 37 .h, ~22.500 Zeilen; größte: `lwis_ioctl.c` (2225), `lwis_device.c` (1931), `lwis_dt.c` (1453),
  `lwis_transaction.c` (1339), `lwis_event.c` (1158). Plattformteil gs101 `platform/anchorage/` (~500 Zeilen,
  `CONFIG_SOC_GS101`).
- Gerätetypen (L/lwis_commands.h:100-110): TOP (Querverweise, Ereignis-Abos), I2C, IOREG (MMIO), SLC, DPM (Takt/QoS),
  TEST, SPI. Je Gerät `/dev/lwis-<node-name>` (lwis-top, -dpm, -csi, -pdp, -ipp, -g3aa, -itp, -mcsc, -gdc0/1, -scsc,
  -votf, -slc, Sensoren; L/lwis_device.c:1535-1536, 1657-1683; D/gs101-isp.dtsi:123-946). `read()` liefert die
  Fähigkeitsliste („core cmd-pkt fence transaction-info-submit=N pdma-io“, L/lwis_device.c:360-376).
- **Ein ioctl** `LWIS_CMD_PACKET` = `_IOWR('L',100)` mit verketteten Befehlspaketen (`next`), Strukturen 4-Byte-gepackt
  (L/lwis_commands.h:72-73, 771-775, 936); IDs :722-769, Verteiler L/lwis_ioctl.c:1970ff.:
  - Geräteverwaltung: Ein/Aus, Reset, Suspend/Resume, Geräteinfo (Registerblöcke, Takte).
  - **REG_IO/V2:** `io_entries` (L/lwis_commands.h:201-296): READ/WRITE, _BATCH (optional feste Adresse), MODIFY,
    POLL, READ_ASSERT, WAIT, WRITE_TO_BUFFER („pdma-io“, L/lwis_ioctl.c:355-410); V2 mit `speed_hz` für I2C;
    Adresse = `bid` (Index in `reg-names`) + Offset.
  - **Transaktionen:** ausgelöst durch Ereignis (ID + Zähler), Fences oder UND/ODER aus ≤ 16 Knoten, auch im IRQ-Kontext,
    Erfolgs-/Fehlerereignisse (L/lwis_commands.h:383-491; L/lwis_transaction.c).
  - **Ereignisse:** EVENT_CONTROL_GET/SET, DEQUEUE per poll; Hardware-IRQs über `interrupt-event-infos` im DT auf
    Ereignis-IDs, LWIS liest/quittiert Status-/Maskenregister selbst (L/lwis_interrupt.c:236-300;
    D/gs101-isp-event-info.dtsi 4060 Zeilen; Bitlagen S/include/dt-bindings/lwis/platform/gs101/*.h, csi.h allein 2100 Defines).
  - Fences (dma_fence/sync_file, L/lwis_fence.c); Puffer: DMA_BUFFER_ALLOC (dma-heap), ENROLL (dma-buf → IOVA),
    DISENROLL, CPU_ACCESS (L/lwis_buffer.c:84-372); periodische E/A per hrtimer (L/lwis_commands.h:596-621);
    DPM: `clk_set_rate`, QoS/Bandbreite (L/lwis_device_dpm.c:33-110).

## 2. Kernel-Abhängigkeiten (gegen K geprüft)
Sonst nur Standard-APIs, Code schon auf 6.18-Stand (z. B. `dma_fence_init64`, K/include/linux/dma-fence.h:284).

| Abhängigkeit | Fundstelle | Aufwand |
|---|---|---|
| `soc/google/bts.h` (Bus-Bandbreite) | L/platform/anchorage/lwis_platform_anchorage.c:14, 54-61, 175-182, 377-411 | leer ersetzen; Risiko Überläufe bei hoher Bandbreite |
| `soc/google/exynos_pm_qos.h` (DVFS CAM/INTCAM/TNR/MIF/INT) | …anchorage.h:11-20, …anchorage.c:206-257 | leer ersetzbar, dann **kein DVFS**; echt nur über ACPM (wie unser GPU-devfreq) |
| `soc/google/pt.h` (SLC über ACPM) | L/lwis_buffer.c:12, L/lwis_device_slc.c:84, 162 | leer ersetzbar; HAL-Verhalten ohne SLC unbekannt |
| `dma_heap_find`/`dma_heap_buffer_alloc`/`dma_heap_put` | L/platform/anchorage/lwis_platform_anchorage_dma.c:28-41 | **nur Android**; Patch an K/drivers/dma-buf/dma-heap.c (~40 Zeilen) oder direkt CMA; Heaps „system-uncached“, „farawimg-secure“ fehlen in Mainline |
| `dma_buf_{begin,end}_cpu_access_partial` | L/lwis_buffer.c:366-368 | **nur Android**; volle Variante nehmen |
| `sched_setscheduler_nocheck` | L/lwis_util.c:152 | in Mainline nicht exportiert → `sched_set_fifo` |
| `CONFIG_INPUT_STMVL53L1` | L/lwis_device_i2c.c:66-74 | fällt weg (`#if`) |
| Kconfig `VIDEO_GOOGLE`, soc/gs/Makefile.include | L/Kconfig, L/Makefile | trivial (eigenes Kbuild, `-I$(src)` für Trace-Header) |
| `lwis,iommu-best-fit-algo` | D/gs101-isp.dtsi:380 → S/drivers/iommu/iovad-best-fit-algo.c | Android-Vendor-Hooks, weglassen |
| `samsung,iommu-group` | D/gs101-sysmmu.dtsi:17-19, S/drivers/iommu/samsung-iommu-group.c | gehört zur IOMMU-Frage |

- Nur mit Android-Erweiterungen: best-fit-IOVA, Secure-Heap (`farawimg-secure`, `samsung,tzmp`), pKVM-S2MPU – für
  Nicht-Secure-Kamera verzichtbar. In LWIS selbst ist nichts ohne Android-Kern unlösbar.
- Implizit über den DT: Takte (Android-Namen), Regler, GPIOs, pinctrl, `phys` (Android `phy-exynos-mipi`), genpd; in
  Mainline fehlen die ISP-CMU-Treiber (K/drivers/clk/samsung/clk-gs101.c:4788-4803).
- **Konflikt:** `lwis_csi` bildet dieselben Register ab wie unser `gs101_csis`; der LWIS-I2C-Typ legt selbst einen
  Client an (L/lwis_device_i2c.c:181) → Mainline-`imx355` @0x1A muss dann weg.

## 3. IOMMU und Speicher
- ENROLL: `dma_buf_get` → `dma_buf_attach(…, lwis_dev->k_dev)` → `dma_buf_map_attachment_unlocked`; IOVA =
  `sg_dma_address(sgl)` des ersten Eintrags (L/lwis_buffer.c:200-236). Kein eigenes `iommu_map`, LWIS nutzt die normale
  DMA-API über `iommus` im DT (IOMMU nur für den Fault-Handler, …anchorage.c:147-155).
- **Ohne IOMMU:** physische Adresse, nur das erste Scatterlist-Stück gilt → nicht zusammenhängende Puffer (system-Heap,
  gralloc) würden Speicher zerstören. Ohne IOMMU nur CMA (Prüfung `nents==1`). **Für die HAL ist die IOMMU Pflicht.**
- Android-Treiber samsung-iommu (~2,6k Zeilen, alte iommu_ops-API, für 7.3 umzubauen); `quellen/soc` ist kein Git-Repo,
  neuester gs101-Zweig remote `android16-6.12-gs101`, kein 6.18.
- **Günstiger (aus dem Code abgeleitet, ungetestet):** v8-VM-Registerbelegung (S/drivers/iommu/samsung-iommu.c:57-67)
  = Mainline `sysmmu_v7_vm_variant` (K/drivers/iommu/exynos-iommu.c:408-418); Mainline wählt für Version ≥ 7 v7/VM
  (:533-543), gleiches PTE-Format (36-Bit-PA). Android 65536 L1-Einträge (36-Bit-IOVA), Mainline 4096 → mit IOVAs < 4 GB
  (32-Bit-DMA-Maske) sollte es passen. Zu ergänzen: gemeinsame `device_group` für alle ISP-Geräte (eine SysMMU bedient
  mehrere). Testgelände: SysMMU_CSIS0 mit unserem `gs101_csis`.

## 4. Mitschnitt
- Vorhanden: debugfs `/sys/kernel/debug/lwis/<dev>/{dev_info,event_state,transaction_info,buffer_info,io_history}`
  (L/lwis_debug.c:670-710); `io_history` nur 8 Einträge (L/lwis_device.h:175), vor dem Zugriff gefüllt
  (L/lwis_device_ioreg.c:60-61) → keine gelesenen Werte. Trace-Event nur `tracing_mark_write` (L/lwis_trace.h:23-51).
- **Vollständiger Trace billig:** alle Zugriffe laufen durch `vops.register_io` (ioctl, Transaktionen, IRQ-Status,
  periodische E/A; L/lwis_ioctl.c:105/171/187, lwis_transaction.c:277-318, lwis_periodic_io.c:207-237,
  lwis_util.c:16-66) → eigenes TRACE_EVENT nach dem Zugriff (Gerät, bid, Offset, Wert, Breite, Batch) 0,5–1 PT. Ohne
  Codeänderung: `CONFIG_TRACE_MMIO_ACCESS` (K/lib/Kconfig:134, im Paket aus; protokolliert auch *_relaxed, virtuelle
  Adressen, alle Treiber → filtern).
- Lücken: WRITE_TO_BUFFER/pdma-io und per mmap beschriebene Puffer sind kein MMIO (mitsichern); ob ISP-Blöcke
  Registersätze per DMA nachladen, ist unbelegt (`COREX_*` in ipp.h deutet auf Schattenregister); Takt/Domäne/PHY
  außerhalb von LWIS (clk-/genpd-Tracepoints).

## 5. Einschätzung
| Stufe | Inhalt | Personentage |
|---|---|---|
| 0 | Bau im Baum, Ersatzfunktionen (bts/pm_qos/pt), dma-heap-Patch, partial→voll | 1–2 |
| 1 | top + dpm + csi-ioreg ohne IOMMU | 2–4 |
| 2 | I2C-IMX355 über LWIS | 1–2 |
| 3 | IOMMU über Mainline-exynos-iommu (Port von samsung-iommu: 6–10) | 3–6 |
| 4 | übrige ISP-Blöcke: CMU-Muxe/Gates, DVFS über ACPM, Event-Infos | 5–10 |
| 5 | Trace-Event | 0,5–1 |
| | **Summe** | **≈ 12–25** |

Die HAL in der Chroot kommt **unbestimmt** obendrauf (vermutlich weit größer; gralloc/AIDL-Provider, GLES/OpenCL/TPU
unbelegt – mit panfrost liefe ein Mali-Blob nicht).

**Risiken:** (1) SysMMU v8 unter Mainline unerprobt, für die HAL Pflicht; (2) ISP-Takte: keine ISP-CMU-Treiber, ohne
DVFS falsche Frequenzen (vgl. K.3); (3) ein Mitschnitt setzt eine laufende HAL voraus – vermutlich billiger: Stock-Android
(z. B. Slot b) mit umgebautem `lwis.ko` in vendor_dlkm (Modul-ABI/CRCs und Root ungeprüft); (4) LWIS gibt dem Nutzerraum
freien MMIO-Zugriff auf SYSREG/CMU (z. B. `g3aa-cmu` im pdp-Knoten, D/gs101-isp.dtsi:391-412) → bei Domäne aus hängt
der Bus; nur root, `lwis,read-only`, `secure_base` nie lesen; (5) ~4000 Zeilen Event-Infos 1:1 übernehmen.

**Empfohlene Reihenfolge:** Stufe 0 → `lwis-top`/`lwis-csi` ohne `iommus` bei entbundenem `gs101_csis`, K.3-Sequenz
per REG_IO/Transaktionen abspielen und mit FS/FE-Ereignissen ein Bild erzeugen (prüft den LWIS-Kern gegen einen
bekannten Stand) → Trace-Event bzw. `TRACE_MMIO_ACCESS` → I2C-IMX355 → SysMMU_CSIS0 über exynos-iommu → ISP-Blöcke
einzeln (PDP → IPP → G3AA → …) mit CMU/DVFS → erst dann HAL-Chroot – oder vorher entscheiden, ob der Mitschnitt unter
Stock-Android günstiger ist.

**Nicht belegt:** ob die Stock-HAL (CP3A) genau diese ABI/Fähigkeitsliste erwartet; Takt-/SysMMU-/S2MPU-Lage der
ISP-Blöcke nach dem Einschalten; Folgen fehlender SLC.
