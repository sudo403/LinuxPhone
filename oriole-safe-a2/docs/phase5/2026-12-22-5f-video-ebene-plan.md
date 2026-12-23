# 5f – Zweite Anzeige-Ebene für Videos (DPP L1, NV12/P010) wie Android – Portierungsplan

Stand 2026-12-22, nur aus Quelltexten und vorhandenen Messprotokollen erarbeitet (kein Gerätezugriff, nichts gebaut, kein Kernelcode geschrieben).
Kernel-Bezug: `linux-gs101`, HEAD `6128a6d38` (`v7.3.9-r329`); auf dem Handy läuft r330. r331 gehört dem Videocodec (`docs/video/2026-12-22-mfc-treiber.md:4`), dieser Plan beginnt also mit der danach nächsten freien Nummer. Am Codec wird gerade weitergearbeitet, Zeilenangaben zu `M/` können sich verschieben.

Kennzeichnung: **[B]** = aus Quelltext/Protokoll belegt (Datei:Zeile), **[V]** = Vermutung/Schluss, am Gerät oder im Betrieb zu prüfen.

Pfade: `P/` = `quellen/display/samsung/`, `C/` = `quellen/display/samsung/cal_9845/`, `D/` = `quellen/devices-gs101/dts/`, `K/` = `/home/user/Projekte/oriole/linux-gs101/`, `G/` = `K/drivers/gpu/drm/gs101/`, `M/` = `/home/user/Projekte/oriole/.wt/linux-mfc/drivers/media/platform/samsung/gs101-mfc/`, `W/` = KWin `v6.8.4` `src/` (invent.kde.org), `H/` = AOSP `hardware/google/graphics/gs101` (`main`, `da05cbde329a`) und `…/common`.

## 0. Kurzfassung

- **Anlass:** Der Videocodec liefert NV12/P010 als DMA-BUF, das Bild geht aber über die GPU. Firefox 1080p60 am Bildschirm: Ruhe 505 mW, mit MFC 1851–1913 mW, in Software 2618–2623 mW (`docs/video/2026-12-22-mfc-treiber.md`). Android gibt das Video direkt an einen DPP-Kanal.
- **Kanal: L1** (`VGRFS0`), Androids erste Wahl für YUV. Er hängt wie die Oberfläche (L0) an Port 0 und `sysmmu_dpu0`; beides läuft schon. L3 (eigener Port, `sysmmu_dpu1`) ist die Reserve.
- **Der Hardware-Teil ist überschaubar und aus Androids Quellen belegt:** zwei Adressen, Format, Beschneidung, feste Farbmatrix (601/709/2020/P3, begrenzt/voll), Skalierer (höchstens 4× kleiner, 8× größer, 216 Koeffizienten), Drehung nur für YUV420. Domäne, Taktgatter und SysMMU sind schon in Betrieb; neu sind nur die beiden IRQs von L1 und später Anforderungen an DISP- und Speichertakt.
- **Der schwierige Teil ist KWin, nicht die Hardware.** Zwei Befunde bestimmen den Entwurf:
  1. KWin 6.8.4 legt **nie** einen YUV-Puffer auf eine Ebene ohne `COLOR_PIPELINE`: Für YUV steht immer eine Umrechnung in der Farbkette, und alles außer „keine Umrechnung“ wird nur über diese Eigenschaft angenommen. `COLOR_ENCODING`/`COLOR_RANGE` allein genügen nicht. `KWIN_USE_OVERLAYS=1` reicht also **nicht**.
  2. KWin verteilt Inhalte auf Ebenen, **ohne deren Formate anzusehen**. Mit „Primärebene nur RGB, Zusatzebene nur YUV“ geht höchstens einer der Fälle überlagert/unterlagert und Vollbild-Video nie.
- **Empfehlung (Option B, Abschnitt 6.2):** zwei **gleichartige** DRM-Ebenen (beide RGB und NV12/NV21, veränderbares `zpos` 0–1, Drehung, Alpha); der Treiber wählt den Kanal nach dem Format: RGB → L0, YUV → L1. Dazu je Ebene eine `COLOR_PIPELINE` aus „Fixed Matrix“ (Rückportierung aus Linux 7.4) und „1D LUT“ (EOTF-/OETF-Block des DPP). In KWin dann nur zwei Umgebungsvariablen (`KWIN_USE_OVERLAYS=1`, `KWIN_DRM_USE_COLOR_PIPELINE=1`), **kein KWin-Fork**.
- **Takt:** Mit den heutigen festen Werten (DISP 400, MIF 421, INT 200 MHz) reicht es rechnerisch für 1080p bei 60 Hz hoch und quer und bei 90 Hz quer. 1080p hoch bei 90 Hz braucht DISP 465, 4K quer 465 (60 Hz) bzw. 664 (90 Hz). **4K hochkant geht in Androids Formel nie** und muss abgelehnt werden (dann GPU wie bisher).
- **P010** passt in denselben Kanal, aber KWin behandelt P010 ohne Farbangaben als HDR (PQ/BT.2020). Darum zweite Stufe (Schritt 9).
- **Anwendungen:** Firefox ESR 153 braucht `gfx.webrender.compositor=true`; mpv geht mit `--vo=dmabuf-wayland`; GTK (`GraphicsOffload`) lehnt bei Skalierung 2,75 fast jedes 16:9-Video ab, bei 2,5 ginge Vollbild im Querformat.
- **11 Schritte (0–10).** Bis Schritt 3 liest kein neuer DMA Speicher; der erste Start von L1 ist Schritt 4. Die neue Ebene bleibt bis zum Schluss hinter dem Schalter `gs101_drm.video_ebene` (Vorgabe 0). Die Oberfläche selbst berührt nur der Umbau in Schritt 2, der deshalb allein geflasht und im Alltag geprüft wird.
- **Umfang:** Kernel etwa **2300 Zeilen**, KUnit etwa **500**, Testprogramm und Skripte etwa **700**, zusammen rund **3500** (Aufteilung in Abschnitt 11). Der P010-/HDR-Teil käme mit etwa 250 hinzu.

## 1. Hardware: Kanäle, Ports, IRQs, Takte, Domänen

### 1.1 Kanäle

[B] `D/gs101-drm-dpu.dtsi:18–157`, Bedeutung der Attribut-Bits `:31–32, 150`; IRQ-Nummern `quellen/soc-gs/include/dt-bindings/interrupt-controller/gs101.h:371–383`:

| Kanal | DMA / DPP / HDR | `attr` | Port, SysMMU | IRQ DMA / DPP (SPI) | YUV | Skalierung | Drehung 90° | AFBC | SBWC | HDR |
|---|---|---|---|---|---|---|---|---|---|---|
| **L0** (heute) | 0x1C0B0000 / 0x1C0D0000 / 0x1C0E0000 | 0x50047 | 0, `sysmmu_dpu0` | 354 / 361 | – | – | – | ja | – | HDR10 |
| **L1** | …1000 | 0x50C7F | 0, `sysmmu_dpu0` | 355 / 362 | **ja** | 4× kleiner, 8× größer | **ja** | ja | ja | HDR10+ |
| L2 | …2000 | 0x50047 | 1, `sysmmu_dpu1` | 356 / 363 | – | – | – | ja | – | HDR10 |
| **L3** | …3000 | 0x50C7F | 1, `sysmmu_dpu1` | 357 / 364 | **ja** | wie L1 | **ja** | ja | ja | HDR10+ |
| L4 | …4000 | 0x50047 | 2, `sysmmu_dpu2` | 358 / 365 | – | – | – | ja | – | HDR10 |
| **L5** | …5000 | 0x50C7F | 2, `sysmmu_dpu2` | 359 / 366 | **ja** | wie L1 | **ja** | ja | ja | HDR10+ |
| L12 (Writeback) | 0x1C0BC000 / 0x1C0DC000 | 0x60410 | 2, `sysmmu_dpu2` | 360 / – | schreibt | – | – | – | – | – |

- [B] 0x50C7F = AFBC, BLOCK, FLIP, ROT, CSC, SCALE, HDR, SBWC, HDR10P, IDMA, DPP; 0x50047 = AFBC, BLOCK, FLIP, HDR, IDMA, DPP. L1/L3/L5 tragen zusätzlich `dpp,video`.
- [B] Skalierer-Register nur auf L1/3/5 (`C/regs-dpp.h`, Kommentar „SCL: L1,3,5 only“ vor `DPP_SCL_SCALED_IMG_SIZE`). HDR-Block: L0/2/4 die kleine, L1/3/5 die große Ausführung mit Tonwertabbildung (`C/regs-hdr.h:20–35`).
- [B] Formate der VG-Kanäle: alle 32-Bit-RGB-Varianten, 565, 2101010, NV12, NV21, NV16, NV61, P010, YUV420_8BIT/10BIT (`P/exynos_drm_dpp.c:86–108`). L1 kann also auch RGB.

### 1.2 Takte, Domänen, SysMMU

- [B] **Takte:** Alle DPP-Kanäle teilen sich dieselben fünf Gatter der CMU_DPU; `dpp0` und `decon0` tragen heute schon dieselbe Liste (`K/arch/arm64/boot/dts/exynos/google/gs101.dtsi:2846–2861, 2969–2997`). L1 braucht keinen eigenen Takt.
- [B] **Domäne:** `pd_dpu`, Kind von `pd_disp` (`D/gs101-pm-domains.dtsi:100–121`, unser DT `gs101.dtsi:2543, 2554`).
- [B] **Erreichbarkeit von L1–L5 ist schon belegt:** Bei jedem DPU-Aus/An liest und schreibt `exynos-pd` `RDMA_DYNAMIC_GATING_EN` (0x1C0Bn140) aller sechs Kanäle (`K/drivers/pmdomain/samsung/exynos-pd-gs101-cal.h:110–119`). Der DMA-Registerblock von L1 antwortet also bei eingeschalteter Domäne. Für den DPP-Block (0x1C0D1000) und den HDR-Block (0x1C0E1000) gilt das noch nicht: [V].
- [B] **SysMMU:** `sysmmu_dpu0` bedient L0 und L1 und ist wie bei Android eingestellt (`D/gs101-sysmmu.dtsi:185–247`, unser DT `:2873–2936`). Kunde ist der DECON mit allen drei SysMMUs (`gs101.dtsi:2969–2997`); jede Abbildung gilt damit schon für L1 und auch für L3/L5.
- [B] **IRQs:** Unser Treiber fordert DMA-/DPP-IRQs nicht an und maskiert sie (`G/gs101_decon_seq.c:233–249`). Android fordert sie an und wertet Deadlock, Lesefehler und Konfigurationsfehler aus (`P/exynos_drm_dpp.c:1122–1195`). Für L1 sollen sie ab Schritt 4 an sein, dort entstehen neue Fehlerarten.

### 1.3 Androids Zuordnung

- [B] `H/…/ExynosHWCModule.h:107–126`: GF0 = L0, **VGRFS0 = L1**, GF1 = L2, **VGRFS1 = L3**, GF2 = L4, **VGRFS2 = L5**.
- [B] Der HWC nimmt für eine Schicht den ersten passenden Kanal der sortierten Liste (`ExynosResourceManager.cpp`, `assignLayer` 1443–1500). Für YUV sind das L1, dann L3, dann L5. [V] Ob ein Produkt-Overlay des Pixel 6 das ändert, ist nicht geprüft.
- **Entscheidung: L1.** Android macht es so, und Port und SysMMU sind durch die Oberfläche erprobt. L3 brächte einen eigenen Port, ändert die nötige DISP-Stufe bei 1080p aber nicht (Abschnitt 4.2). Der Wechsel wäre eine DT-Änderung; der Treiber bekommt die Kanalnummer aus dem Gerätebaum.

## 2. DPP: NV12/NV21/P010, Farbraum, Skalierer

### 2.1 Reihenfolge

[B] `dpp_reg_configure_params` (`C/dpp_reg.c:909–964`): CSC (nur YUV) → Skalierverhältnis und Koeffizienten → Koordinaten → Drehung → Adressen → Block-Modus → Format → Kompression → Deadlock-Zähler. Davor einmal `dpp_reg_init` (`:804–845`).

### 2.2 Register je Bild

| Register | Adresse | Inhalt NV12 | Beleg |
|---|---|---|---|
| `RDMA_SRC_SIZE` | DMA 0x010 | Pufferbreite **in Bildpunkten aus dem Pitch**, Pufferhöhe | `C/regs-dpp.h` |
| `RDMA_SRC_OFFSET` | DMA 0x014 | Beschneidung x, y (gerade) | ebenda |
| `RDMA_IMG_SIZE` | DMA 0x018 | gelesene Breite/Höhe (ungedreht) | ebenda |
| `RDMA_BASEADDR_Y8` / `_C8` | DMA 0x040 / 0x044 | Luma / Chroma, je 32 Bit | `C/dpp_reg.c:682–692` |
| `RDMA_IN_CTRL_0` | DMA 0x008 | Format Bits 13:8, Drehung Bits 6:4, Alpha 0xFF, IC_MAX | `C/regs-dpp.h:86–131` |
| `DPP_COM_IO_CON` | DPP 0x038 | Format, Bit 6 = 10 Bit, Bit 7 = Alpha je Bildpunkt | `:732–748` |
| `DPP_COM_IMG_SIZE` | DPP 0x03C | wie `IMG_SIZE`, bei 90°/270° **vertauscht** | `C/dpp_reg.c:745–765` |
| `DPP_COM_CSC_CON` | DPP 0x040 | Farbraum | `C/dpp_reg.c:496–549` |
| `DPP_SCL_SCALED_IMG_SIZE` | DPP 0x200 | Zielgröße, **immer** schreiben (auch 1:1) | `C/dpp_reg.c:745–765` |
| `DPP_SCL_MAIN_H/V_RATIO` | DPP 0x204 / 0x208 | `(Quelle << 20) / Ziel` | `P/exynos_drm_dpp.c:466–472` |
| Koeffizienten | DPP 0x210–0x56C | 216 Werte | `C/dpp_reg.c:551–601` |

| Format | DMA-Code | DPP-Code | bpp für die Bandbreite |
|---|---|---|---|
| NV12 | 25 | 2 (`YUV420_8P`) | 12 |
| NV21 | 24 | 2 | 12 |
| P010 | 29 | 3 (`YUV420_P010`) | 24 (15 + 9 Füllbits) |

[B] `C/regs-dpp.h:95–122, 732–748`, `P/exynos_drm_format.c:184–216`.

- [V] Unsere RGB-Codes weichen von Androids Tabelle ab: gemessen 0/4, Tabelle 3/7 (`G/gs101_hw.c:322–338`, `docs/phase5/2026-10-13-phase5c-registertabelle.md`). Die Ursache ist offen. Für YUV gelten zunächst Androids Codes; NV12 und NV21 unterscheiden sich nur um 1, ein Testbild mit reinem Rot und Blau entscheidet.
- [B] Das 10-Bit-Bit in `IO_CON` kommt bei Android **nicht** aus dem Pufferformat, sondern aus `in_bpc` des CRTC (`P/exynos_drm_dpp.c:976`, `C/dpp_reg.c:766–782`). Bei uns fest 8 Bit; für P010 siehe Schritt 9.

### 2.3 Bildlayout des Videocodecs

[B] `M/gs101-mfc-dec.c:69–78, 1137–1139`: ein DMA-BUF, Pitch = `ALIGN(Breite, 64)`, bei P010 das Doppelte, für Y und C gleich, Luma = Pitch · `ALIGN(Höhe, 16)`, Chroma direkt dahinter. 1080p: Pitch 1920, 1088 Zeilen, Chroma ab 0x1FE000.

- [B] Android schreibt die Stride-Register nur für SBWC (`C/dpp_reg.c:682–742`); für lineares NV12 ist die Pufferbreite zugleich der Stride. Das passt, weil Y und C denselben Pitch haben. **Bedingung für `atomic_check`:** `pitches[0] == pitches[1]`, Breite = Pitch (NV12) bzw. Pitch/2 (P010). Android nimmt hier `fb->width` (`P/exynos_drm_dpp.c:387`); bei uns wäre das bei gepolsterten Puffern falsch.
- [B] `C8` ist frei wählbar, der Abstand Luma–Chroma also beliebig (1080 gegen 1088 Zeilen).
- **Falle:** `drm_fb_dma_get_gem_addr()` rechnet `src_x`/`src_y` schon in die Adresse (`K/drivers/gpu/drm/drm_fb_dma_helper.c`). Zusammen mit `RDMA_SRC_OFFSET` würde doppelt beschnitten. Also Basisadresse + `fb->offsets[i]` selbst bilden und nur über `SRC_OFFSET` beschneiden (wie Android).
- [B] Der Dekoder meldet Farbraum und Bereich über V4L2, ohne Angabe ab 577 Zeilen BT.709, sonst BT.601 (`M/gs101-mfc-dec.c:245–323`).

### 2.4 Farbraum

- [B] `DPP_COM_CSC_CON`: Bits 3:2 = 601 / 709 / 2020 / P3, Bit 1 = voller Bereich, Bit 0 = eigene Koeffizienten (`C/regs-dpp.h:756–770`). Für 601, 709, 2020 und P3 nimmt Android auf Lesekanälen die **fest verdrahtete** Matrix (`C/dpp_reg.c:496–549`); ohne Angabe BT.601 begrenzt.
- [V] Die Matrix liefert vollen RGB-Bereich, begrenzt auf 0…1. Prüfung ohne Kamera: Abschnitt 8.2.
- Eigene Koeffizienten werden nicht gebraucht (Tabelle bliebe sonst GPL-Quelle, `:398–494`).

### 2.5 Skalierer

- [B] 7 Koeffizientensätze nach Verhältnis (Grenzen 8/8, 8/7, 8/6, 8/5, 8/4, 8/3; `C/dpp_reg.c:35–40, 551–601`), je 9 Phasen, 8 Abgriffe waagerecht und 4 senkrecht, für Luma und Chroma: 144 + 72 = **216 Schreibzugriffe**. Android schreibt sie nur, wenn sich das Verhältnis ändert (`:603–622`). Tabellen: `P/cal_common/exynos_dpp_coef.h` (GPL-Quelle, darf in den Treiber).
- Unser Folgenpuffer fasst 160 Operationen (`G/gs101_seq.h`, `GS101_SEQ_MAX_OPS`). Die Koeffizienten laufen deshalb als Schleife über eine Tabelle, nicht als Folge.
- **Androids Vergleich „Register hat sich nicht geändert“ reicht bei uns nicht:** Nach Reset oder Domäne aus kann das Verhältnis zufällig dem Reset-Wert entsprechen, während die Koeffizienten fehlen. Der Treiber merkt sich „Koeffizienten gültig“ und löscht das Merkmal bei jedem Reset und jedem Aus.
- [B] Positionen (0x570–0x57C) und ASHE (0x580) schreibt Android nie; wir auch nicht.

### 2.6 Grenzen (`atomic_check`)

[B] `P/exynos_drm_dpp.c:114–155, 657–850`, `D/gs101-drm-dpu.dtsi:44–62`:

| Größe | Grenze für YUV |
|---|---|
| Quelle x, y, Breite, Höhe, Pufferbreite, Pufferhöhe | gerade |
| Quelle Breite × Höhe | 32…4096 × 32…4096 |
| Quelle Höhe bei 90°/270° | höchstens **2160** |
| Ziel | 16…4096, keine Ausrichtung |
| Verhältnis (nach Drehung verglichen) | höchstens 4× kleiner, 8× größer |
| Drehung 90°/270° | nur YUV420 |
| Kompression | keine (nur `LINEAR`) |

Bei uns zusätzlich: Ziel ganz im Bild (keine negativen Koordinaten), beide Adressen samt Größe unter 4 GiB (`G/gs101_hw.c:365–370`, je Ebene), Takt reicht (Abschnitt 4).

### 2.7 Kanal einschalten, abschalten, zurücksetzen

- [B] **Einschalten:** `dpp_reg_init` (`C/dpp_reg.c:804–845`): IRQs, QoS 0x44444444, Taktabschaltung aus, Alpha 0xFF, IC_MAX 0x40, MO 0x40, Zeilenzähler. Unsere `gs101_dpp_init_seq` macht dasselbe, nur mit maskierten IRQs (`G/gs101_decon_seq.c:233–249`).
- [B] **Abschalten im Betrieb:** Fenster aus, dann `dpp_reg_deinit(…, reset = false)`: IRQ-Status löschen und maskieren, **kein Reset** (`P/exynos_drm_decon.c:702–715`, `P/exynos_drm_dpp.c:612–648`, `C/dpp_reg.c:847–894`). Unser heutiger Weg (`G/gs101_dpp.c:251–274`) setzt zurück und gibt die Domäne ab. Das ist nur richtig, weil der DECON dann schon steht. **Für L1 im laufenden Bild wäre das ein Reset mitten im Lesen** und ist verboten.
- [B] **Reset** nur beim DECON-Stopp, wie bei L0: `gs101_decon_may_reset_dpp()` (`G/gs101_decon.c:939–941`, `G/gs101_hw.c:202`).
- [B] Nach einem Reset steht `BASEADDR` auf 0 (Spec 5c, Zeile 206): Der Kanal darf erst in ein Fenster, wenn Adressen und Format geschrieben sind.

## 3. DECON: Fenster, Reihenfolge, Überblendung, Flip

### 3.1 Fenster und Reihenfolge

- [B] Sechs Fenster, jedes wählt über `WINCON` Bits 6:4 einen Kanal (`C/regs-decon.h:519–525`). Höhere Fensternummer liegt oben: Android gibt dem n-ten `zpos` das n-te reservierte Fenster (`P/exynos_drm_decon.c:562–575`).
- [B] Heute: Fenster 5 → L0, `PD_FUNC_COPY`, alle anderen aus (`G/gs101_decon_seq.c:132–143`), vom Bootloader übernommen.
- **Entwurf:** obere Ebene immer Fenster 5, untere Fenster 4. Mit nur einer Ebene bleibt alles wie heute, auch bei der Übernahme vom Bootloader. Abweichung von Android (dort von unten gezählt), nur in der Nummer.

### 3.2 Überblendung

[B] `decon_reg_set_win_bnd_function` (`C/decon_reg.c:1710–1752`), immer `PD_FUNC_USER_DEFINED`:

| Modus | Vordergrund-Faktor | Hintergrund-Faktor |
|---|---|---|
| NONE (unterste Ebene, deckend) | Ebenen-Alpha | 0 |
| PREMULT | Ebenen-Alpha | 1 − (Alpha je Punkt × Ebenen-Alpha) |
| COVERAGE | Alpha je Punkt × Ebenen-Alpha | 1 − dasselbe |

- [B] Unterste Ebene mit vollem Alpha erzwingt NONE (`P/exynos_drm_decon.c:675–676`).
- Unterlagertes Video braucht den **Alpha-Kanal der Oberfläche**: L0 mit `ARGB8888`, `IO_CON` Bit 7 = 1. Bei `XRGB8888` muss Bit 7 = 0 sein, sonst entscheiden die Füllbits. Unser Treiber setzt das Bit schon nach `has_alpha` (`G/gs101_decon_seq.c:252–272`).
- [B] Hintergrund: `BLD_BG_IMG_COLOR` (0x224/0x228) schreibt Android nie, im Dump stehen beide auf 0 (`docs/phase5/2026-10-13-regdump-2.txt:139–140`). [V] Schwarz außerhalb des Videos ist damit gegeben; Schritt 3 prüft es. Ganz ohne Ebene legt Android ein schwarzes Farbfenster (`P/exynos_drm_decon.c:850–867`).

### 3.3 Shadow-Update und Flip

- [B] `gs101_shd_up_req()` fordert nur `GLOBAL | CMP | WIN5` (`G/gs101_hw.c:315–320`). Android fordert **alle sechs** Fensterbits (`C/decon_reg.c:2011–2018`, `SHD_REG_UP_REQ_FOR_DECON` 0x3F), dann GLOBAL und CMP. Für zwei Fenster ist 0x3F Pflicht, auch damit ein **abgeschaltetes** Fenster wirklich verschwindet.
- Beide Ebenen eines Commits werden in einem Schreibzugriff übernommen, Oberfläche und Video wechseln also im selben Bild.
- Flip, Ereignis am Bildanfang, Trigger und Watchdog bleiben unverändert (`G/gs101_decon.c:986–1063`). Zu ändern ist nur die Bereitschaftsprüfung: heute `gs101_dpp_ready(crtc->primary)` (`:1012`), künftig „alle Kanäle des Fensterplans sind eingerichtet“.
- [B] Android wartet vor dem Commit auf das vorige Shadow-Update und maskiert den Trigger (`P/exynos_drm_decon.c:551–560`). Unser Trigger ist nach jedem Bild wieder maskiert (`G/gs101_decon.c`, Kommentar vor dem Entmaskieren im Flush). [V] Reicht auch für zwei Ebenen, weil erst `SHD_REG_UP_REQ` gültig macht; im Belastungstest `overlaps` beobachten.

### 3.4 SRAM, Urgent, DTA

- [B] Android schaltet alle 13 SRAMs ein (0x11111111/0x00011111), wir 4 (0x00001111/0) wie der Bootloader; Urgent und DTA sind bei uns aus, bei Android an (`G/gs101_decon_seq.c:24–38, 101–115`, `C/decon_reg.c:175–203`, Registertabelle 5c).
- Urgent hebt die Priorität am Speicher, wenn der Ausgabepuffer leerläuft. Mit einem Kanal bei 60/90 Hz war das nicht nötig, mit Skalierer und Drehung ist es die Absicherung gegen Bildfehler. Android-Werte in Schritt 6, hinter Schalter.
- [B] Konflikte meldet `INT_EXTRA_RESOURCE_CONFLICT`, Zeitüberschreitung `INT_EXTRA_TIME_OUT` (`G/gs101_regs.h:197–198`); der Treiber zählt sie heute zusammen und merkt sich den letzten Wert (`G/gs101_decon.c:330–331, 573–574`). Ab Schritt 3 getrennt zählen.

## 4. Bandbreite und Takt

### 4.1 Androids Regeln

[B] `P/exynos_drm_bts.c`, Konstanten `D/gs101-drm-dpu.dtsi:235–309` (2 Punkte je Takt, Bus 16 Byte, 65 % Auslastung, 60 % bei Drehung):

1. **DISP-Takt** = Maximum aus Pixelrate (`:179–196`), Bedarf des Skalierers (`:342–414`), Bedarf der Drehung (muss in die Austastlücke von 120 µs passen, `:239–340`) und Buslast des vollsten Ports (`:621–671`), aufgerundet auf 134/267/310/400/465/533/664 MHz.
2. **Speichertakt** (MIF) = max(Gesamt / 16 / 65 %, Echtzeit / 16 / 40 %); **Bustakt** (INT) aus der Spitzenlast je Port (`quellen/soc-gs/drivers/bts/exynos-bts.c:154–274`).
3. **Reihenfolge:** erhöhen **vor** dem Commit, senken **nach** dem Shadow-Update (`:871–925`).

Gerechnet wird mit der Bildrate der Anzeige, nicht der des Videos. Im Command-Mode liest die Hardware nur bei einem neuen Bild; die mittlere Last ist also kleiner, die Spitze gleich.

### 4.2 Ergebnis für unsere Fälle

Mit Androids Formeln nachgerechnet (eigenes Skript, nicht im Repo); Oberfläche immer L0, ARGB, 1080×2400. „Hoch“ = 1080×608, „quer“ = um 90° gedreht auf 1080×1920. Angaben in MHz, bei DISP „Bedarf → Stufe“.

| Video, Lage | DISP 60 Hz | MIF ≥ | INT ≥ (L1 / L3) | DISP 90 Hz | MIF ≥ | INT ≥ (L1 / L3) |
|---|---|---|---|---|---|---|
| nur Oberfläche | 90 → 134 | 107 | 100 | 135 → 267 | 160 | 100 |
| 1080p NV12 hoch | 285 → 310 | 234 | 155 / 100 | 428 → **465** | 350 | 200 / 100 |
| 1080p NV12 quer | 267 → 267 | 219 | 155 / 100 | 267 → 267 | 273 | 155 / 100 |
| 1080p P010 hoch | 285 → 310 | 360 | 200 / 155 | 428 → **465** | 540 | 332 / 200 |
| 1080p P010 quer | 267 → 267 | 332 | 200 / 155 | 267 → 267 | 385 | 200 / 155 |
| 4K NV12 hoch | 1141 → **unmöglich** | 613 | 332 / 332 | 1712 → **unmöglich** | 920 | 533 / 465 |
| 4K NV12 quer | 405 → **465** | 332 | 200 / 155 | 664 → **664** | 401 | 200 / 155 |
| 4K P010 quer | 405 → **465** | 557 | 332 / 267 | 664 → **664** | 642 | 332 / 267 |

### 4.3 Was wir heute setzen

- [B] DISP fest 400 MHz (kein Nutzer des ACPM-Takts `disp`, `K/drivers/clk/samsung/clk-acpm.c:56`), MIF mindestens 421, INT mindestens 200 MHz (`docs/phase5/2026-12-14-5e1-90hz-portierungsplan.md:82–83`).
- **Schluss:** Ohne jede Taktänderung gehen rechnerisch alle 1080p-Fälle außer „hoch bei 90 Hz“. Das gilt auch für P010, dort aber knapp (INT genau 200, MIF bis 385 von 421). Den Rest lehnt `atomic_check` bis Schritt 6 ab.
- [B] Bei 24–30 Bildern je Sekunde schaltet `gs101_video_takt()` das Panel ohnehin auf 60 Hz (`G/gs101_hw.c:165–173`). Der Fall „hoch bei 90 Hz“ betrifft damit vor allem 60-fps-Videos.
- 4K hochkant bleibt bei der GPU. Android hat dieselbe Grenze.

### 4.4 Entwurf

- Reine Rechenfunktion `gs101_bts_bedarf(Ebenen, Hz) → {disp, mif}` (KUnit gegen die Tabelle oben).
- `atomic_check` lehnt ab, was über der höchsten erlaubten Stufe liegt: bis Schritt 6 die aktuellen 400 MHz, danach 664.
- **DISP** nur über den ACPM-Takt `disp` und nur mit Werten der Tabelle. Nie an der Firmware vorbei in CMU_TOP (Regel aus dem Kamera-Reset, CLAUDE.md).
- **MIF** über `gs101_mif_anfordern()` mit neuer Quelle `GS101_MIF_DPU` (`K/include/linux/soc/samsung/gs101-mif.h`). INT zieht der Regler selbst mit (`K/drivers/soc/samsung/gs101-mif.c:84–92`). **Nie MIF ohne INT erhöhen:** hoher Speichertakt mit INT 200 hat das Handy hart zurückgesetzt (`:22–27`).
- Aus `mif_int_map` folgt: Für INT 332 muss MIF mindestens 1716 MHz angefordert werden. Betroffen sind 4K P010 und 1080p P010 hoch bei 90 Hz über L1; das kostet Strom, L3 wäre dort günstiger. Für NV12 reicht überall INT 200, außer im abgelehnten Fall.
- `gs101_mif_anfordern()` darf nicht schlafen, der ACPM-Takt schon. DISP deshalb in `commit_tail` vor `commit_planes` setzen, nicht im IRQ; gesenkt wird aus einer Arbeit nach dem Flip.

## 5. Hibernation, Domänen, Systemschlaf, SysMMU, Übernahme

| Thema | Heute | Änderung |
|---|---|---|
| **Domänen-Referenz** | DPP hält seine eigene, solange er an ist (`G/gs101_dpp.c:232–240, 273`) | L1 hält die Referenz ab dem ersten Bild bis zum **DECON-Stopp**, nicht nur bis „Ebene aus“. Takte sind gemeinsam, es kostet nichts, und kein Registerzugriff trifft eine stromlose Domäne |
| **Hibernation** (50 ms Stillstand) | jeder Commit schiebt den Zeitgeber auf (`G/gs101_decon.c:635–638`, `G/gs101_hiber.c:48`) | Video ab etwa 24 Bildern je Sekunde (41,7 ms) hält die Anzeige wach, wie bei Android. Pausiertes Video geht in die Hibernation; beim Verlassen müssen **alle** Kanäle samt Koeffizienten und LUT neu geschrieben werden |
| **Eintritt** | DECON-Stopp, dann Reset aller Ebenen (`G/gs101_decon.c:871–944`) | Schleife über Kanäle statt über DRM-Ebenen |
| **Display aus, Systemschlaf** | derselbe Weg; `suspend_late`-Reihenfolge über Geräte-Link (`G/gs101_dpp.c:276–300, 397–418`) | L1 bekommt denselben Link DPP → DECON |
| **deep** | DPU/DISP stromlos, danach volle Init | nichts Neues. DISP- und MIF-Anforderung vor dem Schlaf zurücknehmen |
| **SysMMU** | Übersetzung an, alle drei beim DECON (Plan 5e.3) | keine Änderung am Treiber. Importierte, verstreute Puffer liegen zusammenhängend unter 4 GiB; genau das braucht NV12 aus dem Codec. Ohne Übersetzung (`samsung_iommu.durchlass=1`) scheitert der Import, dann GPU |
| **SysMMU-Fehler** | Ausgabe prüft nur L0 mit 4 Byte je Punkt (`G/gs101_hw.c:379–384`, `G/gs101_decon.c:679`) | je Kanal und Format, Luma und Chroma getrennt |
| **Übernahme vom Bootloader** | L0 wird geprüft und übernommen (`G/gs101_dpp.c:490–497`) | L1 ist beim Start aus und wird nicht übernommen. Beim Probe nur der Zustand „aus“, kein Zugriff |

- [B] Beim DPU-Aus sichert `exynos-pd` für L1 nur `DYNAMIC_GATING`; alles andere schreibt unsere Init neu. Sicherheitsregister setzt EL3 nach dem Einschalten wieder her (Spec 5d.2, Zeile 29). [V] Für L1 noch nicht gelesen (Schritt 1).

## 6. DRM-Seite und KWin

### 6.1 Was KWin 6.8.4 verlangt

1. [B] **Schalter:** Zusatzebenen nur mit `KWIN_USE_OVERLAYS=1`, in Veröffentlichungen sonst aus (`W/backends/drm/drm_output.cpp:368–380`), und nur mit **einem** Bildschirm (`drm_gpu.cpp:931–941`).
2. [B] **YUV braucht `COLOR_PIPELINE`.** `ColorPipeline::create` hängt für YUV immer eine Umrechnung an (`W/core/colorpipeline.cpp:78–86`), `isIdentity()` verlangt eine leere Kette (`:440–443`), und `EglGbmLayer::earlyScanoutChecks` lehnt alles andere ab, wenn keine Pipeline der Ebene passt (`W/backends/drm/drm_egl_layer.cpp:107–118`). Der Zweig für `COLOR_ENCODING`/`COLOR_RANGE` (`drm_pipeline.cpp:338–355`) wird für YUV nie erreicht. In 6.7 gab es diese Umrechnung in der Kette noch nicht.
3. [B] Die Pipeline benutzt KWin nur mit `KWIN_DRM_USE_COLOR_PIPELINE=1` (`drm_gpu.cpp:61, 207`). Der Kern blendet dann `COLOR_ENCODING`/`COLOR_RANGE` für diesen Client aus (`K/drivers/gpu/drm/drm_mode_object.c:429–443`).
4. [B] **Zuteilung ohne Formate** (`W/compositor.cpp:592–675`): Kandidaten von oben nach unten auf Ebenen nach absteigendem `zpos`; die Primärebene muss immer benutzt sein. Schlägt der Testcommit fehl, folgt die GPU (`:941–981`), das Bild bleibt also richtig.
5. [B] **Kandidat** wird eine Fläche mit DMA-BUF, die schneller als alle 50 ms wechselt oder deckend den ganzen Bildschirm füllt (`W/scene/workspacescene.cpp:263–280`). Liegt etwas darüber oder schneiden **abgerundete Ecken** hinein, wird sie **unterlagert**: Die Oberfläche bekommt ein Loch und muss `ARGB8888` sein (`:289–389`, `compositor.cpp:715–720`). Sonst wird sie überlagert. Effekte oder Deckkraft unter 1 schließen sie aus.
6. [B] **Quellrechteck ganzzahlig** (`drm_egl_layer.cpp:119–124`), Alpha und `pixel blend mode` „Pre-multiplied“, `zpos` nur, wenn veränderbar (`drm_pipeline.cpp:285–293`).
7. [B] **Querformat:** Die Oberfläche rendert KWin selbst gedreht, L0 braucht keine Drehung. Für das Video verlangt KWin die passende Drehung an der Ebene; `Rotate90` wird zu DRM `rotate-270` und umgekehrt, weil DRM gegen den Uhrzeigersinn zählt (`drm_plane.cpp:273–295`, `drm_pipeline.cpp:261–276`).
8. [B] **Nachtlicht oder ICC-Profil** erzwingen einen Zwischenpuffer, dann gibt es gar keine Direktausgabe (`drm_output.cpp:842–849`, `drm_egl_layer.cpp:102–106`). Ebenso die Bildschirmeinstellung „Farbgenauigkeit bevorzugen“ (`drm_egl_layer.cpp:107–110`). Android rechnet Nachtlicht in der Hardware (DQE), das ist ein eigenes späteres Thema.

### 6.2 Optionen für die Ebenen

Die Zuteilung aus 6.1 Punkt 4 habe ich als kleine Nachbildung über alle `zpos`-Bereiche 0…3 durchgerechnet. „Vollbild“ heißt: nur das Video ist sichtbar.

| Option | überlagert | unterlagert | Vollbild | Aufwand |
|---|---|---|---|---|
| A: Primär nur RGB, Zusatz nur YUV | nur eines von beiden | (je nach `zpos`) | **nie** (KWin erzwingt die Primärebene) | klein |
| **B: zwei gleichartige Ebenen, Kanal nach Format** | ja | ja | ja | mittel |
| C: A plus KWin-Fork mit Formatprüfung | ja | ja | ja | klein im Kernel, dauerhaft im Fork |

**Empfehlung B.** Vollbild im Querformat ist der wichtigste Videofall und fällt bei A weg. C bindet uns an KWin; `plasma-mobile-back-gesture` müsste bei jedem Neubau mitziehen.

Entwurf zu B:

- Zwei DRM-Ebenen (Primär, Overlay) mit denselben Eigenschaften. DRM-Ebene und DPP-Kanal sind **nicht** mehr dasselbe Objekt.
- `atomic_check` des CRTC bildet einen **Fensterplan**: je sichtbare Ebene Kanal (RGB → L0, YUV → L1), Fenster (oben 5, unten 4), Lage, Überblendung. Zweimal RGB oder zweimal YUV: `-EINVAL`, KWin fällt auf die GPU zurück. Reine Funktion, gut mit KUnit prüfbar.
- Damit ist auch der Rollentausch sauber: Wechselt KWin von „Oberfläche auf Primär“ zu „Video auf Primär, Oberfläche auf Overlay“, bleiben L0 und Fenster 5 unverändert, nur L1 und Fenster 4 kommen dazu.
- Abweichung von Android: Dort ist jede DRM-Ebene fest ein Kanal, und der HWC kennt die Fähigkeiten. KWin fehlt dieses Wissen, darum entscheidet hier der Treiber.
- Die Regel „ohne Primärebene kein aktiver CRTC“ (`G/gs101_decon.c:605–607`) wird zu „mindestens eine sichtbare Ebene“.
- Später möglich: zweites RGB über L2, zweites Video über L3.

### 6.3 Eigenschaften und Formate

| Eigenschaft | Wert | Bemerkung |
|---|---|---|
| Formate | `XRGB8888`, `ARGB8888`, `NV12`, `NV21`; `P010` ab Schritt 9 | je Ebene gleich |
| Modifier | nur `LINEAR` | [B] meldet der Kern bei leerer Liste schon selbst (`K/drivers/gpu/drm/drm_plane.c:372–374, 415–419, 483–490`). AFBC/SBWC später |
| `zpos` | veränderbar 0…1, Vorgabe Primär 0, Overlay 1 | dazu `mode_config.normalize_zpos = true` (`K/drivers/gpu/drm/drm_atomic_helper.c:1122`) |
| `rotation` | 0/90/180/270 und Spiegelung | 90°/270° nur für NV12/NV21. Für RGB lehnt `atomic_check` anfangs alles außer 0° ab |
| `alpha`, `pixel blend mode` | wie Android (`P/exynos_drm_plane.c:734–741`) | None, Pre-multiplied, Coverage |
| `COLOR_ENCODING`, `COLOR_RANGE` | 601/709/2020, begrenzt/voll | für Testprogramm und andere Compositoren |
| `COLOR_PIPELINE` | Bypass, „Fixed Matrix → 1D LUT“ | siehe 6.4 |

[V] Drehrichtung: Android übersetzt DRM `rotate-90` in `DPP_ROT` = `IDMA_ROT_90` (`P/exynos_drm_dpp.c:396–405`, `P/cal_common/dpp_cal.h:166–178`). Ob dieser Hardwarewert mit oder gegen den Uhrzeigersinn dreht, steht nicht in den Quellen (`halTransformToDrmRot` fehlt im lokalen Auszug). Ein Testbild mit vier verschiedenen Ecken entscheidet, **bevor** KWin die Drehung sieht.

### 6.4 Farbkette

Die vollständige Kette, die KWin für ein SDR-Video verlangt: YUV-Matrix, Begrenzung, BT.1886-Kurve, Skalierung, Umkehrung von Gamma 2,2. [B] Alle geprüften Programme kennzeichnen SDR-Video als BT.1886, KWin mischt in Gamma 2,2 (`W/wayland/colormanagement_v1.cpp:49, 357–358`); der Unterschied ist sichtbar klein (0,50 → 0,47), aber nie „keine Umrechnung“.

| Option | Inhalt | Urteil |
|---|---|---|
| **F1** | Kernel: „Fixed Matrix“ → „1D LUT“ | **empfohlen**, passt genau zur Hardware |
| F2 | KWin-Änderung (etwa 60–100 Zeilen): YUV-Schritt weglassen, wenn `COLOR_ENCODING` vorhanden, BT.1886 ≈ Gamma 2,2 dulden | dauerhafter Fork, Rückfall, falls F1 scheitert |
| F3 | nur „Fixed Matrix“ | reicht nur für Videos ohne Kurvenangabe, etwa Firefox ESR 153 |

- [B] „Fixed Matrix“ gibt es in Linux erst ab 7.4 (`include/drm/drm_colorop.h`, `drm_plane_colorop_fixed_matrix_init`), nicht in 7.3.9. KWin 6.8.4 kennt sie samt denselben Aufzählungsnamen (`W/backends/drm/drm_colorop.cpp:1058–1109, 1136–1143`). Rückportierung: ein überschaubarer Commit im DRM-Kern, der mit 7.4 entfällt.
- [B] KWins „1D LUT“ fasst mehrere Schritte in einer Tabelle zusammen, sobald `SIZE` mindestens 128 ist (`drm_colorop.cpp:443–495`); Begrenzung, Kurven und Faktoren gehen alle hinein. Eine 3×3-Matrix ist nur nötig, wenn das Video andere Grundfarben hat (BT.2020).
- **Abbildung auf die Hardware:** Der HDR-Block besteht aus EOTF (128 Abschnitte, 10 → 16 Bit), 3×3-Matrix und OETF (32 Abschnitte, 16 → 10 Bit) (`C/regs-hdr.h`, `C/hdr_reg.c`). Die **zusammengefasste** Kurve kommt in den EOTF-Block, der OETF-Block bekommt eine Gerade. Mit `SIZE = 129` und Stützstellen `rund(i · 1023 / 128)` entsprechen KWins Werte den Hardware-Stützstellen ohne Umrechnung.
- [V] Dass der Block mit einer so „zweckentfremdeten“ Kurve richtig rechnet, ist aus den Registerbeschreibungen erschlossen. Prüfung in Schritt 8 mit dem Farbmesser aus 8.2.
- Beide Schritte **müssen** `BYPASS` haben: KWins `FixedMatrix::bypass()` greift sonst auf eine fehlende Eigenschaft zu (`drm_colorop.cpp:1106–1109`).
- Die Pipeline gehört zur DRM-Ebene. Liegt auf der Ebene RGB (L0), gilt nur „alles umgangen“, sonst `-EINVAL`.

### 6.5 Anwendungen

| Anwendung | Liefert eine Subsurface? | Zu tun |
|---|---|---|
| **Firefox ESR 153** (installiert) | [B] ja, aber `gfx.webrender.compositor` steht auf GTK auf `false`; aktueller Hauptzweig: `true` | Einstellung setzen und Firefox neu starten. Kennzeichnet nur die Matrix, keine Kurve |
| **mpv** `--vo=dmabuf-wayland` | [B] ja: Video-Subsurface, OSD als zweite darüber, schwarzer 1×1-Hintergrund, Drehung über `buffer_transform` | mit OSD unterlagert, ohne OSD Vollbild |
| **GTK `GraphicsOffload`** (Showtime, Snapshot) | [B] nur, wenn das Ziel logisch **und** in Gerätepunkten ganzzahlig ist (`gdksubsurface-wayland.c:403–420, 581–615`) | bei Skalierung 2,75 (Plasma heute) praktisch nie |

- Gerechnet für 16:9: im Querformat (1920×1080 auf 2400×1080) bei 2,75 → 698,2 × 392,7 logisch, abgelehnt; bei 2,5 → 768 × 432 ab x = 96, **angenommen**. Hochkant (1080 × 607,5) ist es bei keiner Skalierung ganzzahlig, weil 607,5 Gerätepunkte nötig wären. Die Skalierung ist eine Entscheidung des Nutzers.
- [B] KWin selbst rundet das Zielrechteck auf Gerätepunkte (`W/scene/workspacescene.cpp`, `mapToDevice`); nur die Quelle muss ganzzahlig sein.
- [V] Phosh (phoc/wlroots) nutzt keine Zusatzebenen; dort ändert sich nichts.

### 6.6 Gemessen: KWin 6.8.4 am Gerät (r936, 2026-12-22)

Vollbild-Video per `waylandsink` (NV12 1920×1080, bt1886), KWin mit beiden Variablen, mit gdb und `kwin-dbg` verfolgt (`tools/video-ebene/kwin-scanout.py`):

1. KWin nimmt das Video als einzigen Kandidaten und legt es auf die **Primärebene**; unser Treiber teilt ihr dafür den Kanal L1 zu. Das passt so.
2. **KWin lehnt die Farbkette ab.** Verlangt wird YUV 709 → BT.1886 (0,01/100 nit) → **Matrix: Faktor 2 und Versatz −0,01** → Begrenzung → Umkehrung Gamma 2,2 (0,01/200 nit). Der Versatz ist der Schwarzpunkt-Ausgleich; einen reinen Faktor nimmt die 1D-Tabelle an, eine Matrix nie, auch wenn sie die Kanäle nicht mischt (in KWin als TODO vermerkt, im Hauptzweig unverändert). Der Schwarzwert 0,01 ist fest eingetragen, eine Einstellung hilft nicht. Abhilfe: Fork `kwin` mit einem kleinen Patch in `drm_colorop.cpp` (Option F2, aber viel kleiner als dort geschätzt).
3. **Plasma-Skalierung 2,75:** Die logische Breite 393 ergibt 1081 Pixel. Der DRM-Kern schneidet einen Pixel ab, das Quellrechteck wird gebrochen, der Treiber lehnte es ab („fractional source“). Wird im Treiber behoben; die Skalierung darf bleiben.
4. Gegenprobe mit im Speicher ersetzter Matrix und Skalierung 2,5: Das Video läuft über L1, 60 Bilder je Sekunde, Kurve an, nichts abgelehnt.

Frage 5 aus 10.2 ist damit beantwortet: KWin nimmt „Fixed Matrix → 1D LUT“ an, sobald die Tabelle den Versatz aufnehmen darf. Frage 4: Die Kurve stimmt auf höchstens 2 von 1023 (`lut`, r936).

### 6.7 Gemessen: Kernel r937 mit KWin-Fork (2026-12-22)

Summe der PMIC-Kanäle (ODPM), Bildschirm an, am Kabel, H.264 1080p60 im Vollbild über `waylandsink`:

| Fall | mit Ebene | nur GPU |
|---|---|---|
| hochkant, je 3 Läufe | 810 / 920 / 819 mW | 1372 / 1395 / 1604 mW |
| quer (links und rechts gedreht) | 1010–1045 mW | – |
| 4K60 HEVC quer | rund 1330 mW | – |
| 4K60 HEVC hochkant | abgelehnt, DISP bräuchte 1141 MHz (Android hat dieselbe Grenze) | rund 1600 mW |

- Im Mittel 850 statt 1457 mW, also 42 % weniger. Die GPU ist während des Videos ganz aus, die CPU braucht 2,4 statt 6,6 %.
- Die Leisten von Plasma liegen dabei auf L0 über dem Video; das kostet keine GPU-Zeit, solange sie sich nicht ändern.
- Bei 4K quer läuft DISP mit 664 MHz, ohne Fehler.

### 6.8 Firefox auf der Video-Ebene (2026-12-22)

Firefox ESR 153 braucht `gfx.webrender.compositor=true` **und** `gfx.webrender.compositor.force-enabled=true`. Drei Dinge
hoben den Gewinn zuerst auf:

| Ursache | Abhilfe | Wirkung |
|---|---|---|
| KWin zeichnet die Oberfläche neu, obwohl sich nur das Video ändert | Fork `kwin` r105, Patch 9002 | GPU-Zeit von KWin 0 statt rund 60 ms/s |
| `panfrost` weckt die GPU bei jedem Einblenden eines Videopuffers (rund 240×/s) | Zweig `panfrost-idle`, `6f941cddf` | GPU 50–360 statt rund 1040 ms/s an |
| Taktwechsel warten auf die Firmware | `docs/e/2026-12-22-cpu-takt-ohne-warten.md` | 27 % weniger Gesamtstrom, noch nicht freigegeben |

Hochkant im Vollbild, H.264 1080p, je zwei Läufe:

| Kernel und KWin | mit Ebene | ohne Ebene |
|---|---|---|
| r937, KWin r103 | 2083 / 2105 mW | 2264 / 2041 mW (kein Unterschied) |
| r937, KWin r105, eingelaufenes Profil | 1312 / 1393 mW | 1715 / 1557 mW (17 % weniger mit Ebene) |

- **Messfalle:** Ein frisches Profil richtet zuerst uBlock ein (bis 45 % CPU). Vergleiche nur mit eingelaufenem Profil; die
  beiden Zeilen oben sind untereinander deshalb nicht vergleichbar.
- **Messfalle:** Firefox schreibt die Einstellungen nach `prefs.js`. Zum Ausschalten dort ebenfalls löschen, sonst ist „aus“
  in Wahrheit „an“.

## 7. Umbau im Treiber

| Datei | Änderung |
|---|---|
| `gs101_plane.c` (neu) | zwei DRM-Ebenen, eigener Ebenenzustand (Kanal, Fenster), Eigenschaften, `atomic_check` |
| `gs101_vg.c`, `gs101_vg_coef.h` (neu) | Formate, CSC, Skalierer, Prüfung der Grenzen, Registerfolgen; reine Funktionen |
| `gs101_bts.c` (neu) | Bedarf rechnen, DISP/MIF anfordern, vor und nach dem Commit |
| `gs101_color.c` (neu) | Pipeline-Objekte, LUT auf EOTF/OETF |
| `gs101_dpp.c` | von „Ebene“ zu „Kanal“: Probe für L0 und L1, Init, Commit, Aus ohne Reset, Stopp mit Reset, IRQs, debugfs mit Kanalnummer |
| `gs101_decon.c`, `_seq.c`, `_hw.c` | Fensterplan schreiben, `SHD_REG_UP_REQ` 0x3F, Prüfung `:605–607` und `:1012`, Schleife über Kanäle beim Stopp, CRC |
| `gs101_drm_drv.c` | `normalize_zpos`, BTS in `commit_tail` (`:257`) |
| `gs101_regs.h` | es fehlen CSC, SCL, HDR, `CONFIG_ERR_STATUS` 0x740, `MST/SLV_SECURITY` 0x200/0x204, `DPP_COM_TZPC` 0x034, CRC 0x080–0x08C |
| `gs101.dtsi`, Bindung | Knoten `dpp1` (0x1C0B1000, 0x1C0D1000, 0x1C0E1000, SPI 355/362), Kanalnummer; `disp`-Takt am DECON |
| DRM-Kern | „Fixed Matrix“ aus 7.4 |

## 8. Prüfen ohne den Nutzer

### 8.1 Mittel

- **RAM-Start** mit Rettungsmarke, SSH über USB; `systemctl stop greetd`, dann eigenes DRM-Programm (so schon für 90 Hz gemacht, `docs/phase5/2026-12-14-5e1-90hz-portierungsplan.md:391`).
- **Testprogramm** `tools/ebene/ebene-test.c`: legt per Atomic-API RGB- und NV12-Testbilder auf beide Ebenen, mit Beschneidung, Größe, Drehung, `zpos`, Alpha; Puffer aus Dumb-Buffern (linear, zusammenhängend).
- **Zähler:** `frame_count`, `overlaps`, EXTRA-IRQs, Watchdog, SysMMU-Fehler, neu Konfigurationsfehler je Kanal.
- **Testmuster ohne Speicher:** Android hat ein eingebautes DMA-Muster (`DMA_BIST`, `C/dpp_reg.c:168–190, 961–963`), brauchbar, um L1 → Fenster → Bild zu prüfen, ohne dass der DMA eine Adresse liest [V].

### 8.2 CRC als Messgerät

[B] Der DECON bildet am Ausgang zu DSIM0 je Farbkanal eine Prüfsumme: `DSIMIF_CRC_CON` Bit 0, Daten in 0x84/0x88/0x8C (`C/regs-decon.h:764–767, 782`, `C/decon_reg.c:2293–2309`). Unser Port nutzt das noch nicht. Writeback (L12) gibt es in der Hardware, wäre aber ein eigener Treiberteil; die CRC reicht.

- **Geometrie:** Schwarz-weißes Muster einmal als NV12 über L1 (Y 16/235, C 128) und einmal als RGB über L0 → gleiche CRC heißt gleiche Lage, Beschneidung, Drehung, Reihenfolge.
- **Farbmesser:** Einfarbiges Bild über L1, danach einfarbige RGB-Bilder über L0 rund um den Sollwert, bis die CRC passt. So lässt sich der **genaue** RGB-Ausgabewert von CSC und LUT bestimmen, ohne Kamera.
- [V] Voraussetzung: CRC ist bei gleichem Bild von Bild zu Bild gleich, Dithering ist aus. Schritt 3 prüft das zuerst mit L0 allein. Die CRC liegt hinter der DSC-Kompression, taugt also nur für „gleich/ungleich“.

### 8.3 KUnit

Wie bisher (heute 56 Fälle), neu etwa 30:

- Registerfolge für NV12/NV21/P010 gegen feste Sollwerte, 1:1, skaliert, beschnitten, 90°/270°.
- Wahl des Koeffizientensatzes an allen sechs Grenzen; „Koeffizienten gültig“ nach Reset.
- Grenzen aus 2.6, je ein Fall knapp darunter und darüber; ungleiche Pitches; Adresse über 4 GiB je Ebene.
- Fensterplan: alle Kombinationen aus Primär/Overlay, RGB/YUV, `zpos`; Rollentausch.
- Überblendwerte; `SHD_REG_UP_REQ`; Folge für **eine** Ebene bleibt bis auf die bewussten Änderungen gleich.
- BTS gegen die Tabelle in 4.2; Reihenfolge „erhöhen vor, senken nach“.
- LUT: 129 Werte → Register, Gerade im OETF.

## 9. Umsetzungsplan

Jeder Schritt ist ein eigener Kernelstand, zuerst nur im RAM. Regeln für alle: Zugriff auf L1 nur über den Treiber bei eingeschalteter Domäne, nie per `/dev/mem`; vor RAM-Starts Rettungsmarke setzen.

### Schritt 0 – Vorarbeit ohne Gerät

- **Inhalt:** Rechenfunktionen und KUnit (VG-Folgen, Grenzen, Fensterplan, BTS). Testprogramm auf dem PC. Optional KWin 6.8.4 gegen `vkms` eines Linux 7.4: `vkms` hat dort „Fixed Matrix“ und NV12, damit lässt sich Befund 1 aus 6.1 ohne Handy bestätigen [V]; veränderbares `zpos` fehlt `vkms` in 7.3.9.
- **Risiko:** keins. **Abnahme:** KUnit grün, Android-Werte zeilenweise verglichen.

### Schritt 1 – L1 nur lesen

- **Änderung:** DT-Knoten `dpp1`, Probe ohne Schreibzugriff, debugfs-Datei liest **einzelne benannte** Register bei gehaltener Domäne: `RDMA_ENABLE`, `RDMA_IRQ`, `RDMA_IN_CTRL_0`, `BASEADDR_Y8`, `MST/SLV_SECURITY`, `CONFIG_ERR_STATUS`, `DPP_COM_TZPC`, `DPP_COM_IO_CON`; danach in eigenem Lauf ein Register des HDR-Blocks, `COM_CTRL` (0x1C0E1004).
- **Risiko:** Hänger bei einem nicht vorhandenen Register. Die DMA- und DPP-Register liest auch Android (Dump `C/dpp_reg.c:1094–1161`). Den HDR-Block gibt Android nicht aus; `COM_CTRL` liest es beim maskierten Schreiben (`C/hdr_reg.c:43–49`), die Versionsnummer (0x0) nie. Darum nur `COM_CTRL`.
- **Abnahme:** `MST/SLV_SECURITY` = 1 und `TZPC` = 1 (nicht sicher) wie bei L0, **auch nach Display aus/an und nach deep**. Steht dort 0, liest der DMA nicht: Halt, erst klären.
- **Notschalter:** Knoten `status = "disabled"`.

### Schritt 2 – Umbau ohne neue Funktion

- **Änderung:** Ebene, Kanal und Fensterplan trennen; Overlay-Ebene nur mit `video_ebene=1` anbieten; `SHD_REG_UP_REQ` 0x3F.
- **Risiko:** Rückschritt bei der Oberfläche (Flip, Hibernation, Übernahme vom Bootloader).
- **Abnahme:** KUnit-Folge für eine Ebene unverändert, 60/90 Hz, Hibernation, 50× Display aus/an, 5× deep, Zähler ohne neue Fehler. **Danach flashen und einen Tag benutzen**, bevor es weitergeht.
- **Notschalter:** Slot-Rückfall, `video_ebene=0`.

### Schritt 3 – Zwei Fenster, noch ein DMA

- **Änderung:** CRC in debugfs; `USER_DEFINED`-Überblendung; Fenster 4 als **Farbfenster** (`WIN_MAPCOLOR_EN`, kein Speicherzugriff), Fenster 5 Oberfläche mit Loch.
- **Risiko:** gering, nur DECON-Register, die Android genauso schreibt.
- **Abnahme:** CRC stabil; `COPY` und `USER_DEFINED` ergeben dieselbe CRC; Farbe erscheint nur im Loch; Hintergrund schwarz; kein `RESOURCE_CONFLICT`.
- **Notschalter:** `video_ebene=0`.

### Schritt 4 – Erstes Bild über L1

- **Änderung:** L1-Init, NV12 1:1, 60 Hz, IRQs von L1 an, SysMMU-Fehlerausgabe je Kanal. Reihenfolge: DMA-Muster (falls brauchbar), einfarbig, Schachbrett, NV12 gegen NV21, Beschneidung.
- **Risiko:** der **erste neue DMA**. Falsche Adresse → SysMMU-Fehler (wird gemeldet); falsche Größe → Lesen über das Bild hinaus. Deshalb Puffer mit Rand und nur bei eingeschalteter Übersetzung, sonst lehnt `atomic_check` YUV ab.
- **Abnahme:** CRC gleich der RGB-Fassung, 10 000 Flips ohne Fehler, 1000× Ebene an/aus im laufenden Bild (**ohne** Reset), überlagert und unterlagert.
- **Notschalter:** `video_ebene=0` zur Laufzeit (lehnt YUV ab, nächstes Bild über die GPU).

### Schritt 5 – Farbmatrix, Skalierer, Drehung

- **Änderung:** CSC über `COLOR_ENCODING`/`COLOR_RANGE`, Verhältnisse, Koeffizienten, 0/90/180/270 und Spiegelung. `atomic_check` begrenzt auf DISP 400 MHz.
- **Risiko:** Leerlaufen des Ausgabepuffers bei zu wenig Takt (Streifen, im schlimmsten Fall steht der DECON, dann greift der Watchdog).
- **Abnahme:** Farbmesser für 601/709/2020 begrenzt/voll; Drehrichtung mit Vierecken-Bild; 1080p → 1080×608 und gedreht 1:1, je 10 min ohne `TIME_OUT`.
- **Notschalter:** `vg_skalierer=0`, `vg_drehung=0`.

### Schritt 6 – Takte wie Android

- **Änderung:** `gs101_bts.c`, DISP über ACPM, MIF-Quelle DPU, Urgent/DTA und SRAMs nach Android. Erst nur rechnen und anzeigen (`bts=1`), dann anfordern (`bts=2`).
- **Risiko:** DISP-Wechsel bei laufendem Bild ist neu; Spannung führt die Firmware. MIF nur über den Regler.
- **Abnahme:** 1080p hoch bei 90 Hz, 4K quer bei 60/90 Hz; 1000 Stufenwechsel mit Bild; Rückkehr auf den alten Stand nach Videoende. Ob DISP im Leerlauf **unter** 400 MHz darf (Android: 134/267), getrennt entscheiden, das spart Strom, berührt aber die Oberfläche.
- **Notschalter:** `bts=0` = feste Werte wie heute.

### Schritt 7 – Hibernation, Display aus, Schlaf

- **Abnahme:** Video pausieren (Hibernation nach 50 ms, `pm_genpd_summary` `off-0`), fortsetzen: Bild samt Skalierung sofort richtig (deckt vergessene Koeffizienten auf). Display aus/an während des Videos 100×, deep 10×, USB ab/an, Neustart mit laufendem Video.
- **Risiko:** Registerzugriff bei stromloser Domäne = Hänger. Jeder Pfad (IRQ, debugfs, Fehlerausgabe) prüft vorher den Zustand.
- **Notschalter:** `hibernation=0`, `pd_keep=1` (vorhanden).

### Schritt 8 – Farbkette, KWin, Anwendungen

- **Änderung:** „Fixed Matrix“ rückportieren, Pipeline, EOTF/OETF; in `oriole-plasma` die beiden KWin-Variablen; Firefox-Einstellung.
- **Risiko:** HDR-Block bisher nie benutzt (Schritt 1 liest nur `COM_CTRL`). KWin mit `COLOR_PIPELINE` ist wenig verbreitet; Anzeigefehler sind möglich, Rückweg ist das Entfernen der Variablen.
- **Abnahme ohne Nutzer:** Farbmesser für die BT.1886-Kurve (höchstens 1 Stufe Abweichung bei 8 Bit); mpv und Firefox zeigen laut debugfs L1 aktiv; GPU-Last fällt. **Mit Nutzer:** Farbeindruck, Ecken, Bedienleiste über dem Video, Drehen während der Wiedergabe.
- **Notschalter:** Variablen weg, `vg_lut=0` (Pipeline nicht anbieten).

### Schritt 9 – P010 und HDR (zweite Stufe)

- **Inhalt:** P010 mit 10-Bit-Weg (`IO_CON` Bit 6, DECON `TEN_BPC_MODE`), 3×3-Matrix für BT.2020, Tonwertabbildung.
- [B] KWin nimmt P010 ohne Angaben als BT.2020/PQ (`W/wayland/surface.cpp:300–324`); SDR in 10 Bit geht nur mit Kennzeichnung durch die Anwendung. Android bildet HDR mit dem TM-Block ab (`C/hdr_reg.c:169–216`); dessen Kurven kommen aus dem HWC und wären per REA zu holen. Entscheidung nach Schritt 8.

### Schritt 10 – Vorgabe und Abschluss

- **Abnahme:** Strom wie in der MFC-Notiz (Firefox 1080p60, dazu mpv 24/30/60 fps, hoch und quer) mit und ohne Ebene; eine Nacht Schlafwerte unverändert; dann `video_ebene=1` als Vorgabe.

### Notschalter (Übersicht)

| Schalter | Wirkung | Laufzeit |
|---|---|---|
| `gs101_drm.video_ebene=0` | YUV wird abgelehnt, alles über die GPU | ja |
| `gs101_drm.vg_skalierer=0`, `vg_drehung=0` | nur 1:1 bzw. ungedreht | ja |
| `gs101_drm.vg_lut=0` | keine `COLOR_PIPELINE`, KWin nimmt für YUV die GPU | beim Laden |
| `gs101_drm.bts=0/1/2` | feste Takte / nur rechnen / anfordern | ja |
| `gs101_drm.hibernation=0`, `pd_keep=1` | vorhanden | ja |
| KWin-Variablen entfernen | KWin nutzt nur eine Ebene | Neuanmeldung |
| DT-Knoten `dpp1` `disabled` | L1 ganz weg | Neubau |

## 10. Risiken und offene Fragen

### 10.1 Risiken

| Risiko | Folge | Gegenmittel |
|---|---|---|
| Registerzugriff auf L1 bei stromloser Domäne (Hibernation, IRQ, debugfs) | **Handy hängt** | Referenz bis zum DECON-Stopp, Zustandsprüfung in jedem Pfad, Schritt 7 |
| Unbekanntes Register gelesen (DPP-/HDR-Block von L1) | **Handy hängt** | Schritt 1 einzeln, nur Register aus Androids Dump |
| Sicherheitsregister von L1 = 0 | DMA liest nicht, evtl. SError | vor dem ersten Schreiben lesen, auch nach deep |
| MIF hoch ohne INT | **harter Reset** | nur `gs101_mif_anfordern()` |
| Takt zu niedrig | Streifen, DECON steht | Grenze in `atomic_check`, Urgent/DTA, `TIME_OUT`-Zähler |
| Reset von L1 im laufenden Bild | DECON steht | Aus ohne Reset wie Android |
| Rückschritt bei der Oberfläche durch den Umbau | Alltag betroffen | Schritt 2 allein, einen Tag Alltag |
| KWin-Farbkette ungetestet auf dieser Art Hardware | falsche Farben oder gar keine Direktausgabe | F2 als Rückfall; bis dahin bleibt GPU |
| KWin ändert Zuteilung oder Schalter | Video still wieder über GPU | debugfs-Zeile „L1 aktiv“, Punkt in der Update-Prüfung |
| Koeffizienten/LUT nach Aus vergessen | unscharfes oder falsches Bild | Merkmal „gültig“, Test in Schritt 7 |

**Vor dem ersten Schreiben auf L1 zu lesen:** `RDMA_MST_SECURITY`, `RDMA_SLV_SECURITY`, `DPP_COM_TZPC`, `RDMA_ENABLE` (Leerlauf), `RDMA_IRQ` (Deadlock steht an? dann wie Android einmal Reset, `C/dpp_reg.c:809–812`), `CONFIG_ERR_STATUS`, Fenster 4 `SECURE_CON`.

### 10.2 Offene Fragen

1. Stehen die Sicherheitsregister von L1 auf „nicht sicher“, auch nach deep? (Schritt 1)
2. Dreht `IDMA_ROT_90` mit oder gegen den Uhrzeigersinn? Stimmen NV12/NV21-Codes trotz der Abweichung bei RGB? (Schritte 4, 5)
3. Ist die DSIMIF-CRC stabil und im Command-Mode mit DSC brauchbar? (Schritt 3)
4. Rechnet der EOTF-Block mit einer zusammengefassten Kurve richtig, und wie genau ist er im Dunkeln? (Schritt 8)
5. Nimmt KWin die Kette „Fixed Matrix → 1D LUT“ wirklich an? Aus dem Quelltext ja, ausgeführt wurde es nicht. (Schritt 0 oder 8)
6. Reichen vier SRAMs für zwei Kanäle mit Skalierer, oder braucht es Androids 13? (Schritte 4–6)
7. Verträgt die Anzeige DISP-Wechsel im laufenden Bild, und lohnt Absenken unter 400 MHz? (Schritt 6)
8. **An den Nutzer:** Plasma-Skalierung 2,75 oder 2,5 (nur mit 2,5 nutzen GTK-Programme die Ebene, und nur im Vollbild quer)? Firefox-Einstellung als Vorgabe im Paket? P010/HDR gleich anschließen oder später?

## 11. Umfang (Schätzung)

| Teil | Zeilen |
|---|---|
| Register, VG-Folgen, Prüfungen | 530 |
| Koeffiziententabelle | 140 |
| DRM-Ebenen, Eigenschaften, Fensterplan | 380 |
| Umbau `gs101_dpp.c` | 200 |
| DECON (Fenster, Überblendung, Shadow, CRC) | 300 |
| BTS, DISP-Takt, MIF-Quelle | 250 |
| „Fixed Matrix“ aus 7.4 | 160 |
| Pipeline und LUT | 220 |
| `gs101_drm_drv.c`, Hibernation, DT, Bindung | 100 |
| **Kernel zusammen** | **≈ 2300** |
| KUnit | ≈ 500 |
| Testprogramm und Skripte | ≈ 700 |
| P010/HDR (Schritt 9, zusätzlich) | ≈ 250 |

Zum Vergleich: gs101-drm hat heute 9413 Zeilen. Bis Schritt 7 (Ebene fertig, noch ohne KWin) fallen etwa 1900 Kernelzeilen an.
