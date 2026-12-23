# Phase 5c – Registertabelle Android-CAL vs. Bootloader-Dump (DECON0 / DSC / Fenster / DPP L0)

Stand 2026-10-13. Analyse vor der Spec (Subagent). **Nachtrag:** Die offenen Gerätefragen (Reset-Reichweite, Reset-Werte, CLOCK_CON) beantwortet die Reset-Messung `docs/phase5/2026-10-13-reset-probe/` (Logbuch 18:36); Auswertung in der 5c-Spec, Abschnitt 3.

**Quellen**
- CAL: `kernel/google-modules/display`, Zweig `android17-6.18-gs101`: `samsung/cal_9845/decon_reg.c`, `regs-decon.h`, `dpp_reg.c`, `regs-dpp.h`, `samsung/exynos_drm_decon.c`, `exynos_drm_dpp.c`, `exynos_drm_format.c`, `cal_common/{decon_cal.h,dpp_cal.h,cal_config.h,exynos_panel.h}`, Panel `samsung/panel/panel-samsung-s6e3fc3.c`.
- Android-DT: `kernel/devices/google/gs101`, Zweig `android-gs-raviole-6.1-android16`, `dts/gs101-drm-dpu.dtsi` (decon0, dpp0, dsim0), `gs101-display-timing.dtsi`, `gs101-pm-domains.dtsi`.
- Dump: `docs/phase5/2026-10-13-regdump-2.txt` (Bootloader + Initramfs-Hook `TRIG_CON=0x3061`).

**Konfiguration, aus der die CAL-Werte abgeleitet sind** (Android-DT + Panel-Modus `1080x2400x60`)

| Größe | Wert | Quelle |
|---|---|---|
| out_type / dsi_mode | DSI0, single | decon `connector`, dsim0 |
| op_mode / trig_mode | Command, HW-Trigger | Panel ohne `MIPI_DSI_MODE_VIDEO`, kein `sw_trigger` |
| te_from | **DDI0** (`HW_TRIG_SEL` = 0) | dsim0 `te_from = <0>` |
| DSC | an, `dsc_count` 2, `slice_count` 2, `slice_height` 48, `is_scrv4` 0, **`cfg` = NULL** | Panel `s6e3fc3_modes[].dsc`; kein `drm_dsc_config` im Panel- oder Panel-Drv-Code |
| slice_width (config) | DIV_ROUND_UP(1080, 2) = 540 | `decon_update_dsi_config` |
| Urgent | `rd_en` 1, `rd_hi` 0x800, `rd_lo` 0x400, `rd_wait_cycle` 0x10, `wr_en` 0, `wr_hi/lo` 0 | decon0-DT |
| DTA | `dta_en` 1, `dta_hi` 0x3200, `dta_lo` 0x600 | decon0-DT |
| EWR / PLL_SLEEP / LATENCY_MONITOR | **aus** (`CONFIG_EXYNOS_EWR`, `_PLL_SLEEP`, `_LATENCY_MONITOR` stehen in keinem Kconfig/Kbuild des Display-Moduls; Dump: EWR_CON, PLL_SLEEP_CON, OF_LAT_MON = 0) | Kbuild/Kconfig |
| in_bpc / out_bpc | 8 / 8 | Panel `.bpc = 8` |
| DPP L0 `attr` | 0x50047 = AFBC, BLOCK, FLIP, HDR, IDMA, DPP (kein CSC, kein SCALE, kein ROT) | dpp0-DT |
| rcv_num | `exynos_devfreq_get_domain_freq(DEVFREQ_DISP)` – zur Laufzeit; Dump passt zu **630000** | `dpp_convert_plane_state_to_config` |
| Ebene | zpos 0, Alpha 0xFFFF → hw_alpha 0xFF → `blend = DECON_BLENDING_NONE` (2) | `decon_update_plane` |

Basisadressen: DECON main 0x1C300000 (DT-Größe 0x6000), DECON_WIN 0x1C310000, DECON_SUB 0x1C320000 (0x10000), DECON0_WINCON 0x1C330000, DPU_DMA L0 0x1C0B0000, DPP L0 0x1C0D0000, HDR L0 0x1C0E0000 (nicht im Dump, nicht in unserem DT).

---

## 1. Abläufe (Schreibreihenfolge der CAL, für unsere Konfiguration)

Schreibweise: `RW` = read-modify-write (`cal_write_mask`: `(val & mask) | (alt & ~mask)`), `W` = Schreiben, `P` = Pollen. Adresse im Dump-Format `BLOCK ABS +OFF`.

### 1.1 `decon_reg_init(0)` (aus `_decon_enable_locked`, also bei jedem Einschalten und nach Hibernation)

| # | Funktion | Register | Abs. / +Off | Maske | Wert |
|---|---|---|---|---|---|
| 1 | `decon_reg_set_clkgate_mode(0, 0)` | CLOCK_CON | 0x1C305000 / main +0x5000 | 0x11011111 | 0 (Auto-CG und QACTIVE aus) |
| 2 | `decon_reg_set_sram_enable` | SRAM_EN_OF_PRI_0 | 0x1C300210 / +0x0210 | – (W) | 0x11111111 (SRAM0–7) |
| 3 | 〃 | SRAM_EN_OF_SEC_0 | 0x1C300218 / +0x0218 | W | 0x00001111 (SRAM0–3) |
| 4 | 〃 | SRAM_EN_OF_PRI_1 | 0x1C300214 / +0x0214 | W | 0x00011111 (SRAM8–12) |
| 5 | `decon_reg_set_operation_mode` | GLOBAL_CON | 0x1C300020 / +0x0020 | 0x100 | 0x100 (Command) |
| 6 | `decon_reg_set_blender_bg_size` | BLD_BG_IMG_SIZE_PRI | 0x1C300220 / +0x0220 | W | 0x09600438 (2400 << 16 \| 1080) |
| 7 | (latency monitor) | – | – | – | entfällt (nicht kompiliert) |
| 8 | `decon_reg_set_rd_urgent_enable(1)` | OF_URGENT_EN | 0x1C3002C0 / +0x02C0 | 0x1 | 0x1 |
| 9 | `decon_reg_set_rd_urgent_threshold` | OF_RD_URGENT_0 | +0x02C4 | W | 0x08000400 |
| 10 | `decon_reg_set_rd_wait_cycle` | OF_RD_URGENT_1 | +0x02C8 | W | 0x00000010 |
| 11 | `decon_reg_set_wr_urgent_enable(0)` | OF_URGENT_EN | +0x02C0 | 0x2 | 0 |
| 12 | `decon_reg_set_wr_urgent_threshold` | OF_WR_URGENT_0 | +0x02CC | W | 0 |
| 13 | `decon_reg_set_dta_enable(1)` | OF_DTA_CONTROL | +0x02D0 | 0x1 | 0x1 |
| 14 | `decon_reg_set_dta_threshold` | OF_DTA_THRESHOLD | +0x02D4 | W | 0x32000600 |
| 15 | `decon_reg_init_trigger` | TRIG_CON | +0x0030 | 0x03000011 | 0x00000011 (HW_TRIG_EN, SEL = DDI0, MASK_DECON) |
| 16 | `decon_reg_configure_lcd` → `set_rgb_order(DECON_RGB)` (DSC an → RGB) | OF_PIXEL_ORDER | +0x02A0 | 0x70 | 0 |
| 17 | → `set_data_path`: `clear_dsimif(0, 1)` | DSIMIF1_SEL (nur lesen) | DECON_SUB 0x1C329000 / +0x9000 | – | Wert 4 → kein Schreiben (nur bei 0/1) |
| 18 | → `set_data_path` | DSIMIF0_SEL | 0x1C328000 / +0x8000 | W | 0 (DSIM0) |
| 19 | → `set_data_path` | DATA_PATH_CON_0 | +0x0200 | 0xFF | 0xB1 (DSCC \| DSC1 \| DSC0 \| DSIMIF0) |
| 20 | → `dsc_reg_init(swrst = 0)` → `dsc_reg_set_encoder`: liest DATA_PATH (DSCC = 1), rechnet PPS (Abschnitt 2.3) | – | – | – | – |
| 21 | → je DSC0 und DSC1 (`dsc_reg_config_control`) | DSC_CONTROL_1 | 0x1C320004 / 0x1C321004 | W | 0x00000222 |
| 22 | 〃 | DSC_CONTROL_3 | +0x000C / +0x100C | W | 0x000030B4 |
| 23 | → je DSC (`dsc_reg_set_pps`) | DSC_PPS00_03 … PPS32_35 | +0x0020 … +0x0040 (+0x1000) | W | Tabelle 2.3 |
| 24 | 〃 (cfg = NULL) | DSC_PPS56_59 | +0x0058 | 0xFFFF | 0x0102 |
| 25 | 〃 (`is_scrv4` = 0) | DSC_PPS76_79 / 80_83 / 84_87 | +0x006C/70/74 | W | 0x1AB62AF6 / 0x2B342B74 / 0x3B746BF4 |
| 26 | → `decon_reg_config_data_path_size` | OF_SIZE_0 | +0x0290 | W | 0x096000B4 |
| 27 | 〃 | OF_TH_TYPE | +0x029C | 0x7 | 0x5 (1H) |
| 28 | 〃 | OF_SIZE_1 | +0x0294 | W | 0x000000B4 |
| 29 | 〃 | OF_SIZE_2 | +0x0298 | W | 0x003000B4 |
| 30 | → `decon_reg_per_frame_off` | GLOBAL_CON | +0x0020 | 0x1 | 0 (DECON_EN_F) |
| 31 | `decon_reg_set_splitter` | – | – | – | entfällt (nicht Dual-DSI) |
| 32 | (EWR) | – | – | – | entfällt |
| 33 | `decon_reg_clear_int_all` | DECON_INT_PEND | +0x0070 | 0x00303000 | 0x00303000 (W1C) |
| 34 | 〃 | DECON_INT_PEND_EXTRA | +0x0074 | 0x11 | 0x11 (W1C) |
| 35 | (PLL_SLEEP) | – | – | – | entfällt |

Hinweis: DSC_CONTROL_0, DSC_TZ_CONTROL, PPS36–PPS55, PPS56/57 (oberes Halbwort), PPS60–PPS75, DSIMIF_TE_TIMEOUT_CON schreibt die CAL **nie** (Abschnitt 3).

### 1.2 `decon_reg_set_interrupts(0, 1)` (direkt nach `decon_reg_init`)

| # | Register | +Off | Maske | Wert |
|---|---|---|---|---|
| 1 | `clear_int_all` wie 1.1 #33/#34 | +0x0070/+0x0074 | | |
| 2 | DECON_INT_EN | +0x0060 | 0x00303011 | 0x00303011 (DIMMING_END/START, FRAME_DONE/START, EXTRA, INT_EN) |
| 3 | DECON_INT_EN_EXTRA | +0x0064 | W | 0x00000011 (RESOURCE_CONFLICT, TIME_OUT) |

Abschalten (`en = 0`): `clear_int_all`, dann INT_EN Maske 0x11 → 0.

### 1.3 Ebene: `decon_reg_set_window_control(0, 5, …)` + `decon_reg_update_req_window` (je Commit in `decon_update_plane`)

| # | Funktion | Register | Abs. | Maske | Wert |
|---|---|---|---|---|---|
| 1 | `set_win_plane_alpha(0xFF, 0)` | WIN5 FUNC_CON_0 | 0x1C315004 | 0xFFFF0000 | 0x00FF0000 |
| 2 | `set_win_alpha_mult(AF)` | 〃 | | 0x3 | 0x2 |
| 3 | `set_win_func(PD_FUNC_USER_DEFINED)` | 〃 | | 0xF00 | 0xD00 |
| 4 | `set_win_sub_coeff(PLANE_ALPHA0, ZERO, PLANE_ALPHA0, ZERO)` | WIN5 FUNC_CON_1 | 0x1C315008 | 0x0F0F0F0F | 0x06000600 |
| 5 | | WIN5 START_POSITION | 0x1C31500C | W | 0 |
| 6 | | WIN5 END_POSITION | 0x1C315010 | W | 0x095F0437 |
| 7 | | WIN5 START_TIME_CON | 0x1C31501C | W | 0 |
| 8 | `set_winmap(en = 0)` | WINCON5 CON | 0x1C335000 | 0x2 | 0 |
| 9 | → `set_win_mapcolor(0)` | WIN5 COLORMAP_0 / _1 | 0x1C315014 / 18 | 0x00FF03FF / 0x03FF03FF | 0 / 0 |
| 10 | `config_win_channel(0)` | WINCON5 CON | 0x1C335000 | 0x70 | 0 |
| 11 | `set_win_enable(1)` | WINCON5 CON | | 0x1 | 0x1 |
| 12 | `update_req_window(5)` | SHD_REG_UP_REQ | 0x1C300050 | 0x20 | 0x20 |

(Android wählt das Fenster selbst über `reserved_win_mask`; wir bleiben bei Fenster 5 wie der Bootloader.)

### 1.4 `atomic_flush` (je Commit): `decon_reg_set_bpc_and_dither_path`, `decon_reg_all_win_shadow_update_req`, `decon_reg_start`

| # | Funktion | Register | +Off | Maske | Wert |
|---|---|---|---|---|---|
| 1 | `decon_reg_set_bpc(8)` | GLOBAL_CON | +0x0020 | 0x100000 | 0 |
| 2 | `decon_reg_set_dither_path(false)` | DATA_PATH_CON_0 | +0x0200 | 0x1000 | 0 |
| 3 | `all_win_shadow_update_req` | SHD_REG_UP_REQ | +0x0050 | 0x3F | 0x3F |
| 4 | `decon_reg_start` → `direct_on_off(1)` | GLOBAL_CON | +0x0020 | 0x3 | 0x3 (DECON_EN \| DECON_EN_F) |
| 5 | → `update_req_global` | SHD_REG_UP_REQ | +0x0050 | 0x80100000 | GLOBAL \| CMP |
| 6 | → `clear_int(INT_EN_FRAME_START)` | DECON_INT_PEND | +0x0070 | 0x1000 | 0x1000 |
| 7 | → `wait_run_status_timeout(2 ms)` | GLOBAL_CON | P | bit 4 | = 1 („DECON geht ohne TE in RUN, sobald Shadow-Update angefordert“) |
| 8 | → `set_trigger(UNMASK)` | TRIG_CON | +0x0030 | 0x11 | 0x01 |

Bildstart-IRQ: `set_trigger(MASK)` → TRIG_CON Maske 0x11, Wert 0x10 (entspricht unserem `gs101_trig_con`).

### 1.5 `decon_reg_stop(0, cfg, rst, 60)` (Display aus: `rst` = `needs_modeset` = 1; davor `_decon_reinit_locked`: alle 6 WINCON EN = 0, DPP deinit)

| # | Schritt | Register | Maske | Wert |
|---|---|---|---|---|
| 0 | `_decon_reinit_locked` | WINCON0–5 CON (+0x0000 … +0x5000) | 0x1 | 0 |
| 1 | perframe: `set_trigger(MASK)` | TRIG_CON | 0x11 | 0x10 |
| 2 | `per_frame_off` | GLOBAL_CON | 0x1 | 0 |
| 3 | `update_req_global` | SHD_REG_UP_REQ | 0x80100000 | GLOBAL \| CMP |
| 4 | `wait_run_is_off_timeout` | GLOBAL_CON | P bit 4 = 0 | Zeitlimit DIV_ROUND_UP(15·10⁶, 60·10) = **25 ms** |
| 5 | nur bei Zeitlimit – instant: `set_trigger(MASK)`, `direct_on_off(0)` (GLOBAL_CON 0x3 → 0), `update_req_global`, erneut 25 ms warten | | | |
| 6 | nur wenn 4/5 ok **und** `rst`: `decon_reg_reset` | GLOBAL_CON | bit 28 | 1, P bit 28 = 0 (≤ 2 ms) |
| 7 | `clear_int_all` | INT_PEND / INT_PEND_EXTRA | | W1C |

Danach in `decon_disable_irqs` (vor dem Stopp): `decon_reg_set_interrupts(0)`.

### 1.6 DPP L0: `dpp_reg_init` (in `__dpp_enable`, erste Aktualisierung nach DPP aus)

| # | Funktion | Register | Abs. | Maske | Wert |
|---|---|---|---|---|---|
| 1 | nur falls RDMA_IRQ bit 17 (DEADLOCK): `idma_reg_set_sw_reset` + Pollen | RDMA_ENABLE | 0x1C0B0000 | 0x100 | 0x100, P bit 8 = 0 (≤ 2 ms) |
| 2 | `idma_reg_set_irq_mask_all(0)` | RDMA_IRQ | 0x1C0B0004 | 0xFF6 | 0 |
| 3 | `idma_reg_set_irq_enable` | RDMA_IRQ | | 0x1 | 0x1 |
| 4 | `in_qos_lut(0/1)` | RDMA_QOS_LUT_LOW / HIGH | +0x0130 / +0x0134 | W | 0x44444444 / 0x44444444 |
| 5 | `sram_clk_gate_en(0)` | RDMA_DYNAMIC_GATING_EN | +0x0140 | 0x80000000 | 0 |
| 6 | `dynamic_gating_en_all(0)` | 〃 | | 0x7FFFFFFF | 0 |
| 7 | `set_frame_alpha(0xFF)` | RDMA_IN_CTRL_0 | +0x0008 | 0xFF000000 | 0xFF000000 |
| 8 | `set_ic_max(0x40)` | 〃 | | 0x00FF0000 | 0x00400000 |
| 9 | `set_assigned_mo(0x40)` | RDMA_ENABLE | +0x0000 | 0xFF000000 | 0x40000000 |
| 10 | `dpp_reg_set_irq_mask_all(0)` | DPP_COM_IRQ_MASK | 0x1C0D0014 | 0x3 | 0 |
| 11 | `dpp_reg_set_irq_enable` | DPP_COM_IRQ_CON | 0x1C0D0010 | 0x1 | 0x1 |
| 12 | `dpp_reg_set_linecnt(1)` | DPP_COM_LC_CON | 0x1C0D0020 | 0x3 | 0x1 (LC_EN, Modus 0) |

### 1.7 DPP L0: `dpp_reg_configure_params` (je Commit; Puffer 1080×2400, ein Plane)

| # | Funktion | Register | +Off | Maske | Wert (CAL) |
|---|---|---|---|---|---|
| (vorher) | `dpp_hdr_update` → `hdr_reg_set_hdr(0, false)` u. a. | HDR_LSI_L_COM_CTRL (HDR-Block 0x1C0E0000) | – | ENABLE | 0 – Block nicht im Dump, nicht gemappt |
| 1 | `idma_reg_set_coordinates` | RDMA_SRC_OFFSET | DMA +0x0014 | W | 0 |
| 2 | 〃 | RDMA_SRC_SIZE | +0x0010 | W | f_h << 16 \| **fb->width** = 0x09600438 |
| 3 | 〃 | RDMA_IMG_SIZE | +0x0018 | W | 0x09600438 |
| 4 | `dpp_reg_set_img_size` | DPP_COM_IMG_SIZE | DPP +0x003C | W | 0x09600438 |
| 5 | `idma_reg_set_rotation(0)` (attr FLIP) | RDMA_IN_CTRL_0 | +0x0008 | 0x70 | 0 |
| 6 | `dma_reg_set_base_addr` | RDMA_BASEADDR_Y8 / C8 | +0x0040 / +0x0044 | W | Pufferadresse / 0 (`exynos_drm_fb_dma_addr(fb, 1)`, 1 Plane) |
| 7 | `idma_reg_set_block_mode(false)` (attr BLOCK) | RDMA_IN_CTRL_0 | | 0x1 | 0 |
| 8 | `idma_reg_set_format` | RDMA_IN_CTRL_0 | | 0x3F00 | Android: ARGB8888 → **3**, XRGB8888 → **7** |
| 9 | `dpp_reg_set_bpc(DPP_BPC_8)` | DPP_COM_IO_CON | DPP +0x0038 | 0x40 | 0 |
| 10 | `dpp_reg_set_alpha_type` | 〃 | | 0x80 | ARGB → 0x80, XRGB → 0 |
| 11 | `dpp_reg_set_format(ARGB8888)` | 〃 | | 0x7 | 0 |
| 12 | `idma_reg_set_comp(NONE, rcv)` (attr AFBC) | RDMA_IN_CTRL_0 | | 0x6 | 0 |
| 13 | 〃 | RDMA_RECOVERY_CTRL | +0x0070 | 0x1 | 0 |
| 14 | 〃 | 〃 | | 0xFFFFFFFE | rcv << 1 |
| 15 | `idma_reg_set_deadlock(1, rcv·51)` | RDMA_DEADLOCK_CTRL | +0x0100 | 0x1 / 0xFFFFFFFE | 1 / (rcv·51) << 1 |

### 1.8 DPP L0: `dpp_reg_deinit(0, reset = false)` (Ebene aus / Display aus)

| # | Register | Maske | Wert |
|---|---|---|---|
| 1 | RDMA_IRQ | 0x07FB0000 | 0x07FB0000 (W1C) |
| 2 | RDMA_IRQ | 0xFF6 | 0xFF6 (alle maskiert) |
| 3 | DPP_COM_IRQ_STATUS (DPP +0x0018) | 0x3 | 0x3 (W1C) |
| 4 | DPP_COM_IRQ_MASK | 0x3 | 0x3 |
| 5 | nur `reset = true` (Android nutzt das nie): RDMA_ENABLE bit 8 **und** DPP_COM_SWRST_CON (DPP +0x0004) bit 0 setzen, beide pollen (≤ 2 ms) | | |

---

## 2. Registertabelle: Dump | CAL | Entscheidung

Legende Entscheidung: **CAL** = gleich bzw. CAL-Wert; **BL** = Bootloader-Wert als benannte Konstante (Regel aus 5b: Registergleichheit mit dem Dump); **Status** = nicht konfigurierbar/flüchtig.

### 2.1 DECON0 main (0x1C300000)

| Register | +Off | Dump | CAL | Entscheidung |
|---|---|---|---|---|
| VERSION | 0x0000 | 0x06010000 | – | Status |
| FRAME_COUNT | 0x0004 | 0x00001344 | – | Status |
| GLOBAL_CON | 0x0020 | 0x00000113 | nach init 0x100, nach start 0x103 (+ RUN_STATUS bit 4 → 0x113) | CAL (gleich) |
| TRIG_CON | 0x0030 | 0x00003061 (Hook; Bootloader selbst 0x3070) | init: bits 0/4/24–25 = 1/1/0 → 0x3071 (wenn bits 5/6/12/13 überleben); maskiert 0x3070, offen 0x3061 | CAL (`set_trigger` setzt danach EN/MASK); **bits 5, 6, 12, 13 schreibt die CAL nie** → Abschnitt 3 |
| HW_TE_CNT | 0x0038 | 0x18501850 | – | Status |
| TRIG_CON_SECURE | 0x003C | 0x00000070 | nicht geschrieben | Abschnitt 3 (vermutlich Reset/TZ) |
| SHD_REG_UP_REQ | 0x0050 | 0 | Pulse | Status (selbstlöschend) |
| DECON_INT_EN | 0x0060 | 0x00003000 | 0x00303011 | **Abweichung** – Vorschlag: wie unser Treiber (FRAME_START/DONE + Master; EXTRA (bit 4) zusätzlich, weil wir die „extra“-IRQ-Leitung haben); DQE-Dimming (bits 20/21) nicht (keine DQE) |
| DECON_INT_EN_EXTRA | 0x0064 | 0x00000011 | 0x00000011 | CAL (gleich) – unser Treiber schreibt es bisher nie |
| INT_TIMEOUT_VAL | 0x0068 | 0xFFFFFFFF | nicht geschrieben | Abschnitt 3 (vermutlich Reset) |
| INT_PEND / INT_PEND_EXTRA | 0x0070/74 | 0 / 0 | W1C | Status |
| RSC_STATUS_0/2/4/5/7–11 | 0x0100–0x012C | 0x00333330, 0x00033333, 0x00000300, 0, 0x33330000, 0x33333333, 0x33333333, 0x33000033, 0x00000003 | – | Status (Ressourcenbelegung: CH0, WIN5, DSC0/1, SRAM0–3 und 26–29 bei DECON0) |
| DATA_PATH_CON_0 | 0x0200 | 0x000000B1 | 0xB1 | CAL (gleich) |
| SRAM_EN_OF_PRI_0 | 0x0210 | 0x00001111 | **0x11111111** | **Abweichung** → BL (Bootloader nutzt nur SRAM0–3; CAL-Kommentar „for bring-up“; bei 1 Ebene ohne Drehung reicht es offenbar) |
| SRAM_EN_OF_PRI_1 | 0x0214 | 0x00000000 | **0x00011111** | **Abweichung** → BL |
| SRAM_EN_OF_SEC_0 | 0x0218 | 0x00001111 | 0x00001111 | CAL (gleich) |
| BLD_BG_IMG_SIZE_PRI | 0x0220 | 0x09600438 | 0x09600438 | CAL |
| BLD_BG_IMG_COLOR_0/1 | 0x0224/28 | 0 / 0 | nicht geschrieben | Reset vermutet |
| OF_SPLIT_SIZE/IDX | 0x0280/84 | 0 / 0 | nicht geschrieben (single DSI) | – |
| OF_SIZE_0 | 0x0290 | 0x096000B4 | 0x096000B4 (width_per_enc 180, Höhe 2400) | CAL |
| OF_SIZE_1 | 0x0294 | 0x000000B4 | 0xB4 | CAL |
| OF_SIZE_2 | 0x0298 | 0x003000B4 | 0x003000B4 (`get_comp_dsc_width` = ALIGN(⌈540/3⌉, 4) = 180, slice_height 48) | CAL |
| OF_TH_TYPE | 0x029C | 0x00000005 | 5 (1H) | CAL |
| OF_PIXEL_ORDER | 0x02A0 | 0 | 0 (RGB, weil DSC) | CAL |
| OF_LEVEL | 0x02B0 | 0x00001000 | – | Status |
| OF_LAT_MON | 0x02B8 | 0 | nicht kompiliert | – |
| OF_URGENT_EN | 0x02C0 | **0** | **0x1** | **Abweichung** → BL (Urgent/DTA aus); CAL-Werte als Option für 5e/Last notieren |
| OF_RD_URGENT_0 | 0x02C4 | **0** | **0x08000400** | **Abweichung** → BL |
| OF_RD_URGENT_1 | 0x02C8 | **0** | **0x00000010** | **Abweichung** → BL |
| OF_WR_URGENT_0 | 0x02CC | 0 | 0 | CAL |
| OF_DTA_CONTROL | 0x02D0 | **0** | **0x1** | **Abweichung** → BL |
| OF_DTA_THRESHOLD | 0x02D4 | **0** | **0x32000600** | **Abweichung** → BL |
| OF_WM_CON | 0x02E0 | 0x00000040 | nicht geschrieben | Abschnitt 3 (WM_PULSE_CNT 4, WM_EN 0) |
| EWR_CON / EWR_TIMER | 0x0300/04 | 0 / 0 | nicht kompiliert | – |
| PLL_SLEEP_CON | 0x0310 | 0 | nicht kompiliert | – |
| WAIT_CYCLE_AFTER_SFR_UPDATE | 0x0340 | 0x00000004 | nicht geschrieben | Abschnitt 3 |
| Schattenbereich | 0x0800–0x0B4C | u. a. 0x0820 = 0x101 (GLOBAL_CON-Schatten: CMD \| EN_F), 0x0A00 … 0x0AE0 = Spiegel von 0x0200 … 0x02E0 | – | Status |
| CLOCK_CON | 0x5000 | **nicht im Dump** | Maske 0x11011111 → 0 | **unbekannt** – erst lesen (Abschnitt 5) |
| SECURE_CON | 0x5010 | nicht im Dump | nicht geschrieben | – |

### 2.2 DECON_WIN (0x1C310000) und DECON0_WINCON (0x1C330000), Fenster 5

| Register | Abs. | Dump | CAL | Entscheidung |
|---|---|---|---|---|
| WIN0–5 SECURE_CON | 0x1C31x000 | 0x00000001 (je Fenster, non-secure) | nicht geschrieben | Abschnitt 3 (TZPC; nach Domänen-Aus per `need_smc` 0x1C010204) |
| WIN5 FUNC_CON_0 | 0x1C315004 | **0x00000102** (alpha0 0, FUNC = 1 = PD_FUNC_COPY, MULT_SRC = AF) | **0x00FF0D02** (alpha0 0xFF, PD_FUNC_USER_DEFINED, AF) | **Abweichung** → BL (COPY = unterste opake Ebene, gleiches Ergebnis); USER_DEFINED erst bei mehreren Ebenen (5e) |
| WIN5 FUNC_CON_1 | 0x1C315008 | **0** | **0x06000600** (FG_D = PLANE_ALPHA0, BG_D = 0, FG_A = PLANE_ALPHA0, BG_A = 0) | **Abweichung** → BL (bei COPY unbenutzt) |
| WIN5 START_POSITION | 0x1C31500C | 0 | 0 | CAL |
| WIN5 END_POSITION | 0x1C315010 | 0x095F0437 | 0x095F0437 | CAL |
| WIN5 COLORMAP_0/1 | 0x1C315014/18 | 0 / 0 | 0 / 0 | CAL |
| WIN5 START_TIME_CON | 0x1C31501C | 0 | 0 | CAL |
| WIN0–4 FUNC/POS | | 0 | – | Fenster aus |
| WINCON5 CON | 0x1C335000 | 0x00000001 | 0x1 (EN, CHMAP 0, MAPCOLOR aus) | CAL |
| WINCON0–4 CON | 0x1C33x000 | 0 | `_decon_reinit_locked`: EN = 0 | CAL |
| WINCONx +0x4/+0x8/+0xC | | 0 | nicht definiert | – |

### 2.3 DECON_SUB (0x1C320000): DSC0 (+0x0000), DSC1 (+0x1000) – beide Encoder identisch

**PPS-Rechnung (`dsc_calc_pps_info`, cfg = NULL, dscc_en = 1, dual_slice_en = 0):**
- width_eff = 1080/2 = 540 = pic_width = slice_width = chunk_size; slice_height 48; bpp 8
- slice_bits = 8·540·48 = 207360 → num_extra_mux_bits: 246 → 240 (bis (207360 − n) % 48 = 0)
- groups_per_line = (540+2)/3 = 180; groups_total = 8640
- final_offset = 8192 − ((512·128 + 8) >> 4) + 240 = 8192 − 4096 + 240 = **4336 (0x10F0)**
- final_scale = 8·8192/(8192 − 4336) = 16
- nfl_bpg_offset = ⌈12·2048/47⌉ = **523 (0x20B)**
- slice_bpg_offset = ⌈2048·(8192 − 6144 + 240)/8640⌉ = ⌈542,3⌉ = **543 (0x21F)**
- scale_increment_interval = 2048·4336 / ((16−9)·(523+543)) = 8880128/7462 = **1190 (0x4A6)**
- scale_decrement_interval = 180/(32−8) = **7**
- initial_dec_delay = (6144 + 180·12 + 7)/8 − 512 = 1038 − 512 = **526 (0x20E)** (Panel-PPS Byte 18/19: ebenfalls 0x020E)
- width_per_enc: 540·3/3 = 540 Byte → 180 px, 540 % 3 = 0, 180 gerade → **180**
- DSC_CONTROL_1: SWAP(0,1,0) = 0x200, DUAL 0, SLICE_MODE_CH 1 (dsc_count 2, slice_count 2), FLATNESS_DET_TH 2 → **0x222**
- DSC_CONTROL_3: REMAINDER = 540 % 3 ?: 3 = 3, GRPCNTLINE 180 → **0x30B4**

| Register | +Off (DSC0/DSC1) | Dump | CAL | Entscheidung |
|---|---|---|---|---|
| DSC_CONTROL_0 | 0x0000 / 0x1000 | 0x0000000E (DCG_EN_REF/SSM/ICH = 1, DCG_EN = 0) | nicht geschrieben | Abschnitt 3 |
| DSC_CONTROL_1 | 0x0004 / 0x1004 | 0x00000222 | 0x222 | CAL |
| DSC_TZ_CONTROL | 0x0008 / 0x1008 | 0x00000001 | nicht geschrieben | Abschnitt 3 (TZ) |
| DSC_CONTROL_3 | 0x000C / 0x100C | 0x000030B4 | 0x30B4 | CAL |
| DSC_CRC_0 | 0x0010 | 0x00008408 | nicht geschrieben | vermutl. Reset (CRC-Polynom 0x8408, CRC_EN 0) |
| DSC_CRC_1–3 | 0x0014–1C | 0xFFFFFFFF | – | Status |
| PPS00_03 | 0x0020 | 0x11000089 | 0x11000089 (Ver 1.1, BPC 8, LBD 9) | CAL |
| PPS04_07 | 0x0024 | 0x30800960 | 0x30800960 (comp_cfg 0x30, bpp 0x80, Höhe 2400) | CAL |
| PPS08_11 | 0x0028 | 0x021C0030 | 0x021C0030 (Breite 540, slice_height 48) | CAL |
| PPS12_15 | 0x002C | 0x021C021C | 0x021C021C | CAL |
| **PPS16_19** | 0x0030 | **0x020001B4** (dec_delay 436) | **0x0200020E** (dec_delay 526) | **Abweichung** → BL. 0x1B4 = Wert aus der CAL-Debugtabelle `DDI_PPS_INFO` (anderes Panel, 1440 px); Panel-PPS sagt 0x20E. initial_dec_delay ist eine Decoder-Größe – im Encoder vermutlich wirkungslos (Bild läuft mit 436). |
| PPS20_23 | 0x0034 | 0x002004A6 | 0x002004A6 | CAL |
| PPS24_27 | 0x0038 | 0x0007000C | 0x0007000C | CAL |
| PPS28_31 | 0x003C | 0x020B021F | 0x020B021F | CAL |
| PPS32_35 | 0x0040 | 0x180010F0 | 0x180010F0 | CAL |
| PPS36_39 | 0x0044 | 0x030C2000 | nicht geschrieben (cfg = NULL) | Abschnitt 3 (= VESA-Standard, = Panel-PPS) |
| PPS40_43 | 0x0048 | 0x060B0B33 | nicht geschrieben | Abschnitt 3 |
| PPS44_47 … 52_55 | 0x004C–0x0054 | 0x0E1C2A38, 0x46546269, 0x7077797B | nicht geschrieben | Abschnitt 3 |
| PPS56_59 | 0x0058 | 0x7D7E0102 | nur unteres Halbwort 0x0102 | CAL (unten) / Abschnitt 3 (oben 0x7D7E) |
| PPS60_63 … 72_75 | 0x005C–0x0068 | 0x01000940, 0x09BE19FC, 0x19FA19F8, 0x1A381A78 | nicht geschrieben | Abschnitt 3 |
| PPS76_79 | 0x006C | 0x1AB62AF6 | 0x1AB62AF6 | CAL |
| PPS80_83 | 0x0070 | 0x2B342B74 | 0x2B342B74 | CAL |
| PPS84_87 | 0x0074 | 0x3B746BF4 | 0x3B746BF4 | CAL |
| DSC_DEBUG / DSCC_DEBUG | 0x0078–0x0084 | 0 | – | – |
| DSIMIF0_SEL | 0x8000 | 0 | 0 (DSIM0) | CAL |
| DSIMIF0_TE_TIMEOUT_CON | 0x8004 | 0x00000032 | nicht geschrieben | Abschnitt 3 |
| DSIMIF0 START_TIME/LATE_START | 0x8008/0C | 0 / 0 | nicht geschrieben | – |
| DSIMIF1_SEL | 0x9000 | 0x00000004 | nur gelesen (≥ 2 → nichts) | Abschnitt 3 |
| DSIMIF1_TE_TIMEOUT_CON | 0x9004 | 0x00000032 | nicht geschrieben | Abschnitt 3 |

Gegenprobe Panel-PPS (`PPS_SETTING`, 88 Byte) vs. Encoder-Register: identisch bis auf pic_width (Panel 0x0438 = ganzes Bild, Encoder 0x021C je Encoder – richtig so) und initial_dec_delay (Panel 0x020E, Encoder-Dump 0x01B4).

### 2.4 DPU_DMA L0 (0x1C0B0000)

| Register | +Off | Dump | CAL | Entscheidung |
|---|---|---|---|---|
| RDMA_ENABLE | 0x0000 | 0x40000004 | ASSIGNED_MO 0x40 (+ OP_STATUS bit 2 = Status) | CAL |
| RDMA_IRQ | 0x0004 | 0x00010000 (FRAME_DONE anhängig, alles entmaskt, **IRQ_ENABLE 0**) | Masken 0, **IRQ_ENABLE 1** | **Abweichung** → BL (wir fordern die DMA-IRQ nicht an); Pending-Bits = Status |
| RDMA_IN_CTRL_0 | 0x0008 | 0xFF400000 (Alpha 0xFF, IC_MAX 0x40, Format 0) | Alpha/IC_MAX gleich; **Format 3 (ARGB) / 7 (XRGB)** | Alpha/IC_MAX: CAL. Format: **5a-Messung (0 / 4)** – Android-Tabelle liefert vertauschte Farben (Formattest 5a, Abschnitt 5) |
| RDMA_IN_CTRL_1 | 0x000C | 0 | nicht geschrieben | – |
| RDMA_SRC_SIZE | 0x0010 | 0x09600438 | f_h \| fb->width | 5a: pitch/4 (Polsterung); bei 1080er-Puffer gleich |
| RDMA_SRC_OFFSET | 0x0014 | 0 | 0 | CAL |
| RDMA_IMG_SIZE | 0x0018 | 0x09600438 | 0x09600438 | CAL |
| RDMA_BLOCK_OFFSET/SIZE | 0x0020/24 | 0 | nicht geschrieben (Block aus) | – |
| RDMA_BASEADDR_Y8 | 0x0040 | 0xFAC00000 | Pufferadresse | CAL |
| RDMA_BASEADDR_C8 | 0x0044 | 0 | addr[1] = 0 | CAL – **unser Treiber schreibt C8 nicht** |
| RDMA_BASEADDR_Y2/C2, STRIDE_0–2, AFBC/SBWC/CSET_PARAM | 0x0048–0x0068 | 0 | nicht geschrieben (kein SBWC) | – |
| RDMA_RECOVERY_CTRL | 0x0070 | 0x001339E0 (NUM 630000, EN 0) | EN 0, NUM = rcv_num (Laufzeit-devfreq, ohne devfreq 0x7FFFFFFF) | **BL** (rcv_num = 630000 als Konstante) |
| RDMA_DEADLOCK_CTRL | 0x0100 | 0x03D487A1 (EN 1, NUM 32130000 = 630000·51) | EN 1, NUM rcv·51 | **BL** (630000·51) – unser Treiber schreibt es nicht |
| RDMA_BUS_CTRL | 0x0110 | 0x00003333 (ARCACHE P0–P3 = 3) | nicht geschrieben | Abschnitt 3 |
| RDMA_LLC_CTRL / PERF_CTRL | 0x0114/0x0120 | 0 / 0 | nicht geschrieben | – |
| RDMA_QOS_LUT_LOW/HIGH | 0x0130/34 | 0x44444444 / 0x44444444 | gleich | CAL |
| RDMA_DYNAMIC_GATING_EN | 0x0140 | 0 | 0 | CAL |
| RDMA_MST_SECURITY / SLV_SECURITY | 0x0200/04 | 1 / 1 (non-secure) | nicht geschrieben | Abschnitt 3 (TZPC, `need_smc`) |
| RDMA_DEBUG_* | 0x0300–0x0320 | 0x0304 = 0x0FBD3E6E | – | Status |
| Schatten | 0x0400–0x047C | Spiegel | – | Status |
| RDMA_DEBUG_ADDR_ERR / CONFIG_ERR_STATUS | 0x0730/0x0740 | 0 | – | Status |
| GLB_DPU_DMA_VERSION | 0x0F00 | 0x06010000 | – | Status |
| GLB_QCH_EN / GLB_SWRST / GLB_CGEN | 0x0F0C/10/14 | 0 / 0 / 0 | nicht geschrieben | – (GLB_SWRST = Reset **aller** DMA-Ebenen) |
| BWL (0x0D00–0x0D24), CBP (0x0E00–0x0E10) | | nicht im Dump | nicht geschrieben (gs101-CAL) | unbekannt |

### 2.5 DPP L0 (0x1C0D0000)

| Register | +Off | Dump | CAL | Entscheidung |
|---|---|---|---|---|
| DPP_COM_VERSION | 0x0000 | 0x06010000 | – | Status |
| DPP_COM_SWRST_CON | 0x0004 | 0 | nur bei reset | – |
| DPP_COM_QCH_CON / PSLVERR_CON | 0x0008/0C | 0 / 0 | nicht geschrieben | – |
| DPP_COM_IRQ_CON | 0x0010 | **0** | **0x1** | **Abweichung** → BL (keine DPP-IRQ angefordert) |
| DPP_COM_IRQ_MASK | 0x0014 | 0 | 0 (init) / 0x3 (deinit) | CAL |
| DPP_COM_IRQ_STATUS / CFG_ERROR_STATUS | 0x0018/1C | 0 | W1C | Status |
| DPP_COM_LC_CON | 0x0020 | 0x00000001 | 0x1 | CAL |
| DPP_COM_LC_STATUS, OP_STATUS | 0x0024, 0x0030 | 0 | – | Status |
| DPP_COM_TZPC | 0x0034 | 0x00000001 | nicht geschrieben | Abschnitt 3 (TZPC) |
| DPP_COM_IO_CON | 0x0038 | 0x00000080 (per-pixel Alpha, 8 bpc, ARGB8888) | ARGB → 0x80, **XRGB → 0x00** | formatabhängig nach CAL; **unser 5a-Treiber schreibt es nie** (bleibt 0x80 auch bei XRGB) |
| DPP_COM_IMG_SIZE | 0x003C | 0x09600438 | 0x09600438 | CAL – **unser 5a-Treiber schreibt es nie** |
| DPP_COM_CSC_CON / COEF0–4 | 0x0040–0x0054 | 0 | nicht geschrieben (kein CSC-attr, RGB) | – |
| DPP_COM_HDR_CON / DITH_CON / SUB_CON | 0x0058/5C/60 | 0 | nicht geschrieben | – |
| Schatten | 0x0100–0x01FC | 0x0138 = 0x80, 0x013C = 0x09600438 | – | Status |

---

## 3. Bootloader-only (Dump ≠ 0, CAL schreibt nie, kein Status) – nach einem Software-Reset womöglich weg

Wichtiger Befund dazu: Android trennt bei Hibernation die Energiedomäne `pd_dpu` (DECON-Knoten `power-domains = <&pd_dpu>`, `pd_dpu` hängt an `pd_disp`; `decon_enter_hibernation` → `pm_runtime_put`) und stellt danach **nur** per `decon_reg_init` + Fenster/DPP-CAL wieder her. Damit sind alle Register dieser Liste unter Android entweder **Reset-Werte**, die so ausreichen, oder werden von EL3 gesetzt: `pd_dpu`/`pd_disp` haben `need_smc = <0x1C010204>` bzw. `<0x1C210204>` (D_TZPC_DPU/DISP) → nach dem Einschalten der Domäne stellt der Secure-Monitor die TZPC-Einstellungen her. Ob die Dump-Werte gleich den Reset-Werten sind, zeigt erst das Gerät (nach SRESET lesen).

| Block | Register | Dump | Vermutung |
|---|---|---|---|
| DECON main | TRIG_CON bits 5, 6, 12, 13 (HW_TRIG_MASK_SLAVE0/1, EDGE_POLARITY, ACTIVE_VALUE) | 1, 1, 1, 1 | Reset-Wert (Bootloader-Rohwert 0x3070 ebenfalls mit diesen Bits) – **kritisch**: TE-Flanke/-Pegel; falls Reset anders → kein Trigger |
| DECON main | TRIG_CON_SECURE 0x003C | 0x70 | Reset/TZ |
| DECON main | INT_TIMEOUT_VAL 0x0068 | 0xFFFFFFFF | Reset |
| DECON main | OF_WM_CON 0x02E0 | 0x40 | Reset |
| DECON main | WAIT_CYCLE_AFTER_SFR_UPDATE 0x0340 | 0x4 | Reset |
| DECON_WIN | WIN0–5 SECURE_CON | 1 | TZPC (EL3) |
| DECON_SUB | DSC0/1 CONTROL_0 | 0xE | Reset |
| DECON_SUB | DSC0/1 TZ_CONTROL | 1 | TZPC (EL3) |
| DECON_SUB | DSC0/1 CRC_0 | 0x8408 | Reset |
| DECON_SUB | DSC0/1 PPS36_39 … PPS52_55, PPS56/57, PPS60_63 … PPS72_75 (10 Register je Encoder) | VESA-Standardwerte 8 bpc/8 bpp | Reset (Android-DSC funktioniert nach Hibernation ohne sie zu schreiben) |
| DECON_SUB | DSIMIF0/1 TE_TIMEOUT_CON | 0x32 | Reset |
| DECON_SUB | DSIMIF1_SEL | 4 | Reset (CAL liest es nur) |
| DPU_DMA L0 | RDMA_BUS_CTRL 0x0110 | 0x3333 | Reset |
| DPU_DMA L0 | RDMA_MST/SLV_SECURITY | 1 / 1 | TZPC (EL3) – **kritisch** für 5d: 0 = secure → DMA liest nicht |
| DPP L0 | DPP_COM_TZPC | 1 | TZPC (EL3) |
| DECON main | CLOCK_CON 0x5000 | nicht gedumpt | CAL schreibt 0 (Maske) |

Zusätzlich vom **5a-Treiber** bisher nicht geschrieben, aber von der CAL (nach Reset also selbst nötig): GLOBAL_CON (Mode, EN), TRIG_CON-SEL, SRAM_EN_*, BLD_BG_IMG_SIZE_PRI, DATA_PATH_CON_0, DSIMIF0_SEL, OF_SIZE_0/1/2, OF_TH_TYPE, OF_PIXEL_ORDER, DSC0/1 CONTROL_1/3 + PPS, INT_EN_EXTRA, WIN5 FUNC_CON_0/1 + START/END_POSITION + COLORMAP + START_TIME, WINCON5, RDMA_IN_CTRL_0 Alpha/IC_MAX/ROT/BLOCK/COMP, RDMA_ENABLE MO, RDMA_BASEADDR_C8, RDMA_RECOVERY/DEADLOCK_CTRL, QOS_LUT, DYNAMIC_GATING, DPP_COM_IO_CON, DPP_COM_IMG_SIZE, DPP_COM_LC_CON.

---

## 4. Software-Resets und Lage der Teilblöcke

| Reset | Register / Bit | CAL-Nutzung | Was laut Quelle zurückgesetzt wird |
|---|---|---|---|
| `GLOBAL_CON_SRESET` | DECON main 0x0020 bit 28, selbstlöschend (≤ 2 ms gepollt) | `decon_reg_reset` in `decon_reg_stop` bei `rst` (Display aus = Modeset → **ja**) und in `_decon_stop_locked` beim ersten Enable aus `DECON_STATE_INIT` | Header ohne Beschreibung. Ob DECON_WIN, WINCON, DECON_SUB (DSC/DSIMIF) mitbetroffen sind, ist **nicht dokumentiert** → nach dem Reset lesen |
| `WIN_SRESET` | WINx FUNC_CON_0 bit 4 | nie | je Fenster |
| `DSC_SW_RESET` | DSC_CONTROL_1 bit 28 | `dsc_reg_swreset` nur bei `swrst` (immer 0). **Fehler in der CAL:** `dsc_write_mask(id, reg, 1, DSC_SW_RESET)` maskiert den Wert 1 mit bit 28 → schreibt 0, setzt den Reset also nie. Kommentar: „Basically, all SW-resets in DPU are not necessary“ | DSC-Encoder |
| `IDMA_SRESET` | RDMA_ENABLE bit 8, selbstlöschend | `dpp_reg_init` nur bei DEADLOCK-IRQ; `dpp_reg_deinit(reset = true)` (Android ruft immer mit false) | Kommentar: Bootloader-Zustand des DPU_DMA „sometimes not cleaned up normally“ → einmal resetten |
| `DPP_SRESET` | DPP_COM_SWRST_CON bit 0, selbstlöschend | nur `dpp_reg_deinit(reset = true)` | DPP L0 |
| `GLB_DPU_ALL_SWRST` | DPU_DMA 0x0F10 bit 0 | nie (gs101) | alle DMA-Ebenen |
| `ODMA_SRESET` | WDMA_ENABLE bit 24 | Writeback, nicht unser Pfad | – |

**DECON_SUB-Aufteilung** (`regs-decon.h`): DSC(i) = +0x0000 + 0x1000·i (DSC0 0x1C320000, DSC1 0x1C321000, DSC2 0x1C322000); DSCC-Debug an DSC0 +0x80/+0x84; DSIMIF(i) = +0x8000 + 0x1000·i (0x1C328000, 0x1C329000); DPIF(i) = +0xA000 + 0x1000·i.
**Blender/Outfifo** liegen im DECON main: BLD_BG_IMG_SIZE_PRI 0x0220, BLD_BG_IMG_COLOR_0/1 0x0224/28, BLD_LRM 0x0240, DITHER_CON 0x0250, Splitter 0x0280/84 (nur DECON0), OF_SIZE_0–2 0x0290–98, OF_TH_TYPE 0x029C, OF_PIXEL_ORDER 0x02A0, Urgent/DTA 0x02C0–0x02D4, WM 0x02E0/E4, EWR 0x0300/04, PLL_SLEEP 0x0310, CLOCK_CON 0x5000, SECURE_CON 0x5010; Schatten main = +0x0800. Fenster: DECON_WIN +0x1000·w (SECURE 0x0, FUNC_CON_0 0x4, FUNC_CON_1 0x8, START 0xC, END 0x10, COLORMAP 0x14/18, START_TIME 0x1C), WINCON +0x1000·w (CON 0x0). DMA-Schatten +0x400, DPP-Schatten +0x100 (COM) bzw. +0x400 (SCL).

---

## 5. Offene Fragen / Risiken

1. **CLOCK_CON 0x1C305000 nie gelesen.** Liegt im DECON-main-Fenster (0x6000), aber außerhalb des gedumpten Bereichs (bis 0x0B4C). Vor dem ersten Schreiben einmal lesen (Einzeltest wie SYSREG in 5b). Das Lesen von CMU_DISP (0x1C200000) hat das Gerät aufgehängt; DECON main gilt als lesbar, der Teil ab 0x5000 ist unbelegt.
2. **Was GLOBAL_CON_SRESET mitnimmt** (DECON_WIN/WINCON/DECON_SUB?) und welche Reset-Werte TRIG_CON bits 5/6/12/13, DSC_CONTROL_0, PPS36–75, DSIMIF_TE_TIMEOUT haben → nur am Gerät (nach Reset debugfs-Dump gegen `regdump-2.txt` diffen). Kritisch ist vor allem TRIG_CON (TE-Polarität).
3. **Bildformatcode:** Android-Tabelle (ARGB8888 → 3, XRGB8888 → 7) widerspricht der 5a-Messung (0 / 4 korrekt). Bei gleichem OF_PIXEL_ORDER = 0 und DSC_CONTROL_1-Swap wie Android ist die Ursache offen (evtl. DSC-Byte-Swap bzw. Panel-Farbreihenfolge). Für 5c bei 0/4 bleiben.
4. **DPP_COM_IO_CON** bleibt bei XRGB auf 0x80 (per-pixel Alpha), solange wir es nicht schreiben; CAL setzt 0x00. Mit FUNC = COPY ohne Wirkung; bei USER_DEFINED-Blending (5e) relevant (X-Byte = 0 → transparent).
5. **initial_dec_delay** im Encoder: Bootloader 436 vs. CAL/Panel 526. Vorschlag BL (Bild läuft); KUnit-Fall mit beiden Werten dokumentieren.
6. **Urgent/DTA** (5 Register) und **SRAM-Belegung** (2 Register): Bootloader aus bzw. 4 SRAMs, Android-DT an bzw. 13 SRAMs. Unter GPU-/Speicherlast (5e, mehrere Ebenen) evtl. Underruns ohne Urgent – Messgröße: `INT_PEND_EXTRA`/Unterlauf, später entscheiden.
7. **rcv_num 630000** stammt aus der DISP-devfreq des Bootloaders (≈ 630 MHz?). Ohne devfreq nimmt Android 0x7FFFFFFF. Als Konstante übernehmen; bei anderem DPU-Takt (5d) Deadlock-Zähler prüfen.
8. **HDR-Block L0 (0x1C0E0000):** von der CAL in jedem Update geschrieben (`hdr_reg_set_hdr(0, false)`, EOTF/OETF/GM/TM aus), nicht im Dump, nicht in unserem DT. Nach Domänen-Aus (5d) Reset-Wert unbekannt.
9. **DECON-Stopp im Command-Mode:** per-frame-off wartet auf RUN_STATUS = 0 (25 ms) bei maskiertem Trigger; Android wartet vorher auf frame_done. Fällt per-frame aus, folgt instant-off. Reset nur, wenn einer davon geklappt hat.
10. **`decon_reg_start` je Commit** (EN \| EN_F + Shadow + Warten auf RUN ≤ 2 ms + Trigger auf): nach SRESET ist DECON_EN = 0; unser 5a-Flush setzt nur Shadow + Trigger → nach eigener Init einmal `start` nötig (oder je Commit wie Android).
11. **TRIG_CON nach CAL-init = EN 1 + MASK 1** (0x3071), Bootloader-Ruhewert 0x3070 – nur Übergang, `set_trigger` schreibt EN/MASK danach ohnehin.
12. **PD/TZPC für 5d:** Secure-Register (WIN/DSC/DMA/DPP-TZPC) kommen nach Domänen-Einschalten per `need_smc` vom EL3 – in Mainline-pmdomain prüfen, ob das SMC passiert, sonst bleiben DMA/DSC secure.
