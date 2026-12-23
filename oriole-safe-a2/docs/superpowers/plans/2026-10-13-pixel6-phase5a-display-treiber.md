# Phase 5a: Display-Treiber (Kern + Panel) – Umsetzungsplan

> **Für ausführende Agenten:** PFLICHT-UNTERSKILL: superpowers:subagent-driven-development (empfohlen) oder superpowers:executing-plans, Aufgabe für Aufgabe. Schritte sind Checkboxen (`- [ ]`).

**Ziel:** Ein eigener DRM-Treiber `gs101-drm` und der Panel-Treiber `panel-samsung-s6e3fc3` ersetzen simpledrm. Sie übernehmen die vom Bootloader eingerichtete Anzeigekette, zeigen GPU-Puffer ohne Kopie, übertragen nur bei Bildänderung, schalten das Panel wirklich aus und an und regeln die Helligkeit.

**Architektur:** Drei Plattformtreiber entsprechen der Hardware: DECON0 (CRTC), DPP L0 (Primärebene) und DSIM0 (Encoder + DSI-Host). Ein vom Modul erzeugtes Master-Gerät fügt sie per Component-Framework zu einem DRM-Gerät zusammen. Das Panel hängt als DSI-Gerät am DSIM und kommt über `drm_panel` + Panel-Bridge in die Kette. Registerwerte werden in hardware-unabhängigen Helfern (`gs101_hw.c`) berechnet und mit KUnit getestet; alles Übrige wird auf dem Gerät per RAM-Boot geprüft.

**Technik:** Linux 7.3-rc6 (postmarketOS `tensor-master` `e8f42849` + lokale Patches 0001–0005), DRM-Atomic, GEM-DMA (CMA), MIPI-DSI-Helfer, KUnit (arm64/QEMU), pmbootstrap 3.12.0, Alpine-apk.

**Spec:** `docs/superpowers/specs/2026-10-13-pixel6-phase5a-display-treiber-design.md`

## Globale Vorgaben

Diese Werte gelten für jede Aufgabe; sie stammen aus Spec und `CLAUDE.md`.

**Projektregeln:**
- Privat: **nichts upstream**, im pmaports-Klon nie `git push`. Kernel-Änderungen kommen als `local:`-Patches in pmaports; danach `patches/pmaports/` neu exportieren.
- Schreibende Gerätebefehle (`fastboot flash/erase`) nur nach ausdrücklicher Freigabe. `fastboot stage` und `fastboot boot` (RAM-Boot) schreiben nicht.
- Jeder Geräteversuch kommt ins `logbuch.md`. Nach jedem Arbeitsschritt den Abschnitt „Status“ in `CLAUDE.md` aktualisieren. Das Pixel6-Repo nach jeder Aufgabe pushen.
- **Bauen:**
  - nur auf dem Baurechner, in der tmux-Sitzung `pixel6-build` (Fenster 0, Bereich 0 = Befehle, Bereich 1 = `pmbootstrap log`)
  - immer `pmbootstrap build --lax`
  - pmbootstrap außerhalb der Claude-Sandbox
- Interaktive Befehle (sudo auf dem Handy, Passwort) führt der Nutzer mit `! …` aus.
- **`/dev/mem` auf dem Handy:**
  - Erlaubt sind nur 32-Bit-Lesezugriffe auf DECON, DECON_SUB, DSIM, D-PHY, DPU_DMA und DPP.
  - **Niemals** PMU (`0x1746xxxx`), SysMMU DPU (`0x1C10_0000`…) oder CMU_DISP (`0x1C20_0000`) lesen: Das Gerät hängt sofort.

**Treiber-Konstanten:**
- Module `gs101-drm` und `panel-samsung-s6e3fc3`, beide `=m`, ohne `module_exit` (Ausbau gesperrt), `suppress_bind_attrs = true`.
- Sprache: deutsche Kommentare und Meldungen. Patch-Kopf: `Lokal für das Pixel 6, nicht für upstream.`
- **Modus:** 1080×2400 bei 60 Hz
  - Pixeltakt 168 498 kHz
  - H 1080+32+12+26, V 2400+12+4+26
  - 67×148 mm
- **Helligkeit:** 0–2047, Startwert 1023, Werte 1–3 → 4, HBM (≥ 2048) gesperrt. Gesendet wird DCS `0x51` mit 2 Byte, höherwertiges Byte zuerst.
- **Zeiten:**
  - Wächter Bildende: 100 ms
  - DSI-FIFO-Zeitlimit: 20 ms, DSI-Lesen: 100 ms
  - Panel: VCI an + 10 ms, Reset 5/5/10 ms, Sleep-Out 120 ms, Sleep-In 120 ms
- **Speicher:** CMA 128 MB (`cma=128M`); Bildadressen für den DPP < 4 GiB.

**Abnahme-Grenzwerte:** Display aus ≤ 245 mA im Akkubetrieb; glmark2 onscreen ≥ 488.

## Review-Fokus

Fünf Eingaben bzw. Fehlerfälle, die die Spec impliziert, die aber leicht durchrutschen. Jeder Punkt hat einen Test in der genannten Aufgabe.

1. **Gepolsterte Puffer:** Mesa/panfrost legt Scanout-Puffer womöglich mit 64-Byte-Zeilen an (pitch 4352 statt 4320). Erwartung: Bild korrekt, nicht abgelehnt und nicht verschert. Geprüft per KUnit `gs101_test_layout` (Aufgabe 2) und per `SRC_SIZE` im debugfs mit Phosh (Aufgabe 5).
2. **CPU-gezeichnete Inhalte** (fbdev-Konsole, Testbild über `/dev/fb0`). Erwartung: Sie erscheinen, obwohl nur bei Commits übertragen wird (Dirty-FB). Geprüft mit dem Testbild in Aufgabe 5.
3. **Helligkeit ändern, während das Display aus- oder angeht.** Erwartung: kein DSI-Befehl an ein stromloses Panel, kein Hänger, Wert bleibt erhalten. Geprüft mit Schleife plus Power-Taste in Aufgabe 6.
4. **Touch nach Panel aus/an:** Erwartung: Touch funktioniert nach 20 Zyklen weiter. Geprüft in Aufgabe 6.
5. **Neustart und Ausschalten aus beiden Zuständen** (Display an bzw. aus) sowie **CMA über längere Nutzung.** Erwartung: sauberes Herunterfahren (Panel-Sleep), kein Hänger, `CmaFree` sinkt nicht stetig. Geprüft in Aufgabe 6.

---

## Dateistruktur

| Datei | Verantwortung | Aufgabe |
|---|---|---|
| `linux/drivers/gpu/drm/gs101/gs101_regs.h` | benutzte Register (nach Android `cal_9845/regs-*.h`) | 2 |
| `linux/drivers/gpu/drm/gs101/gs101_hw.{h,c}` | reine Helfer: Registerwerte, Zustandsprüfung, DSI-Pakete | 2 |
| `linux/drivers/gpu/drm/gs101/gs101_hw_test.c`, `.kunitconfig` | KUnit-Tests der Helfer | 2 |
| `linux/drivers/gpu/drm/gs101/Kconfig`, `Makefile` | Einbindung | 2, 3 |
| `linux/drivers/gpu/drm/gs101/gs101_drm.h` | gemeinsame Deklarationen | 3 |
| `linux/drivers/gpu/drm/gs101/gs101_drm_drv.c` | Modul-Init, debugfs-Wurzel, (ab 5) Master, DRM-Gerät, Commit-Ablauf | 3, 5 |
| `linux/drivers/gpu/drm/gs101/gs101_decon.c` | DECON0: Übernahme, (ab 5) CRTC, Trigger, IRQs, Wächter | 3, 5 |
| `linux/drivers/gpu/drm/gs101/gs101_dpp.c` | DPP L0: Übernahme, (ab 5) Primärebene | 3, 5 |
| `linux/drivers/gpu/drm/gs101/gs101_dsim.c` | DSIM0: Übernahme, (ab 4) DSI-Host, (ab 5) Encoder/Bridge/Connector | 3, 4, 5 |
| `linux/drivers/gpu/drm/panel/panel-samsung-s6e3fc3.c` | Panel: Ein/Aus, Init mit DSC, Backlight | 4, 5 |
| `linux/arch/arm64/boot/dts/exynos/google/gs101.dtsi`, `gs101-oriole.dts` | Knoten DECON/DPP/DSIM, Panel | 3, 4 |
| `pmaports/device/testing/linux-postmarketos-gs101/{APKBUILD,config-…,0006–0008-*.patch}` | Paket | 3–6 |
| `pmaports/device/testing/device-google-oriole/{kernel-cmdline.conf,phoc.ini,APKBUILD}` | `cma=128M`, phoc-Skalierung für `DSI-1` | 3 |
| `scripts/export-gs101-display.sh` | Kernel-Baum → Patches 0006–0008 | 3 |
| `scripts/testbild-fb.py` | Farbtestbild über `/dev/fb0` | 5 |

`linux/`, `linux-out/` und `linux-kunit/` liegen im Pixel6-Repo, werden aber ignoriert (`.gitignore`). Der Kernel-Baum hat ein eigenes lokales Git.

## Gerätetest-Ablauf (G1–G9)

Der Ablauf gilt überall, wo eine Aufgabe „Gerätetest-Ablauf mit r<N>“ sagt. `<N>` ist die pkgrel des Kernelpakets, `S` das Scratchpad, `P` der Kernel-Paketordner:

```bash
S=/tmp/claude-1000/-home-user-Projekte-Pixel6/3f8b5afc-4477-47dd-bcac-7bec91a40841/scratchpad
P=~/Projekte/Pixel6/pmaports/device/testing/linux-postmarketos-gs101
```

- **G1 Export:** `~/Projekte/Pixel6/scripts/export-gs101-display.sh`. Das Skript schreibt nur Patches, die nicht leer sind. Prüfen, dass `source=` im APKBUILD genau die vorhandenen `0006`–`0008`-Dateien nennt.
- **G2 Prüfsummen** (außerhalb der Sandbox): `cd ~/Projekte/Pixel6/pmaports && pmbootstrap checksum linux-postmarketos-gs101`
- **G3 Bauen:**
  - Starten:
    ```bash
    tmux send-keys -t pixel6-build:0.0 'cd ~/Projekte/Pixel6/pmaports && pmbootstrap build --lax linux-postmarketos-gs101' Enter
    ```
    Der Nutzer sieht den Fortschritt im Log-Bereich.
  - Fertig ist es, wenn `~/.local/var/pmbootstrap/packages/edge/aarch64/linux-postmarketos-gs101-7.3-r<N>.apk` existiert und `tmux capture-pane -p -t pixel6-build:0.0 | tail -3` wieder einen Prompt zeigt.
  - Bricht der Build ab: Fehler aus `pmbootstrap log` lesen, im Kernel-Baum beheben, ab G1 wiederholen.
- **G4 Kopieren:** `scp ~/.local/var/pmbootstrap/packages/edge/aarch64/linux-postmarketos-gs101-7.3-r<N>.apk user@172.16.42.1:/tmp/`
- **G5 Installieren** (Nutzer):
  ```
  ! ssh -t user@172.16.42.1 'sudo apk add --no-network --allow-untrusted /tmp/linux-postmarketos-gs101-7.3-r<N>.apk'
  ```
  Hängt apk an „Unable to lock database“: zuerst `ssh user@172.16.42.1 'pkill gnome-software'` und vom Nutzer `sudo pkill -f "[a]pk-polkit-server"`.
- **G6 Images holen:**
  ```bash
  mkdir -p $S/r<N>
  scp user@172.16.42.1:/boot/boot.img user@172.16.42.1:/boot/vendor_boot.img $S/r<N>/
  ssh user@172.16.42.1 'sha256sum /boot/boot.img /boot/vendor_boot.img'; sha256sum $S/r<N>/*.img
  ```
  Die Prüfsummen müssen übereinstimmen. Bricht `scp` ab (USB-Aussetzer), Datei einzeln mit `timeout 120 scp …` wiederholen.
- **G7 RAM-Boot:**
  - Nutzer: `! ssh -t user@172.16.42.1 sudo systemctl reboot --reboot-argument=bootloader`
  - dann `fastboot devices`, Seriennummer `SERIENNUMMER`
  - dann `fastboot stage $S/r<N>/vendor_boot.img && fastboot boot $S/r<N>/boot.img`
- **G8 Verbinden:** Nutzer entsperrt und wählt USB-Modus „Developer“ (Skill `oriole-ssh`). Dann `ssh user@172.16.42.1 'uname -v'` → muss `#<N+1>-postmarketOS` zeigen.
- **G9 Logbuch:** Eintrag `## 2026-10-13 HH:MM – Phase 5a: <Aufgabe>` mit Befehl, Ergebnis und Stand („r<N> RAM-gebootet, geflasht ist r12“).

---

### Aufgabe 1: Ausgangswerte mit r12 messen

Ziel: Vergleichswerte für Abnahme 4 und 5 (Spec 5) und die Bildrate der Dauerübertragung.

**Dateien:**
- Ändern: `logbuch.md`

- [ ] **Schritt 1: Gerätezustand prüfen**

Ausführen: `ssh user@172.16.42.1 'uname -v; cat /sys/class/power_supply/max170xx_battery/capacity; ls ~/stromkurz.sh'`
Erwartet: `#13-postmarketOS`, also r12. Akku ≥ 40 %, das Skript ist vorhanden.

- [ ] **Schritt 2: Bildrate der Dauerübertragung messen** (Nutzer, root)

```
! ssh -t user@172.16.42.1 'sudo devmem2 0x1c300004 w | tail -1; sleep 10; sudo devmem2 0x1c300004 w | tail -1'
```
Erwartet: zwei Werte im Abstand von etwa 600 (60 Bilder/s). Beide Werte ins Logbuch.

- [ ] **Schritt 3: Messung A – Display schwarz** (Nutzer und Agent)

Nutzer: Power-Taste kurz drücken, damit der Bildschirm schwarz wird (Phosh-Blank). Agent startet:
```bash
ssh user@172.16.42.1 'systemd-run --user --unit=strom-a sh ~/stromkurz.sh'
```
Nutzer: innerhalb von 30 s das USB-Kabel ziehen, etwa 3 Minuten warten, wieder einstecken, entsperren, „Developer“ wählen. Dann auswerten:
```bash
scp user@172.16.42.1:/tmp/stromkurz.log $S/strom-r12-A.log
awk '$1 ~ /:/ && $4 == 0 { s += ($2 < 0 ? -$2 : $2); n++ } END { printf "%d Werte, Mittel %.0f mA\n", n, s / n / 1000 }' $S/strom-r12-A.log
```
Erwartet: etwa 24 Werte, Mittel ≈ 313 mA.

- [ ] **Schritt 4: Messung B – Display an, Stillstand**

Wie Schritt 3, aber der Bildschirm bleibt an (Startbildschirm, nicht berühren; Phosh-Leerlauf 300 s reicht für 2,5 min). Unit `strom-b`, Log nach `$S/strom-r12-B.log`, gleiche Auswertung.
Erwartet: Mittel ≈ 350 mA (Logbuch r11: Display an +40 mA).

- [ ] **Schritt 5: Logbuch und Commit**

Eintrag „Phase 5a: Ausgangswerte r12“ mit Bildzählerwerten, Mittelwert A und Mittelwert B.
```bash
cd ~/Projekte/Pixel6 && git add logbuch.md && git commit -m "Phase 5a: Ausgangswerte r12 (Strom, Bildrate)" && git push
```

---

### Aufgabe 2: Kernel-Arbeitsbaum und reine Helfer mit KUnit

**Dateien:**
- Ändern: `.gitignore` (Pixel6-Repo)
- Neu: `linux/` (Kernel-Baum mit eigenem Git, Tag `gs101-basis`)
- Neu: `linux/drivers/gpu/drm/gs101/{Kconfig,Makefile,.kunitconfig,gs101_regs.h,gs101_hw.h,gs101_hw.c,gs101_hw_test.c}`
- Ändern: `linux/drivers/gpu/drm/Kconfig` (nach `source "drivers/gpu/drm/mcde/Kconfig"`), `linux/drivers/gpu/drm/Makefile` (nach `obj-$(CONFIG_DRM_MCDE) += mcde/`)

**Schnittstellen:**
- Liefert (`gs101_hw.h`): `GS101_MODE_W`, `GS101_MODE_H`, `struct gs101_decon_boot`, `struct gs101_layout` sowie
  - `u32 gs101_rdma_size(u32 width, u32 height)`
  - `u32 gs101_trig_con(u32 cur, bool unmask)`
  - `u32 gs101_shd_up_req(void)`
  - `int gs101_dpp_format(u32 fourcc)`
  - `int gs101_dpp_check_layout(const struct gs101_layout *l)`
  - `int gs101_decon_check_boot(const struct gs101_decon_boot *b, const char **why)`
  - `int gs101_dpp_check_boot(u32 img_size, u32 base, const char **why)`
  - `int gs101_dsim_check_boot(u32 link_status1, const char **why)`
  - `u32 gs101_dsi_hdr_word(const u8 *hdr, bool bta)`
  - `u32 gs101_dsi_payload_word(const u8 *buf, size_t len, size_t off)`
  - `int gs101_dsi_rx_header(u32 word, u8 *buf, size_t rx_len, size_t *long_len)`
  - `void gs101_dsi_rx_unpack(u32 word, u8 *buf, size_t n)`
- Liefert (`gs101_regs.h`): die Registermakros unten. Spätere Aufgaben benutzen genau diese Namen.

- [ ] **Schritt 1: Kernel-Baum anlegen**

```bash
cd ~/Projekte/Pixel6
printf '/linux/\n/linux-out/\n/linux-kunit/\n' >> .gitignore
mkdir linux && tar xzf ~/.local/var/pmbootstrap/cache_distfiles/linux-postmarketos-gs101-e8f42849a581ea8e915ad0f10c25951e696dc6b5.tar.gz --strip-components=1 -C linux
cd linux && git init -q && git add -A && git commit -q -m "tensor-master e8f42849 (7.3-rc6)"
for p in ../pmaports/device/testing/linux-postmarketos-gs101/000[1-5]-*.patch; do patch -p1 < "$p" || break; done
git add -A && git commit -q -m "lokale Patches 0001–0005 (Stand r12)" && git tag gs101-basis
git log --oneline | head -3
```
Erwartet: Alle fünf Patches greifen ohne Fehler, zwei Commits, Tag `gs101-basis`.

- [ ] **Schritt 2: Kconfig, Makefile und KUnit-Konfiguration anlegen**

`linux/drivers/gpu/drm/gs101/Kconfig`:
```kconfig
# SPDX-License-Identifier: GPL-2.0-only
# Lokal für das Pixel 6, nicht für upstream.
config DRM_GS101
	tristate "DRM-Anzeige für Google gs101 (Pixel 6)"
	depends on DRM && OF && COMMON_CLK
	depends on ARCH_EXYNOS || COMPILE_TEST
	select DRM_BRIDGE
	select DRM_BRIDGE_CONNECTOR
	select DRM_CLIENT_SELECTION
	select DRM_DISPLAY_HELPER
	select DRM_GEM_DMA_HELPER
	select DRM_KMS_HELPER
	select DRM_MIPI_DSI
	select DRM_PANEL_BRIDGE
	help
	  DECON0, DPP L0 und DSIM0 des gs101. Übernimmt die vom Bootloader
	  eingerichtete Anzeigekette (Phase 5a). Modulname: gs101-drm.

config DRM_GS101_KUNIT_TEST
	bool "KUnit-Tests der gs101-Anzeigehelfer" if !KUNIT_ALL_TESTS
	depends on DRM_GS101=y && KUNIT=y
	default KUNIT_ALL_TESTS
```

`linux/drivers/gpu/drm/gs101/Makefile`:
```make
# SPDX-License-Identifier: GPL-2.0-only
gs101-drm-y := gs101_hw.o
gs101-drm-$(CONFIG_DRM_GS101_KUNIT_TEST) += gs101_hw_test.o
obj-$(CONFIG_DRM_GS101) += gs101-drm.o
```

`linux/drivers/gpu/drm/gs101/.kunitconfig`:
```
CONFIG_KUNIT=y
CONFIG_COMPILE_TEST=y
CONFIG_DRM=y
CONFIG_OF=y
CONFIG_COMMON_CLK=y
CONFIG_DRM_GS101=y
CONFIG_DRM_GS101_KUNIT_TEST=y
```

In `linux/drivers/gpu/drm/Kconfig` nach der Zeile `source "drivers/gpu/drm/mcde/Kconfig"` einfügen:
```kconfig
source "drivers/gpu/drm/gs101/Kconfig"
```
In `linux/drivers/gpu/drm/Makefile` nach der Zeile `obj-$(CONFIG_DRM_MCDE) += mcde/` einfügen:
```make
obj-$(CONFIG_DRM_GS101) += gs101/
```

- [ ] **Schritt 3: Register-Header schreiben**

`linux/drivers/gpu/drm/gs101/gs101_regs.h`:
```c
/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Register der gs101-Anzeigekette – nur die benutzten.
 * Quelle: Android kernel/google-modules/display, samsung/cal_9845/regs-*.h.
 *
 * Lokal für das Pixel 6, nicht für upstream.
 */
#ifndef __GS101_REGS_H__
#define __GS101_REGS_H__

#include <linux/bits.h>

/* DECON0 „main“ (0x1C300000) */
#define DECON_VERSION			0x0000
#define DECON_FRAME_COUNT		0x0004
#define DECON_GLOBAL_CON		0x0020
#define  GLOBAL_CON_OPERATION_MODE_CMD	BIT(8)
#define  GLOBAL_CON_DECON_EN		BIT(1)
#define  GLOBAL_CON_DECON_EN_F		BIT(0)
#define DECON_TRIG_CON			0x0030
#define  TRIG_CON_HW_TRIG_MASK_DECON	BIT(4)
#define  TRIG_CON_HW_TRIG_EN		BIT(0)
#define DECON_SHD_REG_UP_REQ		0x0050
#define  SHD_REG_UP_REQ_GLOBAL		BIT(31)
#define  SHD_REG_UP_REQ_CMP		BIT(20)
#define  SHD_REG_UP_REQ_WIN(w)		BIT(w)
#define DECON_INT_EN			0x0060
#define  INT_EN_FRAME_DONE		BIT(13)
#define  INT_EN_FRAME_START		BIT(12)
#define  INT_EN_MASTER			BIT(0)
#define DECON_INT_PEND			0x0070
#define  INT_PEND_FRAME_DONE		BIT(13)
#define  INT_PEND_FRAME_START		BIT(12)
#define DECON_INT_PEND_EXTRA		0x0074
#define DECON_DATA_PATH_CON_0		0x0200

/* DECON „win“ (0x1C310000) und „wincon“ (0x1C330000), je Fenster 0x1000 */
#define DECON_WIN_OFFSET(w)		(0x1000 * (w))
#define WIN_END_POSITION		0x0010
#define WINCON_CON_WIN			0x0000
#define  WIN_CHMAP_GET(v)		(((v) >> 4) & 0x7)
#define  WIN_EN				BIT(0)

/* Vom Bootloader benutztes Fenster und dessen Datenpfad DSC0+DSC1 → DSIM0 */
#define GS101_BOOT_WIN			5
#define GS101_BOOT_DATA_PATH		0xB1

/* DPU_DMA, Ebene L0 (0x1C0B0000) */
#define RDMA_ENABLE			0x0000
#define RDMA_IN_CTRL_0			0x0008
#define  IDMA_IMG_FORMAT_MASK		GENMASK(13, 8)
#define  IDMA_IMG_FORMAT(v)		((v) << 8)
#define RDMA_SRC_SIZE			0x0010
#define RDMA_SRC_OFFSET			0x0014
#define RDMA_IMG_SIZE			0x0018
#define RDMA_BASEADDR_Y8		0x0040
#define DMA_SHD_OFFSET			0x0400
#define GLB_DPU_DMA_VERSION		0x0F00

/* DPP, Ebene L0 (0x1C0D0000) */
#define DPP_COM_VERSION			0x0000

/* DSIM0 (0x1C2C0000) – RXFIFO (0x60) nie „zum Anschauen“ lesen: Lesen entnimmt */
#define DSIM_VERSION			0x0000
#define DSIM_LINK_STATUS0		0x0008
#define DSIM_LINK_STATUS1		0x000C
#define  LINK_STATUS1_CMD_MODE		BIT(26)
#define DSIM_LINK_STATUS2		0x0010
#define DSIM_LINK_STATUS3		0x0014
#define DSIM_MIPI_STATUS		0x0018
#define DSIM_ESCMODE			0x002C
#define  ESCMODE_CMD_LPDT		BIT(7)
#define DSIM_INTSRC			0x0050
#define  INTSRC_SFR_PL_FIFO_EMPTY	BIT(29)
#define  INTSRC_SFR_PH_FIFO_EMPTY	BIT(28)
#define  INTSRC_RX_DATA_DONE		BIT(18)
#define DSIM_PKTHDR			0x0058
#define  PKTHDR_BTA			BIT(24)
#define DSIM_PAYLOAD			0x005C
#define DSIM_RXFIFO			0x0060
#define DSIM_FIFOCTRL			0x0068
#define  FIFOCTRL_EMPTY_RX		BIT(12)
#define  FIFOCTRL_FULL_PH_SFR		BIT(11)
#define  FIFOCTRL_EMPTY_PH_SFR		BIT(10)
#define  FIFOCTRL_FULL_PL_SFR		BIT(9)
#define  FIFOCTRL_EMPTY_PL_SFR		BIT(8)

#endif
```

- [ ] **Schritt 4: Schnittstelle der Helfer schreiben**

`linux/drivers/gpu/drm/gs101/gs101_hw.h`:
```c
/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Hardware-unabhängige Helfer des gs101-Anzeigetreibers: Registerwerte
 * berechnen und den Bootloader-Zustand prüfen. Getrennt vom Rest, damit
 * KUnit sie ohne Gerät testen kann (gs101_hw_test.c).
 *
 * Lokal für das Pixel 6, nicht für upstream.
 */
#ifndef __GS101_HW_H__
#define __GS101_HW_H__

#include <linux/types.h>

/* Feste Anzeige in 5a: Panel S6E3FC3 mit 1080×2400 */
#define GS101_MODE_W	1080
#define GS101_MODE_H	2400

struct gs101_decon_boot {
	u32 global_con;		/* DECON_GLOBAL_CON */
	u32 data_path;		/* DECON_DATA_PATH_CON_0 */
	u32 wincon;		/* WINCON_CON_WIN des Bootloader-Fensters */
	u32 win_end;		/* WIN_END_POSITION des Bootloader-Fensters */
};

struct gs101_layout {
	u32 fb_width;
	u32 fb_height;
	u32 pitch;		/* Bytes je Zeile */
	u32 cpp;		/* Bytes je Pixel */
	u32 src_x;		/* ganze Pixel */
	u32 src_y;
	u32 src_w;
	u32 src_h;
	u32 mode_w;
	u32 mode_h;
};

u32 gs101_rdma_size(u32 width, u32 height);
u32 gs101_trig_con(u32 cur, bool unmask);
u32 gs101_shd_up_req(void);
int gs101_dpp_format(u32 fourcc);
int gs101_dpp_check_layout(const struct gs101_layout *l);
int gs101_decon_check_boot(const struct gs101_decon_boot *b, const char **why);
int gs101_dpp_check_boot(u32 img_size, u32 base, const char **why);
int gs101_dsim_check_boot(u32 link_status1, const char **why);
u32 gs101_dsi_hdr_word(const u8 *hdr, bool bta);
u32 gs101_dsi_payload_word(const u8 *buf, size_t len, size_t off);
int gs101_dsi_rx_header(u32 word, u8 *buf, size_t rx_len, size_t *long_len);
void gs101_dsi_rx_unpack(u32 word, u8 *buf, size_t n);

#endif
```

- [ ] **Schritt 5: Fehlschlagende KUnit-Tests schreiben**

`linux/drivers/gpu/drm/gs101/gs101_hw_test.c`:
```c
// SPDX-License-Identifier: GPL-2.0-only
/*
 * KUnit-Tests der hardware-unabhängigen Helfer (gs101_hw.c).
 * Erwartungswerte aus den Register-Dumps (Pixel6-Repo,
 * docs/phase5/2026-10-13-regdump-*.txt) und der MIPI-DSI-Paketdefinition.
 *
 * Lokal für das Pixel 6, nicht für upstream.
 */
#include <kunit/test.h>
#include <linux/errno.h>
#include <drm/drm_fourcc.h>

#include "gs101_hw.h"

static void gs101_test_rdma_size(struct kunit *test)
{
	KUNIT_EXPECT_EQ(test, gs101_rdma_size(1080, 2400), 0x09600438U);
	/* auf 64 Byte gepolsterte Zeile: 4352 / 4 = 1088 Pixel */
	KUNIT_EXPECT_EQ(test, gs101_rdma_size(1088, 2400), 0x09600440U);
}

static void gs101_test_trig_con(struct kunit *test)
{
	/* 0x3061 = Hook 00-enable-fb.sh (Dauerübertragung), 0x3070 = maskiert */
	KUNIT_EXPECT_EQ(test, gs101_trig_con(0x3061, false), 0x3070U);
	KUNIT_EXPECT_EQ(test, gs101_trig_con(0x3070, true), 0x3061U);
	KUNIT_EXPECT_EQ(test, gs101_trig_con(0x3061, true), 0x3061U);
	KUNIT_EXPECT_EQ(test, gs101_trig_con(0x3070, false), 0x3070U);
}

static void gs101_test_shd_up_req(struct kunit *test)
{
	/* GLOBAL | CMP | Fenster 5 */
	KUNIT_EXPECT_EQ(test, gs101_shd_up_req(), 0x80100020U);
}

static void gs101_test_dpp_format(struct kunit *test)
{
	/* Vorgabe = Bootloader-Belegung; Gegenprobe am Gerät in Aufgabe 5 */
	KUNIT_EXPECT_EQ(test, gs101_dpp_format(DRM_FORMAT_ARGB8888), 0);
	KUNIT_EXPECT_EQ(test, gs101_dpp_format(DRM_FORMAT_XRGB8888), 4);
	KUNIT_EXPECT_EQ(test, gs101_dpp_format(DRM_FORMAT_RGB565), -EINVAL);
}

static const struct gs101_layout gs101_full = {
	.fb_width = 1080, .fb_height = 2400, .pitch = 4320, .cpp = 4,
	.src_w = 1080, .src_h = 2400, .mode_w = 1080, .mode_h = 2400,
};

static void gs101_test_layout(struct kunit *test)
{
	struct gs101_layout l = gs101_full;

	KUNIT_EXPECT_EQ(test, gs101_dpp_check_layout(&l), 0);

	l.pitch = 4352;		/* Polsterung durch panfrost */
	KUNIT_EXPECT_EQ(test, gs101_dpp_check_layout(&l), 0);

	l = gs101_full;
	l.pitch = 4322;		/* kein Vielfaches von 4 */
	KUNIT_EXPECT_EQ(test, gs101_dpp_check_layout(&l), -EINVAL);

	l = gs101_full;
	l.pitch = 4316;		/* kürzer als eine Zeile */
	KUNIT_EXPECT_EQ(test, gs101_dpp_check_layout(&l), -EINVAL);

	l = gs101_full;
	l.cpp = 2;
	KUNIT_EXPECT_EQ(test, gs101_dpp_check_layout(&l), -EINVAL);

	l = gs101_full;
	l.src_x = 8;
	KUNIT_EXPECT_EQ(test, gs101_dpp_check_layout(&l), -EINVAL);

	l = gs101_full;
	l.src_w = 540;
	KUNIT_EXPECT_EQ(test, gs101_dpp_check_layout(&l), -EINVAL);

	l = gs101_full;
	l.fb_height = 1200;
	KUNIT_EXPECT_EQ(test, gs101_dpp_check_layout(&l), -EINVAL);
}

/* Bootloader-Werte aus regdump-1 */
static const struct gs101_decon_boot gs101_boot = {
	.global_con = 0x113, .data_path = 0xB1,
	.wincon = 0x1, .win_end = 0x095F0437,
};

static void gs101_test_decon_boot(struct kunit *test)
{
	struct gs101_decon_boot b = gs101_boot;
	const char *why = NULL;

	KUNIT_EXPECT_EQ(test, gs101_decon_check_boot(&b, &why), 0);

	b.global_con = 0x013;	/* Video-Mode */
	KUNIT_EXPECT_EQ(test, gs101_decon_check_boot(&b, &why), -ENODEV);
	KUNIT_EXPECT_NOT_NULL(test, why);

	b = gs101_boot;
	b.global_con = 0x110;	/* DECON aus */
	KUNIT_EXPECT_EQ(test, gs101_decon_check_boot(&b, &why), -ENODEV);

	b = gs101_boot;
	b.data_path = 0xA1;
	KUNIT_EXPECT_EQ(test, gs101_decon_check_boot(&b, &why), -ENODEV);

	b = gs101_boot;
	b.wincon = 0x11;	/* Kanal 1 */
	KUNIT_EXPECT_EQ(test, gs101_decon_check_boot(&b, &why), -ENODEV);

	b = gs101_boot;
	b.wincon = 0x0;		/* Fenster aus */
	KUNIT_EXPECT_EQ(test, gs101_decon_check_boot(&b, &why), -ENODEV);

	b = gs101_boot;
	b.win_end = 0x04AF0437;	/* halbe Höhe */
	KUNIT_EXPECT_EQ(test, gs101_decon_check_boot(&b, &why), -ENODEV);
}

static void gs101_test_dpp_boot(struct kunit *test)
{
	const char *why = NULL;

	KUNIT_EXPECT_EQ(test, gs101_dpp_check_boot(0x09600438, 0xFAC00000, &why), 0);
	KUNIT_EXPECT_EQ(test, gs101_dpp_check_boot(0x09600438, 0, &why), -ENODEV);
	KUNIT_EXPECT_EQ(test, gs101_dpp_check_boot(0x04B00438, 0xFAC00000, &why), -ENODEV);
}

static void gs101_test_dsim_boot(struct kunit *test)
{
	const char *why = NULL;

	KUNIT_EXPECT_EQ(test, gs101_dsim_check_boot(0x06000351, &why), 0);
	KUNIT_EXPECT_EQ(test, gs101_dsim_check_boot(0x02000351, &why), -ENODEV);
}

static void gs101_test_dsi_hdr(struct kunit *test)
{
	/* DCS-Long-Write mit 3 Byte (0x51 + 2 Byte Helligkeit) */
	static const u8 wr[4] = { 0x39, 0x03, 0x00, 0x00 };
	/* DCS-Read 0x0A (Power-Mode), mit Bus-Turnaround */
	static const u8 rd[4] = { 0x06, 0x0a, 0x00, 0x00 };

	KUNIT_EXPECT_EQ(test, gs101_dsi_hdr_word(wr, false), 0x00000339U);
	KUNIT_EXPECT_EQ(test, gs101_dsi_hdr_word(rd, true), 0x01000a06U);
}

static void gs101_test_dsi_payload(struct kunit *test)
{
	static const u8 p[] = { 0x51, 0x03, 0xff, 0xaa, 0xbb };

	KUNIT_EXPECT_EQ(test, gs101_dsi_payload_word(p, 5, 0), 0xAAFF0351U);
	KUNIT_EXPECT_EQ(test, gs101_dsi_payload_word(p, 5, 4), 0x000000BBU);
	KUNIT_EXPECT_EQ(test, gs101_dsi_payload_word(p, 3, 0), 0x00FF0351U);
}

static void gs101_test_dsi_rx(struct kunit *test)
{
	u8 buf[4] = { };
	size_t ll = 99;

	/* DCS-Short-Read, 1 Byte (Power-Mode 0x9C) */
	KUNIT_EXPECT_EQ(test, gs101_dsi_rx_header(0x00009C21, buf, 1, &ll), 1);
	KUNIT_EXPECT_EQ(test, buf[0], 0x9C);
	KUNIT_EXPECT_EQ(test, ll, 0);

	/* DCS-Short-Read, 2 Byte */
	KUNIT_EXPECT_EQ(test, gs101_dsi_rx_header(0x00347A22, buf, 2, &ll), 2);
	KUNIT_EXPECT_EQ(test, buf[0], 0x7A);
	KUNIT_EXPECT_EQ(test, buf[1], 0x34);

	/* DCS-Long-Read, Wortzahl 3 bzw. 16 (auf rx_len begrenzt) */
	KUNIT_EXPECT_EQ(test, gs101_dsi_rx_header(0x0000031C, buf, 3, &ll), 0);
	KUNIT_EXPECT_EQ(test, ll, 3);
	KUNIT_EXPECT_EQ(test, gs101_dsi_rx_header(0x0000101C, buf, 3, &ll), 0);
	KUNIT_EXPECT_EQ(test, ll, 3);

	/* Acknowledge-and-Error-Report bzw. unbekannter Typ */
	KUNIT_EXPECT_EQ(test, gs101_dsi_rx_header(0x00000002, buf, 1, &ll), -EIO);
	KUNIT_EXPECT_EQ(test, gs101_dsi_rx_header(0x0000002F, buf, 1, &ll), -EPROTO);

	gs101_dsi_rx_unpack(0x00C3B2A1, buf, 3);
	KUNIT_EXPECT_EQ(test, buf[0], 0xA1);
	KUNIT_EXPECT_EQ(test, buf[1], 0xB2);
	KUNIT_EXPECT_EQ(test, buf[2], 0xC3);
}

static struct kunit_case gs101_hw_cases[] = {
	KUNIT_CASE(gs101_test_rdma_size),
	KUNIT_CASE(gs101_test_trig_con),
	KUNIT_CASE(gs101_test_shd_up_req),
	KUNIT_CASE(gs101_test_dpp_format),
	KUNIT_CASE(gs101_test_layout),
	KUNIT_CASE(gs101_test_decon_boot),
	KUNIT_CASE(gs101_test_dpp_boot),
	KUNIT_CASE(gs101_test_dsim_boot),
	KUNIT_CASE(gs101_test_dsi_hdr),
	KUNIT_CASE(gs101_test_dsi_payload),
	KUNIT_CASE(gs101_test_dsi_rx),
	{ }
};

static struct kunit_suite gs101_hw_suite = {
	.name = "gs101-drm-hw",
	.test_cases = gs101_hw_cases,
};
kunit_test_suite(gs101_hw_suite);
```

- [ ] **Schritt 6: Tests laufen lassen – sie müssen scheitern**

Damit der Build nicht am Linker scheitert, erst eine leere `gs101_hw.c` anlegen:
```bash
cd ~/Projekte/Pixel6/linux
printf '// SPDX-License-Identifier: GPL-2.0-only\n#include "gs101_hw.h"\n' > drivers/gpu/drm/gs101/gs101_hw.c
./tools/testing/kunit/kunit.py run --arch=arm64 --make_options LLVM=1 \
	--build_dir=../linux-kunit --kunitconfig=drivers/gpu/drm/gs101 --jobs=24
```
Erwartet: Der Build bricht beim Linken ab mit `undefined reference to 'gs101_rdma_size'` (und weiteren). Das ist der rote Zustand.
Läuft kunit.py mit arm64 gar nicht (QEMU- oder Toolchain-Fehler, kein Linkerfehler): denselben Befehl mit `--arch=x86_64` statt `--arch=arm64` verwenden und das im Logbuch vermerken.

- [ ] **Schritt 7: Helfer implementieren**

`linux/drivers/gpu/drm/gs101/gs101_hw.c`:
```c
// SPDX-License-Identifier: GPL-2.0-only
/*
 * Hardware-unabhängige Helfer des gs101-Anzeigetreibers (siehe gs101_hw.h).
 *
 * Lokal für das Pixel 6, nicht für upstream.
 */
#include <linux/errno.h>
#include <linux/minmax.h>
#include <drm/drm_fourcc.h>
#include <video/mipi_display.h>

#include "gs101_hw.h"
#include "gs101_regs.h"

/* RDMA_SRC_SIZE/RDMA_IMG_SIZE: Höhe in Bit 31:16, Breite in Bit 15:0 */
u32 gs101_rdma_size(u32 width, u32 height)
{
	return ((height & 0xffff) << 16) | (width & 0xffff);
}

/*
 * TRIG_CON wie Android decon_reg_set_trigger() im Hardware-Trigger-Modus:
 * entmaskiert = HW_TRIG_EN, maskiert = HW_TRIG_MASK_DECON. Übrige Bits
 * (Polarität, Slave-Masken) bleiben wie vom Bootloader gesetzt.
 */
u32 gs101_trig_con(u32 cur, bool unmask)
{
	cur &= ~(TRIG_CON_HW_TRIG_EN | TRIG_CON_HW_TRIG_MASK_DECON);
	return cur | (unmask ? TRIG_CON_HW_TRIG_EN : TRIG_CON_HW_TRIG_MASK_DECON);
}

/* Shadow-Update für DECON (global + Kompression) und das Bootloader-Fenster */
u32 gs101_shd_up_req(void)
{
	return SHD_REG_UP_REQ_GLOBAL | SHD_REG_UP_REQ_CMP |
	       SHD_REG_UP_REQ_WIN(GS101_BOOT_WIN);
}

/*
 * Formatcode für RDMA_IN_CTRL_0. Offen laut Spec 4.2: Der Bootloader nutzt 0
 * mit korrekten Farben für a8r8g8b8 (= DRM ARGB8888), die Android-Tabelle
 * nennt 3 bzw. 7. Vorgabe ist die Bootloader-Belegung; die Gegenprobe mit
 * Testbild passiert in Aufgabe 5 (debugfs dpp_format_override).
 */
int gs101_dpp_format(u32 fourcc)
{
	switch (fourcc) {
	case DRM_FORMAT_ARGB8888:
		return 0;
	case DRM_FORMAT_XRGB8888:
		return 4;
	default:
		return -EINVAL;
	}
}

/*
 * Der DPP hat im genutzten Pfad kein Stride-Register: Die Pufferbreite samt
 * Polsterung (pitch / 4) steht in RDMA_SRC_SIZE, der sichtbare Bereich in
 * RDMA_IMG_SIZE. Verlangt wird ein Vollbild ab (0,0) ohne Skalierung.
 */
int gs101_dpp_check_layout(const struct gs101_layout *l)
{
	if (l->cpp != 4 || l->pitch % 4 || l->pitch < l->fb_width * 4)
		return -EINVAL;
	if (l->src_x || l->src_y || l->src_w != l->mode_w ||
	    l->src_h != l->mode_h)
		return -EINVAL;
	if (l->fb_width < l->mode_w || l->fb_height < l->mode_h)
		return -EINVAL;
	if (l->pitch / 4 > 0xffff || l->fb_height > 0xffff)
		return -EINVAL;
	return 0;
}

int gs101_decon_check_boot(const struct gs101_decon_boot *b, const char **why)
{
	const u32 need = GLOBAL_CON_DECON_EN | GLOBAL_CON_DECON_EN_F |
			 GLOBAL_CON_OPERATION_MODE_CMD;

	if ((b->global_con & need) != need) {
		*why = "DECON0 aus oder nicht im Command-Mode";
		return -ENODEV;
	}
	if (b->data_path != GS101_BOOT_DATA_PATH) {
		*why = "Datenpfad ist nicht DSC0+DSC1 -> DSIM0";
		return -ENODEV;
	}
	if (!(b->wincon & WIN_EN) || WIN_CHMAP_GET(b->wincon) != 0) {
		*why = "Fenster 5 nicht aktiv auf Kanal 0";
		return -ENODEV;
	}
	if (b->win_end != (((GS101_MODE_H - 1) << 16) | (GS101_MODE_W - 1))) {
		*why = "Fenster 5 nicht im Vollbild";
		return -ENODEV;
	}
	return 0;
}

int gs101_dpp_check_boot(u32 img_size, u32 base, const char **why)
{
	if (img_size != gs101_rdma_size(GS101_MODE_W, GS101_MODE_H)) {
		*why = "Ebene L0 nicht 1080x2400";
		return -ENODEV;
	}
	if (!base) {
		*why = "Ebene L0 ohne Bildadresse";
		return -ENODEV;
	}
	return 0;
}

int gs101_dsim_check_boot(u32 link_status1, const char **why)
{
	if (!(link_status1 & LINK_STATUS1_CMD_MODE)) {
		*why = "DSIM0 nicht im Command-Mode";
		return -ENODEV;
	}
	return 0;
}

/* DSIM_PKTHDR: Datentyp | Daten0 << 8 | Daten1 << 16 | BTA; ECC rechnet der DSIM */
u32 gs101_dsi_hdr_word(const u8 *hdr, bool bta)
{
	return hdr[0] | (hdr[1] << 8) | (hdr[2] << 16) | (bta ? PKTHDR_BTA : 0);
}

/* Bis zu 4 Nutzdaten-Bytes ab @off, little endian, wie sie DSIM_PAYLOAD erwartet */
u32 gs101_dsi_payload_word(const u8 *buf, size_t len, size_t off)
{
	u32 v = 0;
	size_t i;

	for (i = 0; i < 4 && off + i < len; i++)
		v |= (u32)buf[off + i] << (8 * i);
	return v;
}

/*
 * Wertet das erste Wort aus DSIM_RXFIFO aus (wie Android dsim_read_data()).
 * Kurze Antworten landen direkt in @buf (Rückgabe: Anzahl Bytes). Bei langen
 * liefert @long_len die Nutzdatenlänge, begrenzt auf @rx_len; der Aufrufer
 * holt sie wortweise mit gs101_dsi_rx_unpack() (Rückgabe 0).
 */
int gs101_dsi_rx_header(u32 word, u8 *buf, size_t rx_len, size_t *long_len)
{
	size_t n;

	*long_len = 0;
	switch (word & 0xff) {
	case MIPI_DSI_RX_ACKNOWLEDGE_AND_ERROR_REPORT:
		return -EIO;
	case MIPI_DSI_RX_END_OF_TRANSMISSION:
		return 0;
	case MIPI_DSI_RX_DCS_SHORT_READ_RESPONSE_2BYTE:
	case MIPI_DSI_RX_GENERIC_SHORT_READ_RESPONSE_2BYTE:
		n = min_t(size_t, rx_len, 2);
		break;
	case MIPI_DSI_RX_DCS_SHORT_READ_RESPONSE_1BYTE:
	case MIPI_DSI_RX_GENERIC_SHORT_READ_RESPONSE_1BYTE:
		n = min_t(size_t, rx_len, 1);
		break;
	case MIPI_DSI_RX_DCS_LONG_READ_RESPONSE:
	case MIPI_DSI_RX_GENERIC_LONG_READ_RESPONSE:
		*long_len = min_t(size_t, rx_len, (word >> 8) & 0xffff);
		return 0;
	default:
		return -EPROTO;
	}
	gs101_dsi_rx_unpack(word >> 8, buf, n);
	return n;
}

void gs101_dsi_rx_unpack(u32 word, u8 *buf, size_t n)
{
	size_t i;

	for (i = 0; i < n && i < 4; i++)
		buf[i] = (word >> (8 * i)) & 0xff;
}
```

- [ ] **Schritt 8: Tests laufen lassen – sie müssen bestehen**

Ausführen: denselben `kunit.py`-Befehl wie in Schritt 6 (bzw. die x86_64-Variante).
Erwartet: `Testing complete. Ran 11 tests: passed: 11`.

- [ ] **Schritt 9: Commits**

```bash
cd ~/Projekte/Pixel6/linux && git add -A drivers/gpu/drm && git commit -q -m "drm/gs101: reine Helfer und KUnit-Tests (Phase 5a)"
cd ~/Projekte/Pixel6 && git add .gitignore && git commit -m "Phase 5a: Kernel-Arbeitsbaum linux/ ignorieren" && git push
```

---

### Aufgabe 3: Gerätebaum und Bausteine DECON/DPP/DSIM (Übernahme prüfen, debugfs)

Die drei Treiber binden, prüfen den Bootloader-Zustand und halten die Takte. Ein DRM-Gerät gibt es noch nicht; simpledrm bleibt unverändert. Dazu kommen `cma=128M` und die phoc-Skalierung für `DSI-1`.

**Dateien:**
- Neu: `linux/drivers/gpu/drm/gs101/{gs101_drm.h,gs101_drm_drv.c,gs101_decon.c,gs101_dpp.c,gs101_dsim.c}`
- Ändern: `linux/drivers/gpu/drm/gs101/Makefile`
- Ändern: `linux/arch/arm64/boot/dts/exynos/google/gs101.dtsi` (nach dem Knoten `sysreg_dpu: syscon@1c020000 { … };`)
- Ändern: `linux/arch/arm64/boot/dts/exynos/google/gs101-oriole.dts` (am Dateiende)
- Neu: `scripts/export-gs101-display.sh`
- Ändern: `pmaports/device/testing/linux-postmarketos-gs101/{APKBUILD,config-postmarketos-gs101.aarch64}`, neu `0006-drm-gs101-display.patch` und `0008-dts-gs101-display.patch`
- Ändern: `pmaports/device/testing/device-google-oriole/{kernel-cmdline.conf,phoc.ini,APKBUILD}`

**Schnittstellen:**
- Liefert (`gs101_drm.h`): `extern struct platform_driver gs101_decon_driver, gs101_dpp_driver, gs101_dsim_driver;` und `extern struct dentry *gs101_debugfs_root;`
- Liefert (Sysfs, ohne root lesbar): `/sys/bus/platform/devices/1c300000.display-controller/frame_count`
- Liefert (debugfs, root): `/sys/kernel/debug/gs101-drm/{decon,dpp,dsim}`

- [ ] **Schritt 1: Gemeinsamer Header und Modul-Init**

`linux/drivers/gpu/drm/gs101/gs101_drm.h`:
```c
/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Gemeinsame Deklarationen des gs101-Anzeigetreibers.
 *
 * Lokal für das Pixel 6, nicht für upstream.
 */
#ifndef __GS101_DRM_H__
#define __GS101_DRM_H__

#include <linux/platform_device.h>

struct dentry;

extern struct platform_driver gs101_decon_driver;
extern struct platform_driver gs101_dpp_driver;
extern struct platform_driver gs101_dsim_driver;

/* debugfs-Verzeichnis „gs101-drm“, angelegt beim Laden des Moduls */
extern struct dentry *gs101_debugfs_root;

#endif
```

`linux/drivers/gpu/drm/gs101/gs101_drm_drv.c`:
```c
// SPDX-License-Identifier: GPL-2.0-only
/*
 * DRM-Treiber für die Anzeige des Google gs101 (Pixel 6), Phase 5a:
 * übernimmt die vom Bootloader eingerichtete Kette DECON0 → DSC → DSIM0
 * → Panel. Spec: Pixel6-Repo, docs/superpowers/specs/
 * 2026-10-13-pixel6-phase5a-display-treiber-design.md
 *
 * Lokal für das Pixel 6, nicht für upstream.
 */
#include <linux/debugfs.h>
#include <linux/module.h>
#include <linux/platform_device.h>

#include "gs101_drm.h"

struct dentry *gs101_debugfs_root;

/* Reihenfolge = Bind-Reihenfolge: DPP (Ebene) vor DECON (CRTC) vor DSIM */
static struct platform_driver * const gs101_drivers[] = {
	&gs101_dpp_driver,
	&gs101_decon_driver,
	&gs101_dsim_driver,
};

static int __init gs101_drm_init(void)
{
	gs101_debugfs_root = debugfs_create_dir("gs101-drm", NULL);
	return platform_register_drivers(gs101_drivers,
					 ARRAY_SIZE(gs101_drivers));
}
/* Kein module_exit: Entladen würde die Takte der laufenden Anzeige abgeben (Spec 4.5). */
module_init(gs101_drm_init);

MODULE_DESCRIPTION("Google gs101: Anzeige (DECON/DPP/DSIM)");
MODULE_LICENSE("GPL");
```

- [ ] **Schritt 2: DECON-Treiber (Übernahme)**

`linux/drivers/gpu/drm/gs101/gs101_decon.c`:
```c
// SPDX-License-Identifier: GPL-2.0-only
/*
 * DECON0 – Display-Controller des gs101. Hier: Register abbilden, Takte
 * halten, Bootloader-Zustand prüfen. Die CRTC kommt in Aufgabe 5 dazu.
 *
 * Lokal für das Pixel 6, nicht für upstream.
 */
#include <linux/clk.h>
#include <linux/debugfs.h>
#include <linux/io.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/seq_file.h>
#include <linux/sysfs.h>

#include "gs101_drm.h"
#include "gs101_hw.h"
#include "gs101_regs.h"

struct gs101_decon {
	struct device *dev;
	void __iomem *main;
	void __iomem *win;
	void __iomem *wincon;
	struct clk_bulk_data *clks;
};

/* Bildzähler ohne root lesbar: steht er still, wird nichts übertragen */
static ssize_t frame_count_show(struct device *dev,
				struct device_attribute *attr, char *buf)
{
	struct gs101_decon *decon = dev_get_drvdata(dev);

	return sysfs_emit(buf, "%u\n", readl(decon->main + DECON_FRAME_COUNT));
}
static DEVICE_ATTR_RO(frame_count);

static struct attribute *gs101_decon_attrs[] = {
	&dev_attr_frame_count.attr,
	NULL
};
ATTRIBUTE_GROUPS(gs101_decon);

static int gs101_decon_show(struct seq_file *s, void *data)
{
	struct gs101_decon *decon = dev_get_drvdata(s->private);

	seq_printf(s, "FRAME_COUNT    %u\n", readl(decon->main + DECON_FRAME_COUNT));
	seq_printf(s, "GLOBAL_CON     0x%08x\n", readl(decon->main + DECON_GLOBAL_CON));
	seq_printf(s, "TRIG_CON       0x%08x\n", readl(decon->main + DECON_TRIG_CON));
	seq_printf(s, "SHD_REG_UP_REQ 0x%08x\n", readl(decon->main + DECON_SHD_REG_UP_REQ));
	seq_printf(s, "INT_EN         0x%08x\n", readl(decon->main + DECON_INT_EN));
	seq_printf(s, "INT_PEND       0x%08x\n", readl(decon->main + DECON_INT_PEND));
	seq_printf(s, "INT_PEND_EXTRA 0x%08x\n", readl(decon->main + DECON_INT_PEND_EXTRA));
	return 0;
}

static int gs101_decon_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	struct gs101_decon_boot boot;
	struct gs101_decon *decon;
	const char *why;
	int ret;

	decon = devm_kzalloc(dev, sizeof(*decon), GFP_KERNEL);
	if (!decon)
		return -ENOMEM;
	decon->dev = dev;
	platform_set_drvdata(pdev, decon);

	decon->main = devm_platform_ioremap_resource_byname(pdev, "main");
	if (IS_ERR(decon->main))
		return PTR_ERR(decon->main);
	decon->win = devm_platform_ioremap_resource_byname(pdev, "win");
	if (IS_ERR(decon->win))
		return PTR_ERR(decon->win);
	decon->wincon = devm_platform_ioremap_resource_byname(pdev, "wincon");
	if (IS_ERR(decon->wincon))
		return PTR_ERR(decon->wincon);

	/*
	 * Die cmu_dpu-Takte laufen schon (Bootloader); einschalten erhöht nur
	 * den Referenzzähler, damit niemand sie abschaltet.
	 */
	ret = devm_clk_bulk_get_all_enabled(dev, &decon->clks);
	if (ret < 0)
		return dev_err_probe(dev, ret, "cmu_dpu-Takte fehlen\n");

	boot.global_con = readl(decon->main + DECON_GLOBAL_CON);
	boot.data_path = readl(decon->main + DECON_DATA_PATH_CON_0);
	boot.wincon = readl(decon->wincon + DECON_WIN_OFFSET(GS101_BOOT_WIN) +
			    WINCON_CON_WIN);
	boot.win_end = readl(decon->win + DECON_WIN_OFFSET(GS101_BOOT_WIN) +
			     WIN_END_POSITION);
	ret = gs101_decon_check_boot(&boot, &why);
	if (ret)
		return dev_err_probe(dev, ret,
			"Bootzustand passt nicht: %s (GLOBAL_CON 0x%08x DATA_PATH 0x%08x WINCON 0x%08x WIN_END 0x%08x) - simpledrm bleibt\n",
			why, boot.global_con, boot.data_path, boot.wincon,
			boot.win_end);

	dev_info(dev, "DECON0 Version 0x%08x übernommen (TRIG_CON 0x%08x, Bildzähler %u)\n",
		 readl(decon->main + DECON_VERSION),
		 readl(decon->main + DECON_TRIG_CON),
		 readl(decon->main + DECON_FRAME_COUNT));
	debugfs_create_devm_seqfile(dev, "decon", gs101_debugfs_root,
				    gs101_decon_show);
	return 0;
}

static const struct of_device_id gs101_decon_of_match[] = {
	{ .compatible = "google,gs101-decon" },
	{ }
};
MODULE_DEVICE_TABLE(of, gs101_decon_of_match);

struct platform_driver gs101_decon_driver = {
	.probe = gs101_decon_probe,
	.driver = {
		.name = "gs101-decon",
		.of_match_table = gs101_decon_of_match,
		.dev_groups = gs101_decon_groups,
		.suppress_bind_attrs = true,
	},
};
```

- [ ] **Schritt 3: DPP-Treiber (Übernahme)**

`linux/drivers/gpu/drm/gs101/gs101_dpp.c`:
```c
// SPDX-License-Identifier: GPL-2.0-only
/*
 * DPP L0 (DPU_DMA + DPP) des gs101: holt das Bild aus dem Speicher. Hier:
 * Register abbilden, Takte halten, Bootloader-Zustand prüfen. Die Ebene
 * kommt in Aufgabe 5 dazu.
 *
 * Lokal für das Pixel 6, nicht für upstream.
 */
#include <linux/clk.h>
#include <linux/debugfs.h>
#include <linux/dma-mapping.h>
#include <linux/io.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/seq_file.h>

#include "gs101_drm.h"
#include "gs101_hw.h"
#include "gs101_regs.h"

struct gs101_dpp {
	struct device *dev;
	void __iomem *dma;
	void __iomem *dpp;
	struct clk_bulk_data *clks;
};

static int gs101_dpp_show(struct seq_file *s, void *data)
{
	struct gs101_dpp *dpp = dev_get_drvdata(s->private);
	static const struct {
		const char *name;
		u32 reg;
	} regs[] = {
		{ "RDMA_ENABLE     ", RDMA_ENABLE },
		{ "RDMA_IN_CTRL_0  ", RDMA_IN_CTRL_0 },
		{ "RDMA_SRC_SIZE   ", RDMA_SRC_SIZE },
		{ "RDMA_SRC_OFFSET ", RDMA_SRC_OFFSET },
		{ "RDMA_IMG_SIZE   ", RDMA_IMG_SIZE },
		{ "RDMA_BASEADDR_Y8", RDMA_BASEADDR_Y8 },
	};
	unsigned int i;

	/* Spalte 2 = Schattenregister: das, was die Hardware gerade benutzt */
	for (i = 0; i < ARRAY_SIZE(regs); i++)
		seq_printf(s, "%s 0x%08x  Schatten 0x%08x\n", regs[i].name,
			   readl(dpp->dma + regs[i].reg),
			   readl(dpp->dma + DMA_SHD_OFFSET + regs[i].reg));
	return 0;
}

static int gs101_dpp_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	struct gs101_dpp *dpp;
	const char *why;
	u32 size, base;
	int ret;

	dpp = devm_kzalloc(dev, sizeof(*dpp), GFP_KERNEL);
	if (!dpp)
		return -ENOMEM;
	dpp->dev = dev;
	platform_set_drvdata(pdev, dpp);

	dpp->dma = devm_platform_ioremap_resource_byname(pdev, "dma");
	if (IS_ERR(dpp->dma))
		return PTR_ERR(dpp->dma);
	dpp->dpp = devm_platform_ioremap_resource_byname(pdev, "dpp");
	if (IS_ERR(dpp->dpp))
		return PTR_ERR(dpp->dpp);

	/* RDMA_BASEADDR_Y8 hat 32 Bit, die SysMMU bleibt umgangen (Spec 4.1) */
	ret = dma_set_mask_and_coherent(dev, DMA_BIT_MASK(32));
	if (ret)
		return dev_err_probe(dev, ret, "keine 32-Bit-DMA-Maske\n");

	ret = devm_clk_bulk_get_all_enabled(dev, &dpp->clks);
	if (ret < 0)
		return dev_err_probe(dev, ret, "cmu_dpu-Takte fehlen\n");

	size = readl(dpp->dma + RDMA_IMG_SIZE);
	base = readl(dpp->dma + RDMA_BASEADDR_Y8);
	ret = gs101_dpp_check_boot(size, base, &why);
	if (ret)
		return dev_err_probe(dev, ret,
			"Bootzustand passt nicht: %s (IMG_SIZE 0x%08x BASEADDR 0x%08x) - simpledrm bleibt\n",
			why, size, base);

	dev_info(dev, "DPP L0 Version 0x%08x/0x%08x übernommen, Bild bei 0x%08x\n",
		 readl(dpp->dpp + DPP_COM_VERSION),
		 readl(dpp->dma + GLB_DPU_DMA_VERSION), base);
	debugfs_create_devm_seqfile(dev, "dpp", gs101_debugfs_root,
				    gs101_dpp_show);
	return 0;
}

static const struct of_device_id gs101_dpp_of_match[] = {
	{ .compatible = "google,gs101-dpp" },
	{ }
};
MODULE_DEVICE_TABLE(of, gs101_dpp_of_match);

struct platform_driver gs101_dpp_driver = {
	.probe = gs101_dpp_probe,
	.driver = {
		.name = "gs101-dpp",
		.of_match_table = gs101_dpp_of_match,
		.suppress_bind_attrs = true,
	},
};
```

- [ ] **Schritt 4: DSIM-Treiber (Übernahme)**

`linux/drivers/gpu/drm/gs101/gs101_dsim.c`:
```c
// SPDX-License-Identifier: GPL-2.0-only
/*
 * DSIM0 – MIPI-DSI-Controller des gs101. Hier: Register abbilden und den
 * Bootloader-Zustand prüfen. CMU_DISP hat keinen Mainline-Treiber; die
 * Takte bleiben, wie der Bootloader sie gesetzt hat.
 *
 * Lokal für das Pixel 6, nicht für upstream.
 */
#include <linux/debugfs.h>
#include <linux/io.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/seq_file.h>

#include "gs101_drm.h"
#include "gs101_hw.h"
#include "gs101_regs.h"

struct gs101_dsim {
	struct device *dev;
	void __iomem *regs;
};

static int gs101_dsim_show(struct seq_file *s, void *data)
{
	struct gs101_dsim *dsim = dev_get_drvdata(s->private);
	static const struct {
		const char *name;
		u32 reg;
	} regs[] = {
		{ "VERSION     ", DSIM_VERSION },
		{ "LINK_STATUS0", DSIM_LINK_STATUS0 },
		{ "LINK_STATUS1", DSIM_LINK_STATUS1 },
		{ "LINK_STATUS2", DSIM_LINK_STATUS2 },
		{ "LINK_STATUS3", DSIM_LINK_STATUS3 },
		{ "MIPI_STATUS ", DSIM_MIPI_STATUS },
		{ "ESCMODE     ", DSIM_ESCMODE },
		{ "INTSRC      ", DSIM_INTSRC },
		{ "FIFOCTRL    ", DSIM_FIFOCTRL },
	};
	unsigned int i;

	for (i = 0; i < ARRAY_SIZE(regs); i++)
		seq_printf(s, "%s 0x%08x\n", regs[i].name,
			   readl(dsim->regs + regs[i].reg));
	return 0;
}

static int gs101_dsim_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	struct gs101_dsim *dsim;
	const char *why;
	u32 status1;
	int ret;

	dsim = devm_kzalloc(dev, sizeof(*dsim), GFP_KERNEL);
	if (!dsim)
		return -ENOMEM;
	dsim->dev = dev;
	platform_set_drvdata(pdev, dsim);

	dsim->regs = devm_platform_ioremap_resource_byname(pdev, "dsi");
	if (IS_ERR(dsim->regs))
		return PTR_ERR(dsim->regs);

	status1 = readl(dsim->regs + DSIM_LINK_STATUS1);
	ret = gs101_dsim_check_boot(status1, &why);
	if (ret)
		return dev_err_probe(dev, ret,
			"Bootzustand passt nicht: %s (LINK_STATUS1 0x%08x) - simpledrm bleibt\n",
			why, status1);

	dev_info(dev, "DSIM0 Version 0x%08x übernommen (Command-Mode)\n",
		 readl(dsim->regs + DSIM_VERSION));
	debugfs_create_devm_seqfile(dev, "dsim", gs101_debugfs_root,
				    gs101_dsim_show);
	return 0;
}

static const struct of_device_id gs101_dsim_of_match[] = {
	{ .compatible = "google,gs101-dsim" },
	{ }
};
MODULE_DEVICE_TABLE(of, gs101_dsim_of_match);

struct platform_driver gs101_dsim_driver = {
	.probe = gs101_dsim_probe,
	.driver = {
		.name = "gs101-dsim",
		.of_match_table = gs101_dsim_of_match,
		.suppress_bind_attrs = true,
	},
};
```

- [ ] **Schritt 5: Makefile erweitern**

In `linux/drivers/gpu/drm/gs101/Makefile` die Zeile `gs101-drm-y := gs101_hw.o` ersetzen durch:
```make
gs101-drm-y := gs101_drm_drv.o gs101_decon.o gs101_dpp.o gs101_dsim.o gs101_hw.o
```

- [ ] **Schritt 6: Gerätebaum**

In `linux/arch/arm64/boot/dts/exynos/google/gs101.dtsi` direkt nach dem Knoten `sysreg_dpu: syscon@1c020000 { … };` (vor `cmu_top`) einfügen:
```dts
		dpp0: dpp@1c0b0000 {
			compatible = "google,gs101-dpp";
			reg = <0x1c0b0000 0x1000>, <0x1c0d0000 0x1000>;
			reg-names = "dma", "dpp";
			interrupts = <GIC_SPI 354 IRQ_TYPE_LEVEL_HIGH 0>,
				     <GIC_SPI 361 IRQ_TYPE_LEVEL_HIGH 0>;
			interrupt-names = "dma", "dpp";
			clocks = <&cmu_dpu CLK_GOUT_DPU_PCLK>,
				 <&cmu_dpu CLK_GOUT_DPU_CLK_DPU_BUSP_CLK>,
				 <&cmu_dpu CLK_GOUT_DPU_CLK_DPU_BUSD_CLK>,
				 <&cmu_dpu CLK_GOUT_DPU_DPUF_ACLK_DMA>,
				 <&cmu_dpu CLK_GOUT_DPU_DPUF_ACLK_DPP>;
			clock-names = "pclk", "busp", "busd", "aclk_dma", "aclk_dpp";
			status = "disabled";
		};

		dsim0: dsi@1c2c0000 {
			compatible = "google,gs101-dsim";
			reg = <0x1c2c0000 0x300>, <0x1c2e0100 0x700>,
			      <0x1c2e0000 0x100>;
			reg-names = "dsi", "dphy", "dphy-bias";
			interrupts = <GIC_SPI 345 IRQ_TYPE_LEVEL_HIGH 0>;
			#address-cells = <1>;
			#size-cells = <0>;
			status = "disabled";
		};

		decon0: display-controller@1c300000 {
			compatible = "google,gs101-decon";
			reg = <0x1c300000 0x6000>, <0x1c310000 0x6000>,
			      <0x1c320000 0x10000>, <0x1c330000 0x6000>;
			reg-names = "main", "win", "sub", "wincon";
			interrupts = <GIC_SPI 338 IRQ_TYPE_LEVEL_HIGH 0>,
				     <GIC_SPI 337 IRQ_TYPE_LEVEL_HIGH 0>,
				     <GIC_SPI 336 IRQ_TYPE_LEVEL_HIGH 0>;
			interrupt-names = "frame_start", "frame_done", "extra";
			clocks = <&cmu_dpu CLK_GOUT_DPU_PCLK>,
				 <&cmu_dpu CLK_GOUT_DPU_CLK_DPU_BUSP_CLK>,
				 <&cmu_dpu CLK_GOUT_DPU_CLK_DPU_BUSD_CLK>,
				 <&cmu_dpu CLK_GOUT_DPU_DPUF_ACLK_DMA>,
				 <&cmu_dpu CLK_GOUT_DPU_DPUF_ACLK_DPP>;
			clock-names = "pclk", "busp", "busd", "aclk_dma", "aclk_dpp";
			status = "disabled";
		};
```
Am Ende von `linux/arch/arm64/boot/dts/exynos/google/gs101-oriole.dts` anhängen:
```dts

&decon0 {
	status = "okay";
};

&dpp0 {
	status = "okay";
};

&dsim0 {
	status = "okay";
};
```

- [ ] **Schritt 7: Kernel-Config und Übersetzungsprüfung auf dem Host**

```bash
cd ~/Projekte/Pixel6/linux
P=~/Projekte/Pixel6/pmaports/device/testing/linux-postmarketos-gs101
scripts/config --file $P/config-postmarketos-gs101.aarch64 --module DRM_GS101
mkdir -p ../linux-out && cp $P/config-postmarketos-gs101.aarch64 ../linux-out/.config
make ARCH=arm64 LLVM=1 O=../linux-out olddefconfig
grep -E "^CONFIG_(DRM_GS101|DRM_MIPI_DSI|DRM_BRIDGE_CONNECTOR|DRM_GEM_DMA_HELPER)=" ../linux-out/.config
make ARCH=arm64 LLVM=1 O=../linux-out -j24 modules_prepare
make ARCH=arm64 LLVM=1 O=../linux-out -j24 W=1 drivers/gpu/drm/gs101/ 2>&1 | grep -E "warning|error" ; echo "exit=${PIPESTATUS[0]}"
make ARCH=arm64 LLVM=1 O=../linux-out exynos/google/gs101-oriole.dtb 2>&1 | tail -3
```
Erwartet:
- `CONFIG_DRM_GS101=m`, `CONFIG_DRM_MIPI_DSI=y`, `CONFIG_DRM_BRIDGE_CONNECTOR=y`, `CONFIG_DRM_GEM_DMA_HELPER=y`
- keine Warnung und kein Fehler in `gs101/`, `exit=0`
- dtb ohne Fehler

- [ ] **Schritt 8: Export-Skript und Patches**

`scripts/export-gs101-display.sh` (ausführbar, `chmod +x`):
```sh
#!/bin/sh
# Exportiert die gs101-Anzeige-Änderungen aus dem Kernel-Arbeitsbaum linux/
# als pmaports-Patches 0006–0008 (Spec 5a, Abschnitt 4.1). Leere Patches
# werden nicht geschrieben (abuild bricht an leeren Patches ab).
set -eu
R="$HOME/Projekte/Pixel6"
K="$R/linux"
P="$R/pmaports/device/testing/linux-postmarketos-gs101"

out() { # Datei Betreff Pfade…
	f="$P/$1"; s="$2"; shift 2
	d=$(git -C "$K" diff gs101-basis HEAD -- "$@")
	if [ -z "$d" ]; then rm -f "$f"; return; fi
	{
		printf 'From: Rocho-EL-Locho <222026832+Rocho-EL-Locho@users.noreply.github.com>\n'
		printf 'Subject: [PATCH] %s (lokal)\n\n' "$s"
		printf 'Lokal für das Pixel 6, nicht für upstream.\n\n'
		printf '%s\n' "$d"
	} > "$f"
	echo "$f: $(grep -c '^+' "$f") Zeilen +"
}

out 0006-drm-gs101-display.patch "drm/gs101: Anzeigetreiber DECON/DPP/DSIM" \
	drivers/gpu/drm/gs101 drivers/gpu/drm/Kconfig drivers/gpu/drm/Makefile
out 0007-drm-panel-samsung-s6e3fc3.patch "drm/panel: Samsung S6E3FC3 (Pixel 6)" \
	drivers/gpu/drm/panel
out 0008-dts-gs101-display.patch "arm64: dts: gs101: Anzeigekette und Panel" \
	arch/arm64/boot/dts
```
Dann:
```bash
cd ~/Projekte/Pixel6/linux && git add -A && git commit -q -m "drm/gs101: Bausteine DECON/DPP/DSIM, DT-Knoten (Übernahme prüfen)"
~/Projekte/Pixel6/scripts/export-gs101-display.sh
```
Erwartet: `0006-…` und `0008-…` werden geschrieben; `0007` existiert noch nicht.

- [ ] **Schritt 9: APKBUILD des Kernels**

In `pmaports/device/testing/linux-postmarketos-gs101/APKBUILD`:
- `pkgrel=12` → `pkgrel=13`
- in `source=` nach der Zeile `	0005-max17042-kapazitaet-oriole.patch` zwei Zeilen einfügen:
```
	0006-drm-gs101-display.patch
	0008-dts-gs101-display.patch
```

- [ ] **Schritt 10: Gerätepaket – CMA und phoc-Ausgabe `DSI-1`**

An `pmaports/device/testing/device-google-oriole/kernel-cmdline.conf` anhängen:
```
# Bildpuffer der gs101-Anzeige kommen aus dem CMA-Bereich (Phase 5a)
cma=128M
```
`pmaports/device/testing/device-google-oriole/phoc.ini` vollständig ersetzen durch:
```ini
# Pixel 6 (oriole): Skalierung fest auf 2.5.
# Unknown-1 = simpledrm (Rückfall, meldet keine echte Panelgröße),
# DSI-1 = gs101-drm (Phase 5a). Ersetzt /usr/share/phosh/phoc.ini vollständig.
[output:Unknown-1]
scale = 2.5

[output:DSI-1]
scale = 2.5
```
In `pmaports/device/testing/device-google-oriole/APKBUILD` `pkgrel=6` → `pkgrel=7`.

- [ ] **Schritt 11: Gerätepaket bauen, pmaports-Commit, Patch-Export**

```bash
cd ~/Projekte/Pixel6/pmaports && pmbootstrap checksum device-google-oriole
tmux send-keys -t pixel6-build:0.0 'cd ~/Projekte/Pixel6/pmaports && pmbootstrap build --lax device-google-oriole' Enter
```
Danach Gerätetest-Ablauf G2–G3 für den Kernel mit r13. Wenn beide Pakete gebaut sind:
```bash
cd ~/Projekte/Pixel6/pmaports && git add -A device/testing/linux-postmarketos-gs101 device/testing/device-google-oriole
git commit -m "local: linux-postmarketos-gs101: gs101-drm Bausteine (Übernahme), pkgrel 13; device-google-oriole: cma=128M, phoc DSI-1, pkgrel 7"
cd ~/Projekte/Pixel6 && find patches/pmaports -name "*.patch" -delete
git -C pmaports format-patch -q origin/main..HEAD -o "$PWD/patches/pmaports/"
git add patches/pmaports scripts/export-gs101-display.sh && git commit -m "Phase 5a: Bausteine DECON/DPP/DSIM, Export-Skript" && git push
```

- [ ] **Schritt 12: Gerätetest mit r13**

Gerätetest-Ablauf G4–G8. Bei G4/G5 zusätzlich `device-google-oriole-6-r7.apk` kopieren und im selben `apk add` installieren.
Dann prüfen:
```bash
ssh user@172.16.42.1 'journalctl -k -b --no-pager | grep -E "gs101-(decon|dpp|dsim)|cma|Bootzustand"; cat /proc/cmdline | grep -o "cma=[^ ]*"; F=/sys/bus/platform/devices/1c300000.display-controller/frame_count; cat $F; sleep 5; cat $F; cat /etc/phosh/phoc.ini | grep DSI-1'
```
Erwartet:
- drei Zeilen „… übernommen“ (DECON0 Version `0x06010000`, DPP „Bild bei 0xfac00000“, DSIM0 Version `0x02060000`), keine Meldung „Bootzustand passt nicht“
- eine CMA-Zeile mit 128 MiB und einer Adresse **unter** `0x100000000`
- `cma=128M` auf der Kommandozeile
- der Bildzähler steigt in 5 s um etwa 300 (die Dauerübertragung des Hooks läuft noch)
- `[output:DSI-1]` ist in phoc.ini

Nutzer: `! ssh -t user@172.16.42.1 'sudo cat /sys/kernel/debug/gs101-drm/decon /sys/kernel/debug/gs101-drm/dpp /sys/kernel/debug/gs101-drm/dsim'`. Erwartet: Werte wie im Dump `docs/phase5/2026-10-13-regdump-2.txt` (z. B. `TRIG_CON 0x00003061`, `RDMA_BASEADDR_Y8 0xfac00000`).
Nutzer bestätigt: Bild und Touch unverändert.
Liegt die CMA-Adresse über 4 GiB: anhalten und im Logbuch vermerken; dann folgt ein eigener Schritt mit einem `linux,cma`-Bereich im DT (Spec 6).

- [ ] **Schritt 13: Logbuch, Status, Commit**

Logbuch-Eintrag (G9) mit den Meldungen und der CMA-Adresse. In `CLAUDE.md` unter Status bei Phase 5: „5a Aufgabe 3 ✅ (r13 RAM-Boot: Bausteine binden, Übernahme ok)“.
```bash
cd ~/Projekte/Pixel6 && git add logbuch.md CLAUDE.md && git commit -m "Phase 5a: r13 – Bausteine binden auf dem Gerät" && git push
```

---

### Aufgabe 4: DSI-Host und Panel-Treiber (Helligkeit, echtes Aus/An)

Der DSIM wird DSI-Host, und das Panel hängt sich an. Getestet wird noch **ohne** DRM-Gerät, während simpledrm weiter das Bild liefert:
- Helligkeit über sysfs
- Panel-ID per DCS-Lesen
- Panel aus und wieder an über einen debugfs-Testschalter, mit Strommessung

**Dateien:**
- Ersetzen: `linux/drivers/gpu/drm/gs101/gs101_dsim.c`
- Neu: `linux/drivers/gpu/drm/panel/panel-samsung-s6e3fc3.c`
- Ändern: `linux/drivers/gpu/drm/panel/Kconfig` (vor `config DRM_PANEL_SAMSUNG_S6E3HA2`), `linux/drivers/gpu/drm/panel/Makefile` (nach `obj-$(CONFIG_DRM_PANEL_SAMSUNG_S6E3FC2X01) += panel-samsung-s6e3fc2x01.o`)
- Ändern: `linux/arch/arm64/boot/dts/exynos/google/gs101-oriole.dts`
- Ändern: `pmaports/…/linux-postmarketos-gs101/{APKBUILD,config-…}`, neu `0007-…patch`
- Neu: `~/panelaus.sh` auf dem Handy (Messskript)

**Schnittstellen:**
- Liefert (DSIM): `struct gs101_dsim` mit den Feldern `host` (`struct mipi_dsi_host`), `panel` (`struct drm_panel *`, gesetzt bei `attach`) und `cmd_lock`. Das Modulparameter `gs101_drm.lp_cmds` (bool, 0644) schaltet auf LP-Befehle um.
- Liefert (Panel): Backlight `/sys/class/backlight/s6e3fc3` (0–2047); debugfs `/sys/kernel/debug/panel-s6e3fc3/power` (nur Schreiben: `0` = aus, `1` = an). Der Schalter wird in Aufgabe 5 wieder entfernt.

- [ ] **Schritt 1: DSIM mit DSI-Host**

`linux/drivers/gpu/drm/gs101/gs101_dsim.c` vollständig ersetzen durch:
```c
// SPDX-License-Identifier: GPL-2.0-only
/*
 * DSIM0 – MIPI-DSI-Controller des gs101, DSI-Host für das Panel.
 * Befehle gehen wie bei Android im HS-Modus über die SFR-FIFOs
 * (DSIM_PAYLOAD/DSIM_PKTHDR); der DSIM verschachtelt sie selbst mit den
 * Bildübertragungen. CMU_DISP hat keinen Mainline-Treiber; die Takte und
 * die PLL bleiben, wie der Bootloader sie gesetzt hat (eigene Init in 5b).
 *
 * Lokal für das Pixel 6, nicht für upstream.
 */
#include <linux/debugfs.h>
#include <linux/io.h>
#include <linux/iopoll.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/seq_file.h>

#include <drm/drm_mipi_dsi.h>
#include <drm/drm_panel.h>
#include <video/mipi_display.h>

#include "gs101_drm.h"
#include "gs101_hw.h"
#include "gs101_regs.h"

#define GS101_DSIM_FIFO_TIMEOUT_US	20000
#define GS101_DSIM_RX_TIMEOUT_US	100000

static bool lp_cmds;
module_param(lp_cmds, bool, 0644);
MODULE_PARM_DESC(lp_cmds, "DSI-Befehle im LP- statt HS-Modus senden (Notschalter, Spec 4.3)");

struct gs101_dsim {
	struct device *dev;
	void __iomem *regs;
	struct mutex cmd_lock;		/* SFR-FIFOs, ESCMODE */
	struct mipi_dsi_host host;
	struct drm_panel *panel;
};

static inline struct gs101_dsim *host_to_dsim(struct mipi_dsi_host *host)
{
	return container_of(host, struct gs101_dsim, host);
}

static int gs101_dsim_show(struct seq_file *s, void *data)
{
	struct gs101_dsim *dsim = dev_get_drvdata(s->private);
	static const struct {
		const char *name;
		u32 reg;
	} regs[] = {
		{ "VERSION     ", DSIM_VERSION },
		{ "LINK_STATUS0", DSIM_LINK_STATUS0 },
		{ "LINK_STATUS1", DSIM_LINK_STATUS1 },
		{ "LINK_STATUS2", DSIM_LINK_STATUS2 },
		{ "LINK_STATUS3", DSIM_LINK_STATUS3 },
		{ "MIPI_STATUS ", DSIM_MIPI_STATUS },
		{ "ESCMODE     ", DSIM_ESCMODE },
		{ "INTSRC      ", DSIM_INTSRC },
		{ "FIFOCTRL    ", DSIM_FIFOCTRL },
	};
	unsigned int i;

	for (i = 0; i < ARRAY_SIZE(regs); i++)
		seq_printf(s, "%s 0x%08x\n", regs[i].name,
			   readl(dsim->regs + regs[i].reg));
	seq_printf(s, "Panel        %s\n", dsim->panel ? "angemeldet" : "-");
	return 0;
}

static void gs101_dsim_dump(struct gs101_dsim *dsim, const char *what)
{
	dev_err_ratelimited(dsim->dev,
		"%s: INTSRC 0x%08x FIFOCTRL 0x%08x LINK_STATUS0-3 0x%08x 0x%08x 0x%08x 0x%08x\n",
		what, readl(dsim->regs + DSIM_INTSRC),
		readl(dsim->regs + DSIM_FIFOCTRL),
		readl(dsim->regs + DSIM_LINK_STATUS0),
		readl(dsim->regs + DSIM_LINK_STATUS1),
		readl(dsim->regs + DSIM_LINK_STATUS2),
		readl(dsim->regs + DSIM_LINK_STATUS3));
}

/* Wartet, bis in FIFOCTRL alle Bits aus @mask gesetzt (@set) bzw. gelöscht sind */
static int gs101_dsim_wait_fifo(struct gs101_dsim *dsim, u32 mask, bool set)
{
	u32 v;

	return readl_poll_timeout(dsim->regs + DSIM_FIFOCTRL, v,
				  set ? (v & mask) == mask : !(v & mask),
				  10, GS101_DSIM_FIFO_TIMEOUT_US);
}

/* Ein Paket über die SFR-FIFOs senden und warten, bis es den Link verlassen hat */
static int gs101_dsim_send(struct gs101_dsim *dsim,
			   const struct mipi_dsi_packet *pkt, bool bta)
{
	size_t off;
	int ret;

	writel(INTSRC_SFR_PH_FIFO_EMPTY | INTSRC_SFR_PL_FIFO_EMPTY,
	       dsim->regs + DSIM_INTSRC);

	for (off = 0; off < pkt->payload_length; off += 4) {
		ret = gs101_dsim_wait_fifo(dsim, FIFOCTRL_FULL_PL_SFR, false);
		if (ret)
			goto err;
		writel(gs101_dsi_payload_word(pkt->payload, pkt->payload_length, off),
		       dsim->regs + DSIM_PAYLOAD);
	}

	ret = gs101_dsim_wait_fifo(dsim, FIFOCTRL_FULL_PH_SFR, false);
	if (ret)
		goto err;
	writel(gs101_dsi_hdr_word(pkt->header, bta), dsim->regs + DSIM_PKTHDR);

	ret = gs101_dsim_wait_fifo(dsim, FIFOCTRL_EMPTY_PH_SFR |
				   FIFOCTRL_EMPTY_PL_SFR, true);
	if (ret)
		goto err;
	return 0;

err:
	gs101_dsim_dump(dsim, "DSI-Senden hängt");
	return ret;
}

static ssize_t gs101_dsim_read(struct gs101_dsim *dsim,
			       const struct mipi_dsi_msg *msg,
			       const struct mipi_dsi_packet *pkt)
{
	u8 max_size[2] = { msg->rx_len & 0xff, msg->rx_len >> 8 };
	struct mipi_dsi_msg max_msg = {
		.channel = msg->channel,
		.type = MIPI_DSI_SET_MAXIMUM_RETURN_PACKET_SIZE,
		.tx_len = sizeof(max_size),
		.tx_buf = max_size,
	};
	struct mipi_dsi_packet max_pkt;
	size_t long_len, got = 0;
	u8 *buf = msg->rx_buf;
	unsigned int i;
	int ret;
	u32 v;

	ret = mipi_dsi_create_packet(&max_pkt, &max_msg);
	if (ret)
		return ret;

	writel(INTSRC_RX_DATA_DONE, dsim->regs + DSIM_INTSRC);
	ret = gs101_dsim_send(dsim, &max_pkt, false);
	if (ret)
		return ret;
	ret = gs101_dsim_send(dsim, pkt, true);
	if (ret)
		return ret;

	ret = readl_poll_timeout(dsim->regs + DSIM_INTSRC, v,
				 v & INTSRC_RX_DATA_DONE, 50,
				 GS101_DSIM_RX_TIMEOUT_US);
	if (ret) {
		gs101_dsim_dump(dsim, "keine DSI-Antwort");
		return ret;
	}

	ret = gs101_dsi_rx_header(readl(dsim->regs + DSIM_RXFIFO), buf,
				  msg->rx_len, &long_len);
	if (ret > 0)
		got = ret;
	while (ret >= 0 && got < long_len) {
		size_t n = min_t(size_t, 4, long_len - got);

		gs101_dsi_rx_unpack(readl(dsim->regs + DSIM_RXFIFO), buf + got, n);
		got += n;
	}

	/* Rest verwerfen (Prüfsumme, EoT, Polsterung) */
	for (i = 0; i < 64 && !(readl(dsim->regs + DSIM_FIFOCTRL) & FIFOCTRL_EMPTY_RX); i++)
		readl(dsim->regs + DSIM_RXFIFO);

	if (ret < 0) {
		dev_warn_ratelimited(dsim->dev, "DSI-Lesen 0x%02x fehlgeschlagen: %d\n",
				     msg->tx_len ? ((const u8 *)msg->tx_buf)[0] : 0, ret);
		return ret;
	}
	return got;
}

static ssize_t gs101_dsim_transfer(struct mipi_dsi_host *host,
				   const struct mipi_dsi_msg *msg)
{
	struct gs101_dsim *dsim = host_to_dsim(host);
	bool lp = lp_cmds || (msg->flags & MIPI_DSI_MSG_USE_LPM);
	struct mipi_dsi_packet pkt;
	ssize_t ret;

	ret = mipi_dsi_create_packet(&pkt, msg);
	if (ret)
		return ret;

	mutex_lock(&dsim->cmd_lock);
	if (lp)
		writel(readl(dsim->regs + DSIM_ESCMODE) | ESCMODE_CMD_LPDT,
		       dsim->regs + DSIM_ESCMODE);

	if (msg->rx_len)
		ret = gs101_dsim_read(dsim, msg, &pkt);
	else
		ret = gs101_dsim_send(dsim, &pkt, false) ?: msg->tx_len;

	if (lp)
		writel(readl(dsim->regs + DSIM_ESCMODE) & ~ESCMODE_CMD_LPDT,
		       dsim->regs + DSIM_ESCMODE);
	mutex_unlock(&dsim->cmd_lock);
	return ret;
}

static int gs101_dsim_attach(struct mipi_dsi_host *host,
			     struct mipi_dsi_device *device)
{
	struct gs101_dsim *dsim = host_to_dsim(host);
	struct drm_panel *panel;

	panel = of_drm_find_panel(device->dev.of_node);
	if (IS_ERR(panel))
		return dev_err_probe(dsim->dev, PTR_ERR(panel),
				     "Panel nicht gefunden\n");
	dsim->panel = panel;
	dev_info(dsim->dev, "Panel %s angemeldet (%u Lanes)\n",
		 dev_name(&device->dev), device->lanes);
	return 0;
}

static int gs101_dsim_detach(struct mipi_dsi_host *host,
			     struct mipi_dsi_device *device)
{
	host_to_dsim(host)->panel = NULL;
	return 0;
}

static const struct mipi_dsi_host_ops gs101_dsim_host_ops = {
	.attach = gs101_dsim_attach,
	.detach = gs101_dsim_detach,
	.transfer = gs101_dsim_transfer,
};

static int gs101_dsim_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	struct gs101_dsim *dsim;
	const char *why;
	u32 status1;
	int ret;

	dsim = devm_kzalloc(dev, sizeof(*dsim), GFP_KERNEL);
	if (!dsim)
		return -ENOMEM;
	dsim->dev = dev;
	platform_set_drvdata(pdev, dsim);
	ret = devm_mutex_init(dev, &dsim->cmd_lock);
	if (ret)
		return ret;

	dsim->regs = devm_platform_ioremap_resource_byname(pdev, "dsi");
	if (IS_ERR(dsim->regs))
		return PTR_ERR(dsim->regs);

	status1 = readl(dsim->regs + DSIM_LINK_STATUS1);
	ret = gs101_dsim_check_boot(status1, &why);
	if (ret)
		return dev_err_probe(dev, ret,
			"Bootzustand passt nicht: %s (LINK_STATUS1 0x%08x) - simpledrm bleibt\n",
			why, status1);

	dev_info(dev, "DSIM0 Version 0x%08x übernommen (Command-Mode)\n",
		 readl(dsim->regs + DSIM_VERSION));
	debugfs_create_devm_seqfile(dev, "dsim", gs101_debugfs_root,
				    gs101_dsim_show);

	/* legt das Panel (DT-Kind panel@0) als DSI-Gerät an */
	dsim->host.dev = dev;
	dsim->host.ops = &gs101_dsim_host_ops;
	ret = mipi_dsi_host_register(&dsim->host);
	if (ret)
		return dev_err_probe(dev, ret, "DSI-Host nicht angemeldet\n");
	return 0;
}

static const struct of_device_id gs101_dsim_of_match[] = {
	{ .compatible = "google,gs101-dsim" },
	{ }
};
MODULE_DEVICE_TABLE(of, gs101_dsim_of_match);

struct platform_driver gs101_dsim_driver = {
	.probe = gs101_dsim_probe,
	.driver = {
		.name = "gs101-dsim",
		.of_match_table = gs101_dsim_of_match,
		.suppress_bind_attrs = true,
	},
};
```

- [ ] **Schritt 2: Panel-Treiber**

`linux/drivers/gpu/drm/panel/panel-samsung-s6e3fc3.c`:
```c
// SPDX-License-Identifier: GPL-2.0-only
/*
 * Samsung S6E3FC3 (AMOLED, MIPI DSI Command-Mode mit DSC) im Pixel 6.
 * Befehlsfolgen nach Android kernel/google-modules/display
 * (panel/panel-samsung-s6e3fc3.c, panel/panel-samsung-drv.c), ohne
 * Prototyp-/EVT-Befehle und ohne LHBM (Spec 4.3).
 *
 * Übernahme: Der Bootloader hat das Panel eingeschaltet. Der Treiber hält
 * VCI/VDDI ab dem Probe und überspringt beim ersten Einschalten die
 * Einschaltfolge (Spec 4.4).
 *
 * Lokal für das Pixel 6, nicht für upstream.
 */
#include <linux/backlight.h>
#include <linux/debugfs.h>
#include <linux/delay.h>
#include <linux/gpio/consumer.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/regulator/consumer.h>

#include <drm/display/drm_dsc.h>
#include <drm/drm_mipi_dsi.h>
#include <drm/drm_modes.h>
#include <drm/drm_panel.h>
#include <drm/drm_probe_helper.h>
#include <video/mipi_display.h>

#define S6E3FC3_BL_MAX		2047	/* Normalbereich; HBM (bis 4095) gesperrt */
#define S6E3FC3_BL_MIN		4
#define S6E3FC3_BL_DEFAULT	1023

struct s6e3fc3 {
	struct drm_panel panel;
	struct mipi_dsi_device *dsi;
	struct regulator *vci;
	struct regulator *vddi;
	struct gpio_desc *reset;
	struct backlight_device *bl;
	struct dentry *debugfs;
	struct mutex lock;	/* powered, on, adopted und DSI-Folgen */
	bool powered;		/* Referenzen auf VCI/VDDI gehalten */
	bool on;		/* initialisiert: Befehle erlaubt */
	bool adopted;		/* vom Bootloader eingeschaltet übernommen */
};

static const struct drm_display_mode s6e3fc3_mode = {
	.clock = 168498,
	.hdisplay = 1080,
	.hsync_start = 1080 + 32,
	.hsync_end = 1080 + 32 + 12,
	.htotal = 1080 + 32 + 12 + 26,
	.vdisplay = 2400,
	.vsync_start = 2400 + 12,
	.vsync_end = 2400 + 12 + 4,
	.vtotal = 2400 + 12 + 4 + 26,
	.width_mm = 67,
	.height_mm = 148,
	.type = DRM_MODE_TYPE_DRIVER | DRM_MODE_TYPE_PREFERRED,
};

/*
 * PPS_SETTING aus dem Android-Treiber, unverändert (Rest 0). Muss zu den
 * DSC-Registern passen, die der Bootloader im DECON gesetzt hat (Dump:
 * DECON_SUB 0x20–0x74).
 */
static const union {
	u8 raw[128];
	struct drm_dsc_picture_parameter_set pps;
} s6e3fc3_pps = { .raw = {
	0x11, 0x00, 0x00, 0x89, 0x30, 0x80, 0x09, 0x60,
	0x04, 0x38, 0x00, 0x30, 0x02, 0x1C, 0x02, 0x1C,
	0x02, 0x00, 0x02, 0x0E, 0x00, 0x20, 0x04, 0xA6,
	0x00, 0x07, 0x00, 0x0C, 0x02, 0x0B, 0x02, 0x1F,
	0x18, 0x00, 0x10, 0xF0, 0x03, 0x0C, 0x20, 0x00,
	0x06, 0x0B, 0x0B, 0x33, 0x0E, 0x1C, 0x2A, 0x38,
	0x46, 0x54, 0x62, 0x69, 0x70, 0x77, 0x79, 0x7B,
	0x7D, 0x7E, 0x01, 0x02, 0x01, 0x00, 0x09, 0x40,
	0x09, 0xBE, 0x19, 0xFC, 0x19, 0xFA, 0x19, 0xF8,
	0x1A, 0x38, 0x1A, 0x78, 0x1A, 0xB6, 0x2A, 0xF6,
	0x2B, 0x34, 0x2B, 0x74, 0x3B, 0x74, 0x6B, 0xF4,
} };
static_assert(sizeof(struct drm_dsc_picture_parameter_set) == 128);

static inline struct s6e3fc3 *to_s6e3fc3(struct drm_panel *panel)
{
	return container_of(panel, struct s6e3fc3, panel);
}

/* gespeicherter Nutzerwert (auch wenn das Backlight gerade „aus“ ist) */
static u16 s6e3fc3_user_level(struct s6e3fc3 *ctx)
{
	return clamp(ctx->bl->props.brightness, S6E3FC3_BL_MIN, S6E3FC3_BL_MAX);
}

/* wie exynos_panel_reset(): high 5 ms, low 5 ms, high 10 ms (reset-gpios aktiv low) */
static void s6e3fc3_reset(struct s6e3fc3 *ctx)
{
	gpiod_set_value_cansleep(ctx->reset, 0);
	usleep_range(5000, 6000);
	gpiod_set_value_cansleep(ctx->reset, 1);
	usleep_range(5000, 6000);
	gpiod_set_value_cansleep(ctx->reset, 0);
	usleep_range(10000, 11000);
}

/* Panel-ID und Power-Mode ins Log (Diagnose, Spec 4.3) */
static void s6e3fc3_log_state(struct s6e3fc3 *ctx, const char *when)
{
	u8 id[3] = { };
	u8 mode = 0;
	ssize_t r1;
	int r2;

	r1 = mipi_dsi_dcs_read(ctx->dsi, MIPI_DCS_GET_DISPLAY_ID, id, sizeof(id));
	r2 = mipi_dsi_dcs_get_power_mode(ctx->dsi, &mode);
	dev_info(&ctx->dsi->dev, "%s: ID %02x %02x %02x (%zd), Power-Mode 0x%02x (%d)\n",
		 when, id[0], id[1], id[2], r1, mode, r2);
}

/* Einschaltfolge nach s6e3fc3_init_cmds + s6e3fc3_enable (Android) */
static int s6e3fc3_init(struct s6e3fc3 *ctx)
{
	struct mipi_dsi_multi_context dsi = { .dsi = ctx->dsi };
	u16 level = s6e3fc3_user_level(ctx);

	mipi_dsi_dcs_exit_sleep_mode_multi(&dsi);
	mipi_dsi_msleep(&dsi, 120);
	mipi_dsi_dcs_set_tear_on_multi(&dsi, MIPI_DSI_DCS_TEAR_MODE_VBLANK);
	mipi_dsi_dcs_write_seq_multi(&dsi, MIPI_DCS_SET_COLUMN_ADDRESS,
				     0x00, 0x00, 0x04, 0x37);
	mipi_dsi_dcs_write_seq_multi(&dsi, MIPI_DCS_SET_PAGE_ADDRESS,
				     0x00, 0x00, 0x09, 0x5f);
	/* FQ CON (Testschlüssel F0) */
	mipi_dsi_dcs_write_seq_multi(&dsi, 0xf0, 0x5a, 0x5a);
	mipi_dsi_dcs_write_seq_multi(&dsi, 0xb0, 0x27, 0xf2);
	mipi_dsi_dcs_write_seq_multi(&dsi, 0xf2, 0x00);
	mipi_dsi_dcs_write_seq_multi(&dsi, 0xf7, 0x0f);
	mipi_dsi_dcs_write_seq_multi(&dsi, 0xf0, 0xa5, 0xa5);
	/* 60 Hz (s6e3fc3_change_frequency) */
	mipi_dsi_dcs_write_seq_multi(&dsi, 0xf0, 0x5a, 0x5a);
	mipi_dsi_dcs_write_seq_multi(&dsi, 0x60, 0x00);
	mipi_dsi_dcs_write_seq_multi(&dsi, 0xf7, 0x0f);
	mipi_dsi_dcs_write_seq_multi(&dsi, 0xf0, 0xa5, 0xa5);
	/* DSC */
	mipi_dsi_compression_mode_multi(&dsi, true);
	mipi_dsi_picture_parameter_set_multi(&dsi, &s6e3fc3_pps.pps);
	mipi_dsi_dcs_write_seq_multi(&dsi, 0xc2, 0x14);	/* PPS_MIC_OFF */
	mipi_dsi_dcs_write_seq_multi(&dsi, 0x9d, 0x01);	/* PPS_DSC_EN */
	/* Helligkeit (BCTRL), dann Bild an */
	mipi_dsi_dcs_write_seq_multi(&dsi, MIPI_DCS_WRITE_CONTROL_DISPLAY, 0x20);
	mipi_dsi_dcs_write_var_seq_multi(&dsi, MIPI_DCS_SET_DISPLAY_BRIGHTNESS,
					 level >> 8, level & 0xff);
	mipi_dsi_dcs_set_display_on_multi(&dsi);
	return dsi.accum_err;
}

static int s6e3fc3_prepare(struct drm_panel *panel)
{
	struct s6e3fc3 *ctx = to_s6e3fc3(panel);
	int ret;

	guard(mutex)(&ctx->lock);
	if (ctx->powered)
		return 0;
	ret = regulator_enable(ctx->vddi);
	if (ret)
		return ret;
	ret = regulator_enable(ctx->vci);
	if (ret) {
		regulator_disable(ctx->vddi);
		return ret;
	}
	ctx->powered = true;
	usleep_range(10000, 11000);
	s6e3fc3_reset(ctx);
	return 0;
}

static int s6e3fc3_enable(struct drm_panel *panel)
{
	struct s6e3fc3 *ctx = to_s6e3fc3(panel);
	int ret;

	mutex_lock(&ctx->lock);
	if (ctx->adopted) {
		struct mipi_dsi_multi_context dsi = { .dsi = ctx->dsi };
		u16 level = s6e3fc3_user_level(ctx);

		/* Panel läuft schon (Bootloader): nur die Helligkeitssteuerung übernehmen */
		mipi_dsi_dcs_write_seq_multi(&dsi, MIPI_DCS_WRITE_CONTROL_DISPLAY, 0x20);
		mipi_dsi_dcs_write_var_seq_multi(&dsi, MIPI_DCS_SET_DISPLAY_BRIGHTNESS,
						 level >> 8, level & 0xff);
		ret = dsi.accum_err;
		ctx->adopted = false;
	} else {
		ret = s6e3fc3_init(ctx);
	}
	ctx->on = !ret;
	mutex_unlock(&ctx->lock);

	if (ret)
		dev_err(&ctx->dsi->dev, "Einschalten fehlgeschlagen: %d\n", ret);
	s6e3fc3_log_state(ctx, "an");
	return ret;
}

static int s6e3fc3_disable(struct drm_panel *panel)
{
	struct s6e3fc3 *ctx = to_s6e3fc3(panel);
	struct mipi_dsi_multi_context dsi = { .dsi = ctx->dsi };

	mutex_lock(&ctx->lock);
	if (!ctx->on) {
		mutex_unlock(&ctx->lock);
		return 0;
	}
	ctx->on = false;
	mipi_dsi_dcs_set_display_off_multi(&dsi);
	mipi_dsi_dcs_enter_sleep_mode_multi(&dsi);
	mutex_unlock(&ctx->lock);

	/* Sleep-In braucht 120 ms, bevor die Versorgung fallen darf – auch nach Fehlern */
	msleep(120);
	if (dsi.accum_err)
		dev_err(&ctx->dsi->dev,
			"Ausschalten per DSI fehlgeschlagen: %d (Versorgung wird trotzdem abgeschaltet)\n",
			dsi.accum_err);
	s6e3fc3_log_state(ctx, "aus");
	return 0;
}

static int s6e3fc3_unprepare(struct drm_panel *panel)
{
	struct s6e3fc3 *ctx = to_s6e3fc3(panel);

	guard(mutex)(&ctx->lock);
	if (!ctx->powered)
		return 0;
	gpiod_set_value_cansleep(ctx->reset, 1);
	regulator_disable(ctx->vci);
	regulator_disable(ctx->vddi);
	ctx->powered = false;
	ctx->adopted = false;
	return 0;
}

static int s6e3fc3_get_modes(struct drm_panel *panel,
			     struct drm_connector *connector)
{
	return drm_connector_helper_get_modes_fixed(connector, &s6e3fc3_mode);
}

static const struct drm_panel_funcs s6e3fc3_panel_funcs = {
	.prepare = s6e3fc3_prepare,
	.enable = s6e3fc3_enable,
	.disable = s6e3fc3_disable,
	.unprepare = s6e3fc3_unprepare,
	.get_modes = s6e3fc3_get_modes,
};

static int s6e3fc3_bl_update_status(struct backlight_device *bl)
{
	struct s6e3fc3 *ctx = bl_get_data(bl);
	int level = backlight_get_brightness(bl);

	if (level > 0 && level < S6E3FC3_BL_MIN)
		level = S6E3FC3_BL_MIN;
	guard(mutex)(&ctx->lock);
	if (!ctx->on)
		return 0;	/* gemerkt, wird beim Einschalten gesetzt */
	return mipi_dsi_dcs_set_display_brightness_large(ctx->dsi, level);
}

static const struct backlight_ops s6e3fc3_bl_ops = {
	.update_status = s6e3fc3_bl_update_status,
};

/* Testschalter für Aufgabe 4 (ohne DRM-Gerät): 0 = aus, 1 = an */
static int s6e3fc3_debug_power_set(void *data, u64 val)
{
	struct s6e3fc3 *ctx = data;
	int ret;

	if (!val) {
		s6e3fc3_disable(&ctx->panel);
		return s6e3fc3_unprepare(&ctx->panel);
	}
	ret = s6e3fc3_prepare(&ctx->panel);
	return ret ?: s6e3fc3_enable(&ctx->panel);
}
DEFINE_DEBUGFS_ATTRIBUTE(s6e3fc3_debug_power_fops, NULL,
			 s6e3fc3_debug_power_set, "%llu\n");

static int s6e3fc3_probe(struct mipi_dsi_device *dsi)
{
	const struct backlight_properties props = {
		.type = BACKLIGHT_RAW,
		.max_brightness = S6E3FC3_BL_MAX,
		.brightness = S6E3FC3_BL_DEFAULT,
	};
	struct device *dev = &dsi->dev;
	struct s6e3fc3 *ctx;
	int ret;

	ctx = devm_drm_panel_alloc(dev, struct s6e3fc3, panel,
				   &s6e3fc3_panel_funcs, DRM_MODE_CONNECTOR_DSI);
	if (IS_ERR(ctx))
		return PTR_ERR(ctx);
	ctx->dsi = dsi;
	mipi_dsi_set_drvdata(dsi, ctx);
	ret = devm_mutex_init(dev, &ctx->lock);
	if (ret)
		return ret;

	ctx->vci = devm_regulator_get(dev, "vci");
	if (IS_ERR(ctx->vci))
		return dev_err_probe(dev, PTR_ERR(ctx->vci), "vci fehlt\n");
	ctx->vddi = devm_regulator_get(dev, "vddi");
	if (IS_ERR(ctx->vddi))
		return dev_err_probe(dev, PTR_ERR(ctx->vddi), "vddi fehlt\n");

	/*
	 * Übernahme: Referenzen jetzt nehmen – bevor gs101-drm simpledrm
	 * verdrängt, das als letzter Nutzer sonst VCI abschalten würde.
	 */
	ret = regulator_enable(ctx->vddi);
	if (ret)
		return ret;
	ret = regulator_enable(ctx->vci);
	if (ret)
		goto err_vddi;
	/* logisch 0 = nicht im Reset = Pin high, wie vom Bootloader gesetzt */
	ctx->reset = devm_gpiod_get(dev, "reset", GPIOD_OUT_LOW);
	if (IS_ERR(ctx->reset)) {
		ret = dev_err_probe(dev, PTR_ERR(ctx->reset), "reset-gpios fehlt\n");
		goto err_vci;
	}
	ctx->powered = true;
	ctx->on = true;
	ctx->adopted = true;

	ctx->bl = devm_backlight_device_register(dev, "s6e3fc3", dev, ctx,
						 &s6e3fc3_bl_ops, &props);
	if (IS_ERR(ctx->bl)) {
		ret = dev_err_probe(dev, PTR_ERR(ctx->bl), "Backlight\n");
		goto err_vci;
	}
	ctx->panel.backlight = ctx->bl;
	ctx->panel.prepare_prev_first = true;

	dsi->lanes = 4;
	dsi->format = MIPI_DSI_FMT_RGB888;
	dsi->mode_flags = MIPI_DSI_CLOCK_NON_CONTINUOUS;

	drm_panel_add(&ctx->panel);
	ret = mipi_dsi_attach(dsi);
	if (ret) {
		drm_panel_remove(&ctx->panel);
		dev_err_probe(dev, ret, "Anmelden am DSI-Host fehlgeschlagen\n");
		goto err_vci;
	}

	ctx->debugfs = debugfs_create_dir("panel-s6e3fc3", NULL);
	debugfs_create_file_unsafe("power", 0200, ctx->debugfs, ctx,
				   &s6e3fc3_debug_power_fops);
	s6e3fc3_log_state(ctx, "Übernahme");
	return 0;

err_vci:
	regulator_disable(ctx->vci);
err_vddi:
	regulator_disable(ctx->vddi);
	return ret;
}

static const struct of_device_id s6e3fc3_of_match[] = {
	{ .compatible = "samsung,s6e3fc3" },
	{ }
};
MODULE_DEVICE_TABLE(of, s6e3fc3_of_match);

static struct mipi_dsi_driver s6e3fc3_driver = {
	.probe = s6e3fc3_probe,
	.driver = {
		.name = "panel-samsung-s6e3fc3",
		.of_match_table = s6e3fc3_of_match,
		.suppress_bind_attrs = true,
	},
};

static int __init s6e3fc3_driver_init(void)
{
	return mipi_dsi_driver_register(&s6e3fc3_driver);
}
/* Kein module_exit: Entladen ließe das Panel ohne Treiber zurück (Spec 4.5). */
module_init(s6e3fc3_driver_init);

MODULE_DESCRIPTION("Samsung S6E3FC3 (Pixel 6)");
MODULE_LICENSE("GPL");
```

- [ ] **Schritt 3: Panel in Kconfig, Makefile und Gerätebaum**

In `linux/drivers/gpu/drm/panel/Kconfig` vor `config DRM_PANEL_SAMSUNG_S6E3HA2` einfügen:
```kconfig
config DRM_PANEL_SAMSUNG_S6E3FC3
	tristate "Samsung S6E3FC3 DSI command-mode panel (Pixel 6)"
	depends on GPIOLIB
	depends on OF
	depends on DRM_MIPI_DSI
	depends on BACKLIGHT_CLASS_DEVICE
	help
	  AMOLED-Panel des Google Pixel 6 (oriole), DSI Command-Mode mit DSC.
	  Lokal für das Pixel 6, nicht für upstream.

```
In `linux/drivers/gpu/drm/panel/Makefile` nach `obj-$(CONFIG_DRM_PANEL_SAMSUNG_S6E3FC2X01) += panel-samsung-s6e3fc2x01.o`:
```make
obj-$(CONFIG_DRM_PANEL_SAMSUNG_S6E3FC3) += panel-samsung-s6e3fc3.o
```
In `linux/arch/arm64/boot/dts/exynos/google/gs101-oriole.dts` den Block
```dts
&dsim0 {
	status = "okay";
};
```
ersetzen durch:
```dts
&dsim0 {
	status = "okay";

	panel@0 {
		compatible = "samsung,s6e3fc3";
		reg = <0>;
		reset-gpios = <&gpp24 1 GPIO_ACTIVE_LOW>;
		vci-supply = <&s2mpg10_ldo22m>;
		vddi-supply = <&s2mpg11_bucka>;
	};
};
```

- [ ] **Schritt 4: Config, Übersetzungsprüfung, KUnit, Commit, Export**

```bash
cd ~/Projekte/Pixel6/linux
P=~/Projekte/Pixel6/pmaports/device/testing/linux-postmarketos-gs101
scripts/config --file $P/config-postmarketos-gs101.aarch64 --module DRM_PANEL_SAMSUNG_S6E3FC3
cp $P/config-postmarketos-gs101.aarch64 ../linux-out/.config && make ARCH=arm64 LLVM=1 O=../linux-out olddefconfig
grep -E "^CONFIG_DRM_PANEL_SAMSUNG_S6E3FC3=" ../linux-out/.config
make ARCH=arm64 LLVM=1 O=../linux-out -j24 W=1 drivers/gpu/drm/gs101/ drivers/gpu/drm/panel/panel-samsung-s6e3fc3.o 2>&1 | grep -E "warning|error"; echo "exit=${PIPESTATUS[0]}"
make ARCH=arm64 LLVM=1 O=../linux-out exynos/google/gs101-oriole.dtb 2>&1 | tail -3
./tools/testing/kunit/kunit.py run --arch=arm64 --make_options LLVM=1 --build_dir=../linux-kunit --kunitconfig=drivers/gpu/drm/gs101 --jobs=24 | tail -3
git add -A && git commit -q -m "drm/gs101: DSI-Host; drm/panel: S6E3FC3 (Helligkeit, Aus/An)"
~/Projekte/Pixel6/scripts/export-gs101-display.sh
```
Erwartet:
- `CONFIG_DRM_PANEL_SAMSUNG_S6E3FC3=m`
- keine Warnungen, `exit=0`
- dtb ohne Fehler
- KUnit: 11/11 bestanden
- Export schreibt 0006, 0007 und 0008

In `APKBUILD`: `pkgrel=13` → `pkgrel=14` und in `source=` zwischen `0006-…` und `0008-…` die Zeile `	0007-drm-panel-samsung-s6e3fc3.patch` ergänzen.

- [ ] **Schritt 5: Bauen und RAM-Boot r14**

Gerätetest-Ablauf G2–G8 mit r14. Danach:
```bash
ssh user@172.16.42.1 'journalctl -k -b --no-pager | grep -E "gs101-dsim|s6e3fc3|DSI"; ls /sys/class/backlight/; cat /sys/class/backlight/s6e3fc3/max_brightness'
```
Erwartet:
- `Panel 1c2c0000.dsi.0 angemeldet (4 Lanes)`
- `Übernahme: ID xx xx xx (3), Power-Mode 0x9c (0)`. Power-Mode 0x9C steht für Booster an, Sleep-Out, Normal, Display an. Es dürfen andere Werte erscheinen, solange `(0)` und `(3)` zeigen, dass das Lesen funktioniert.
- `s6e3fc3` und `2047`

Schlägt das DCS-Lesen fehl, Rückgabe negativ: Das ist nur Diagnose. Weiter mit Schritt 6 und im Logbuch vermerken.

- [ ] **Schritt 6: Helligkeit testen** (Nutzer)

```
! ssh -t user@172.16.42.1 'for v in 100 2047 1023; do echo $v | sudo tee /sys/class/backlight/s6e3fc3/brightness; sleep 3; done'
```
Erwartet: Der Bildschirm wird erst deutlich dunkler, dann sehr hell, dann normal. Das Bild läuft weiter (simpledrm), im Journal stehen keine „DSI-Senden hängt“-Meldungen.
Bleibt die Helligkeit unverändert und es gibt keinen Fehler: einmal mit `lp_cmds` testen:
- Nutzer: `echo 1 | sudo tee /sys/module/gs101_drm/parameters/lp_cmds`, dann die Schleife wiederholen
- Befund ins Logbuch

- [ ] **Schritt 7: Panel aus/an mit Strommessung**

Messskript auf dem Handy anlegen:
```bash
ssh user@172.16.42.1 'cat > ~/panelaus.sh' <<'EOF'
#!/bin/sh
# Panel-Aus-Versuch (als root, Phase 5a Aufgabe 4): 30 s zum Abziehen,
# 60 s Grundlast (Display schwarz, Panel an), Panel per Testschalter aus,
# 60 s messen, Panel wieder an.
B=/sys/class/power_supply/max170xx_battery
L=/tmp/panelaus.log
m() { for i in $(seq 1 12); do echo "$1 $(date +%T) $(cat $B/current_now) $(cat $B/voltage_now) $(cat /sys/class/power_supply/tcpm-source-psy-1-0025/online)" >> $L; sleep 5; done; }
echo "Start $(date +%T)" > $L
sleep 30
m A_panel_an
echo 0 > /sys/kernel/debug/panel-s6e3fc3/power
m B_panel_aus
echo 1 > /sys/kernel/debug/panel-s6e3fc3/power
echo "Ende $(date +%T)" >> $L
EOF
```
Nutzer: Power-Taste drücken (Phosh-Blank), dann `! ssh -t user@172.16.42.1 'sudo systemd-run --unit=panelaus sh /home/user/panelaus.sh'`. Innerhalb von 30 s das Kabel ziehen, etwa 3 Minuten warten, einstecken, mit der Power-Taste aufwecken, entsperren, „Developer“ wählen.
Auswerten:
```bash
scp user@172.16.42.1:/tmp/panelaus.log $S/panelaus-r14.log
for z in A_panel_an B_panel_aus; do awk -v z=$z '$1 == z && $5 == 0 { s += ($3 < 0 ? -$3 : $3); n++ } END { printf "%s: %d Werte, Mittel %.0f mA\n", z, n, s / n / 1000 }' $S/panelaus-r14.log; done
ssh user@172.16.42.1 'journalctl -k -b --no-pager | grep -E "s6e3fc3.*(aus|an):|DSI|Einschalten"'
```
Erwartet:
- A ≈ 313 mA, **B ≤ 245 mA**
- Journal: `aus: … Power-Mode 0x08 (0)` bzw. `0x00`, also Sleep; dann `an: … Power-Mode 0x9c (0)`
- **Nutzer bestätigt: Nach dem Aufwecken ist das Bild wieder da und fehlerfrei**, ohne Streifen oder Farbrauschen. Damit sind Init-Folge, DSC und PPS belegt.

Bleibt das Bild nach dem Wiedereinschalten schwarz oder gestört:
- Nicht weiter probieren. Journal sichern, Neustart (Hard-Reset falls nötig) und Logbuch-Eintrag.
- Ursache mit superpowers:systematic-debugging eingrenzen: LP-Schalter, Reihenfolge der Init-Folge, PPS.

- [ ] **Schritt 8: Commits und Doku**

```bash
cd ~/Projekte/Pixel6/pmaports && git add -A device/testing/linux-postmarketos-gs101 && git commit -m "local: linux-postmarketos-gs101: DSI-Host + Panel S6E3FC3 (Helligkeit, Aus/An), pkgrel 14"
cd ~/Projekte/Pixel6 && find patches/pmaports -name "*.patch" -delete && git -C pmaports format-patch -q origin/main..HEAD -o "$PWD/patches/pmaports/"
```
Logbuch-Eintrag mit den Helligkeits- und Strommessungen und dem Panel-Power-Mode. In `CLAUDE.md` den Status „5a Aufgabe 4 ✅ (r14: Helligkeit, Panel aus = <B> mA)“ eintragen.
```bash
git add logbuch.md CLAUDE.md patches/pmaports && git commit -m "Phase 5a: r14 – Panel-Treiber, Helligkeit und echtes Panel-Aus gemessen" && git push
```

---

### Aufgabe 5: DRM-Gerät – Bild ohne Kopie, Übertragung nur bei Änderung

**Dateien:**
- Ersetzen: `linux/drivers/gpu/drm/gs101/{gs101_drm_drv.c,gs101_decon.c,gs101_dpp.c,gs101_dsim.c}`
- Ändern: `linux/drivers/gpu/drm/panel/panel-samsung-s6e3fc3.c` (Testschalter entfernen)
- Neu: `scripts/testbild-fb.py`
- Ändern: `pmaports/…/linux-postmarketos-gs101/APKBUILD`

**Schnittstellen:**
- Verbraucht: alles aus Aufgabe 2–4. Bind-Reihenfolge: DPP, dann DECON, dann DSIM. DECON sucht die Primärebene über `drm_for_each_plane`; DSIM nimmt CRTC 0 per `drm_crtc_from_index(drm, 0)`.
- Liefert:
  - DRM-Gerät `gs101-drm` mit Connector `DSI-1`
  - debugfs `/sys/kernel/debug/gs101-drm/dpp_format_override`; Wert > 0x3f = aus
  - debugfs `decon` mit den Zählern `frame_starts`, `frame_dones` und `timeouts`

- [ ] **Schritt 1: Master und DRM-Gerät**

`linux/drivers/gpu/drm/gs101/gs101_drm_drv.c` vollständig ersetzen durch:
```c
// SPDX-License-Identifier: GPL-2.0-only
/*
 * DRM-Treiber für die Anzeige des Google gs101 (Pixel 6), Phase 5a:
 * übernimmt die vom Bootloader eingerichtete Kette DECON0 → DSC → DSIM0
 * → Panel. Spec: Pixel6-Repo, docs/superpowers/specs/
 * 2026-10-13-pixel6-phase5a-display-treiber-design.md
 *
 * Lokal für das Pixel 6, nicht für upstream.
 */
#include <linux/aperture.h>
#include <linux/component.h>
#include <linux/debugfs.h>
#include <linux/module.h>
#include <linux/platform_device.h>

#include <drm/clients/drm_client_setup.h>
#include <drm/drm_atomic.h>
#include <drm/drm_atomic_helper.h>
#include <drm/drm_drv.h>
#include <drm/drm_fbdev_dma.h>
#include <drm/drm_gem_dma_helper.h>
#include <drm/drm_gem_framebuffer_helper.h>
#include <drm/drm_mode_config.h>
#include <drm/drm_print.h>

#include "gs101_drm.h"

struct dentry *gs101_debugfs_root;

/* Reihenfolge = Bind-Reihenfolge: DPP (Ebene) vor DECON (CRTC) vor DSIM */
static struct platform_driver * const gs101_drivers[] = {
	&gs101_dpp_driver,
	&gs101_decon_driver,
	&gs101_dsim_driver,
};

DEFINE_DRM_GEM_DMA_FOPS(gs101_drm_fops);

static const struct drm_driver gs101_drm_driver = {
	.driver_features = DRIVER_MODESET | DRIVER_GEM | DRIVER_ATOMIC,
	.fops = &gs101_drm_fops,
	.name = "gs101-drm",
	.desc = "Google gs101 (Pixel 6) Anzeige",
	.major = 1,
	.minor = 0,
	DRM_GEM_DMA_DRIVER_OPS,
	DRM_FBDEV_DMA_DRIVER_OPS,
};

/*
 * Ohne Vblank-Unterstützung: Das Flip-Ereignis schickt der DECON bei
 * „Bildende“ (oder der Wächter). Darum hier auf flip_done warten statt
 * auf Vblanks; erst danach dürfen alte Puffer freigegeben werden.
 */
static void gs101_drm_commit_tail(struct drm_atomic_commit *state)
{
	struct drm_device *drm = state->dev;

	drm_atomic_helper_commit_modeset_disables(drm, state);
	drm_atomic_helper_commit_modeset_enables(drm, state);
	drm_atomic_helper_commit_planes(drm, state, DRM_PLANE_COMMIT_ACTIVE_ONLY);
	drm_atomic_helper_fake_vblank(state);
	drm_atomic_helper_commit_hw_done(state);
	drm_atomic_helper_wait_for_flip_done(drm, state);
	drm_atomic_helper_cleanup_planes(drm, state);
}

static const struct drm_mode_config_funcs gs101_mode_config_funcs = {
	/* „dirty“: CPU-Zeichner (fbdev-Konsole) lösen so einen Commit aus */
	.fb_create = drm_gem_fb_create_with_dirty,
	.atomic_check = drm_atomic_helper_check,
	.atomic_commit = drm_atomic_helper_commit,
};

static const struct drm_mode_config_helper_funcs gs101_mode_config_helpers = {
	.atomic_commit_tail = gs101_drm_commit_tail,
};

static int gs101_drm_bind(struct device *dev)
{
	struct drm_device *drm;
	int ret;

	drm = __devm_drm_dev_alloc(dev, &gs101_drm_driver, sizeof(*drm), 0);
	if (IS_ERR(drm))
		return PTR_ERR(drm);
	dev_set_drvdata(dev, drm);

	ret = drmm_mode_config_init(drm);
	if (ret)
		return ret;
	drm->mode_config.min_width = 1;
	drm->mode_config.min_height = 1;
	drm->mode_config.max_width = 4096;
	drm->mode_config.max_height = 4096;
	drm->mode_config.funcs = &gs101_mode_config_funcs;
	drm->mode_config.helper_private = &gs101_mode_config_helpers;

	ret = component_bind_all(dev, drm);
	if (ret)
		return ret;

	drm_mode_config_reset(drm);

	/* erst jetzt: Das Panel hält VCI bereits (Spec 4.4) */
	ret = aperture_remove_all_conflicting_devices(gs101_drm_driver.name);
	if (ret)
		goto err_unbind;

	ret = drm_dev_register(drm, 0);
	if (ret)
		goto err_unbind;

	drm_client_setup(drm, NULL);
	drm_info(drm, "gs101-drm angemeldet, simpledrm verdrängt\n");
	return 0;

err_unbind:
	component_unbind_all(dev, drm);
	return ret;
}

static void gs101_drm_unbind(struct device *dev)
{
	struct drm_device *drm = dev_get_drvdata(dev);

	drm_dev_unregister(drm);
	drm_atomic_helper_shutdown(drm);
	component_unbind_all(dev, drm);
	dev_set_drvdata(dev, NULL);
}

static const struct component_master_ops gs101_drm_master_ops = {
	.bind = gs101_drm_bind,
	.unbind = gs101_drm_unbind,
};

static int gs101_drm_probe(struct platform_device *pdev)
{
	struct component_match *match = NULL;
	unsigned int i;

	for (i = 0; i < ARRAY_SIZE(gs101_drivers); i++) {
		struct device_driver *drv = &gs101_drivers[i]->driver;
		struct device *p = NULL, *d;

		while ((d = platform_find_device_by_driver(p, drv))) {
			put_device(p);
			component_match_add(&pdev->dev, &match,
					    component_compare_dev, d);
			p = d;
		}
		put_device(p);
	}
	if (IS_ERR_OR_NULL(match))
		return match ? PTR_ERR(match) : -ENODEV;

	return component_master_add_with_match(&pdev->dev,
					       &gs101_drm_master_ops, match);
}

static void gs101_drm_remove(struct platform_device *pdev)
{
	component_master_del(&pdev->dev, &gs101_drm_master_ops);
}

/* Beim Ausschalten/Neustart das Panel sauber schlafen legen */
static void gs101_drm_shutdown(struct platform_device *pdev)
{
	struct drm_device *drm = platform_get_drvdata(pdev);

	if (drm)
		drm_atomic_helper_shutdown(drm);
}

static struct platform_driver gs101_drm_platform_driver = {
	.probe = gs101_drm_probe,
	.remove = gs101_drm_remove,
	.shutdown = gs101_drm_shutdown,
	.driver = {
		.name = "gs101-drm",
		.suppress_bind_attrs = true,
	},
};

static int __init gs101_drm_init(void)
{
	struct platform_device *pdev;
	int ret;

	gs101_debugfs_root = debugfs_create_dir("gs101-drm", NULL);
	ret = platform_register_drivers(gs101_drivers, ARRAY_SIZE(gs101_drivers));
	if (ret)
		return ret;
	ret = platform_driver_register(&gs101_drm_platform_driver);
	if (ret)
		goto err_drivers;

	/* Master ohne DT-Knoten (wie exynos_drm); sammelt DPP, DECON, DSIM */
	pdev = platform_device_register_simple("gs101-drm", -1, NULL, 0);
	if (IS_ERR(pdev)) {
		ret = PTR_ERR(pdev);
		goto err_master;
	}
	return 0;

err_master:
	platform_driver_unregister(&gs101_drm_platform_driver);
err_drivers:
	platform_unregister_drivers(gs101_drivers, ARRAY_SIZE(gs101_drivers));
	return ret;
}
/* Kein module_exit: Entladen würde die Takte der laufenden Anzeige abgeben (Spec 4.5). */
module_init(gs101_drm_init);

MODULE_DESCRIPTION("Google gs101: Anzeige (DECON/DPP/DSIM)");
MODULE_LICENSE("GPL");
```

- [ ] **Schritt 2: DECON als CRTC mit Einzelbild-Trigger**

`linux/drivers/gpu/drm/gs101/gs101_decon.c` vollständig ersetzen durch:
```c
// SPDX-License-Identifier: GPL-2.0-only
/*
 * DECON0 – Display-Controller des gs101, in DRM die CRTC.
 *
 * Übernimmt den Bootloader-Zustand (Command-Mode, Hardware-Trigger per TE
 * des Panels, Fenster 5 → DPP L0, DSC0+DSC1 → DSIM0) und überträgt nur bei
 * Änderung (Spec 4.2): Commit → Shadow-Update + Trigger entmaskieren,
 * IRQ Bildstart → Trigger maskieren, IRQ Bildende → Flip-Ereignis.
 *
 * Lokal für das Pixel 6, nicht für upstream.
 */
#include <linux/clk.h>
#include <linux/component.h>
#include <linux/debugfs.h>
#include <linux/interrupt.h>
#include <linux/io.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/seq_file.h>
#include <linux/spinlock.h>
#include <linux/sysfs.h>
#include <linux/workqueue.h>

#include <drm/drm_atomic.h>
#include <drm/drm_atomic_helper.h>
#include <drm/drm_crtc.h>
#include <drm/drm_device.h>
#include <drm/drm_modeset_helper_vtables.h>
#include <drm/drm_plane.h>
#include <drm/drm_vblank.h>

#include "gs101_drm.h"
#include "gs101_hw.h"
#include "gs101_regs.h"

#define GS101_FRAME_TIMEOUT_MS	100

struct gs101_decon {
	struct device *dev;
	void __iomem *main;
	void __iomem *win;
	void __iomem *wincon;
	struct clk_bulk_data *clks;
	spinlock_t reg_lock;		/* TRIG_CON: Commit und IRQ */
	struct drm_crtc crtc;
	struct drm_pending_vblank_event *event;	/* unter drm->event_lock */
	struct delayed_work watchdog;
	unsigned int frame_starts;
	unsigned int frame_dones;
	unsigned int timeouts;
};

static inline struct gs101_decon *to_decon(struct drm_crtc *crtc)
{
	return container_of(crtc, struct gs101_decon, crtc);
}

/* Bildzähler ohne root lesbar: steht er still, wird nichts übertragen */
static ssize_t frame_count_show(struct device *dev,
				struct device_attribute *attr, char *buf)
{
	struct gs101_decon *decon = dev_get_drvdata(dev);

	return sysfs_emit(buf, "%u\n", readl(decon->main + DECON_FRAME_COUNT));
}
static DEVICE_ATTR_RO(frame_count);

static struct attribute *gs101_decon_attrs[] = {
	&dev_attr_frame_count.attr,
	NULL
};
ATTRIBUTE_GROUPS(gs101_decon);

static int gs101_decon_show(struct seq_file *s, void *data)
{
	struct gs101_decon *decon = dev_get_drvdata(s->private);

	seq_printf(s, "FRAME_COUNT    %u\n", readl(decon->main + DECON_FRAME_COUNT));
	seq_printf(s, "GLOBAL_CON     0x%08x\n", readl(decon->main + DECON_GLOBAL_CON));
	seq_printf(s, "TRIG_CON       0x%08x\n", readl(decon->main + DECON_TRIG_CON));
	seq_printf(s, "SHD_REG_UP_REQ 0x%08x\n", readl(decon->main + DECON_SHD_REG_UP_REQ));
	seq_printf(s, "INT_EN         0x%08x\n", readl(decon->main + DECON_INT_EN));
	seq_printf(s, "INT_PEND       0x%08x\n", readl(decon->main + DECON_INT_PEND));
	seq_printf(s, "INT_PEND_EXTRA 0x%08x\n", readl(decon->main + DECON_INT_PEND_EXTRA));
	seq_printf(s, "frame_starts   %u\n", decon->frame_starts);
	seq_printf(s, "frame_dones    %u\n", decon->frame_dones);
	seq_printf(s, "timeouts       %u\n", decon->timeouts);
	return 0;
}

static void gs101_decon_set_trigger(struct gs101_decon *decon, bool unmask)
{
	unsigned long flags;
	u32 v;

	spin_lock_irqsave(&decon->reg_lock, flags);
	v = readl(decon->main + DECON_TRIG_CON);
	writel(gs101_trig_con(v, unmask), decon->main + DECON_TRIG_CON);
	spin_unlock_irqrestore(&decon->reg_lock, flags);
}

/* Vorgemerktes Flip-Ereignis abschicken (IRQ Bildende, Wächter, Abschalten) */
static bool gs101_decon_finish(struct gs101_decon *decon)
{
	struct drm_device *drm = decon->crtc.dev;
	unsigned long flags;
	bool sent = false;

	if (!drm)
		return false;
	spin_lock_irqsave(&drm->event_lock, flags);
	if (decon->event) {
		drm_crtc_send_vblank_event(&decon->crtc, decon->event);
		decon->event = NULL;
		sent = true;
	}
	spin_unlock_irqrestore(&drm->event_lock, flags);
	return sent;
}

static void gs101_decon_watchdog(struct work_struct *work)
{
	struct gs101_decon *decon = container_of(to_delayed_work(work),
						 struct gs101_decon, watchdog);

	gs101_decon_set_trigger(decon, false);
	if (gs101_decon_finish(decon)) {
		decon->timeouts++;
		dev_warn_ratelimited(decon->dev,
			"kein Bildende nach %d ms (TRIG_CON 0x%08x INT_PEND 0x%08x Bildzähler %u)\n",
			GS101_FRAME_TIMEOUT_MS,
			readl(decon->main + DECON_TRIG_CON),
			readl(decon->main + DECON_INT_PEND),
			readl(decon->main + DECON_FRAME_COUNT));
	}
}

static irqreturn_t gs101_decon_irq(int irq, void *data)
{
	struct gs101_decon *decon = data;
	u32 pend, extra;

	pend = readl(decon->main + DECON_INT_PEND);
	extra = readl(decon->main + DECON_INT_PEND_EXTRA);
	if (!pend && !extra)
		return IRQ_NONE;
	writel(pend, decon->main + DECON_INT_PEND);
	writel(extra, decon->main + DECON_INT_PEND_EXTRA);

	if (pend & INT_PEND_FRAME_START) {
		/* Einzelbild: sofort wieder maskieren (wie Android decon_reg_set_trigger) */
		gs101_decon_set_trigger(decon, false);
		decon->frame_starts++;
	}
	if (pend & INT_PEND_FRAME_DONE) {
		decon->frame_dones++;
		cancel_delayed_work(&decon->watchdog);
		gs101_decon_finish(decon);
	}
	if (extra)
		dev_warn_ratelimited(decon->dev, "DECON-Fehler INT_PEND_EXTRA 0x%08x\n",
				     extra);
	return IRQ_HANDLED;
}

static enum drm_mode_status gs101_decon_mode_valid(struct drm_crtc *crtc,
						   const struct drm_display_mode *mode)
{
	if (mode->hdisplay != GS101_MODE_W || mode->vdisplay != GS101_MODE_H)
		return MODE_BAD;
	return MODE_OK;
}

static int gs101_decon_atomic_check(struct drm_crtc *crtc,
				    struct drm_atomic_commit *state)
{
	struct drm_crtc_state *cs = drm_atomic_get_new_crtc_state(state, crtc);

	/* ohne Ebene würde DECON einen womöglich schon freigegebenen Puffer lesen */
	if (cs->active && !(cs->plane_mask & drm_plane_mask(crtc->primary)))
		return -EINVAL;
	return 0;
}

static void gs101_decon_atomic_enable(struct drm_crtc *crtc,
				      struct drm_atomic_commit *state)
{
	struct gs101_decon *decon = to_decon(crtc);

	/* Bootloader-Zustand bleibt; nur Einzelbild-Trigger und IRQs an */
	gs101_decon_set_trigger(decon, false);
	writel(~0U, decon->main + DECON_INT_PEND);
	writel(~0U, decon->main + DECON_INT_PEND_EXTRA);
	writel(readl(decon->main + DECON_INT_EN) | INT_EN_MASTER |
	       INT_EN_FRAME_START | INT_EN_FRAME_DONE,
	       decon->main + DECON_INT_EN);
}

static void gs101_decon_atomic_disable(struct drm_crtc *crtc,
				       struct drm_atomic_commit *state)
{
	struct gs101_decon *decon = to_decon(crtc);

	gs101_decon_set_trigger(decon, false);
	writel(readl(decon->main + DECON_INT_EN) & ~INT_EN_MASTER,
	       decon->main + DECON_INT_EN);
	cancel_delayed_work_sync(&decon->watchdog);
	gs101_decon_finish(decon);
}

static void gs101_decon_atomic_flush(struct drm_crtc *crtc,
				     struct drm_atomic_commit *state)
{
	struct gs101_decon *decon = to_decon(crtc);
	struct drm_device *drm = crtc->dev;

	spin_lock_irq(&drm->event_lock);
	if (crtc->state->event) {
		WARN_ON(decon->event);
		decon->event = crtc->state->event;
		crtc->state->event = NULL;
	}
	spin_unlock_irq(&drm->event_lock);

	/* neue Ebenenregister beim nächsten Bild übernehmen, genau ein Bild auslösen */
	writel(gs101_shd_up_req(), decon->main + DECON_SHD_REG_UP_REQ);
	gs101_decon_set_trigger(decon, true);
	mod_delayed_work(system_percpu_wq, &decon->watchdog,
			 msecs_to_jiffies(GS101_FRAME_TIMEOUT_MS));
}

static const struct drm_crtc_helper_funcs gs101_decon_helper_funcs = {
	.mode_valid = gs101_decon_mode_valid,
	.atomic_check = gs101_decon_atomic_check,
	.atomic_flush = gs101_decon_atomic_flush,
	.atomic_enable = gs101_decon_atomic_enable,
	.atomic_disable = gs101_decon_atomic_disable,
};

static const struct drm_crtc_funcs gs101_decon_crtc_funcs = {
	.set_config = drm_atomic_helper_set_config,
	.page_flip = drm_atomic_helper_page_flip,
	.destroy = drm_crtc_cleanup,
	.reset = drm_atomic_helper_crtc_reset,
	.atomic_duplicate_state = drm_atomic_helper_crtc_duplicate_state,
	.atomic_destroy_state = drm_atomic_helper_crtc_destroy_state,
};

static int gs101_decon_bind(struct device *dev, struct device *master,
			    void *data)
{
	struct gs101_decon *decon = dev_get_drvdata(dev);
	struct drm_plane *primary = NULL, *plane;
	struct drm_device *drm = data;
	int ret;

	drm_for_each_plane(plane, drm)
		if (plane->type == DRM_PLANE_TYPE_PRIMARY)
			primary = plane;
	if (!primary)
		return dev_err_probe(dev, -ENODEV, "keine Primärebene (DPP)\n");

	ret = drm_crtc_init_with_planes(drm, &decon->crtc, primary, NULL,
					&gs101_decon_crtc_funcs, NULL);
	if (ret)
		return ret;
	drm_crtc_helper_add(&decon->crtc, &gs101_decon_helper_funcs);
	primary->possible_crtcs = drm_crtc_mask(&decon->crtc);
	return 0;
}

static const struct component_ops gs101_decon_component_ops = {
	.bind = gs101_decon_bind,
};

static int gs101_decon_probe(struct platform_device *pdev)
{
	static const char * const irq_names[] = {
		"frame_start", "frame_done", "extra",
	};
	struct device *dev = &pdev->dev;
	struct gs101_decon_boot boot;
	struct gs101_decon *decon;
	const char *why;
	unsigned int i;
	int ret;

	decon = devm_kzalloc(dev, sizeof(*decon), GFP_KERNEL);
	if (!decon)
		return -ENOMEM;
	decon->dev = dev;
	spin_lock_init(&decon->reg_lock);
	INIT_DELAYED_WORK(&decon->watchdog, gs101_decon_watchdog);
	platform_set_drvdata(pdev, decon);

	decon->main = devm_platform_ioremap_resource_byname(pdev, "main");
	if (IS_ERR(decon->main))
		return PTR_ERR(decon->main);
	decon->win = devm_platform_ioremap_resource_byname(pdev, "win");
	if (IS_ERR(decon->win))
		return PTR_ERR(decon->win);
	decon->wincon = devm_platform_ioremap_resource_byname(pdev, "wincon");
	if (IS_ERR(decon->wincon))
		return PTR_ERR(decon->wincon);

	/*
	 * Die cmu_dpu-Takte laufen schon (Bootloader); einschalten erhöht nur
	 * den Referenzzähler, damit niemand sie abschaltet.
	 */
	ret = devm_clk_bulk_get_all_enabled(dev, &decon->clks);
	if (ret < 0)
		return dev_err_probe(dev, ret, "cmu_dpu-Takte fehlen\n");

	boot.global_con = readl(decon->main + DECON_GLOBAL_CON);
	boot.data_path = readl(decon->main + DECON_DATA_PATH_CON_0);
	boot.wincon = readl(decon->wincon + DECON_WIN_OFFSET(GS101_BOOT_WIN) +
			    WINCON_CON_WIN);
	boot.win_end = readl(decon->win + DECON_WIN_OFFSET(GS101_BOOT_WIN) +
			     WIN_END_POSITION);
	ret = gs101_decon_check_boot(&boot, &why);
	if (ret)
		return dev_err_probe(dev, ret,
			"Bootzustand passt nicht: %s (GLOBAL_CON 0x%08x DATA_PATH 0x%08x WINCON 0x%08x WIN_END 0x%08x) - simpledrm bleibt\n",
			why, boot.global_con, boot.data_path, boot.wincon,
			boot.win_end);

	/* INT_EN-Hauptschalter ist aus (Bootloader) – IRQs kommen erst nach atomic_enable */
	for (i = 0; i < ARRAY_SIZE(irq_names); i++) {
		int irq = platform_get_irq_byname(pdev, irq_names[i]);

		if (irq < 0)
			return irq;
		ret = devm_request_irq(dev, irq, gs101_decon_irq, 0,
				       dev_name(dev), decon);
		if (ret)
			return dev_err_probe(dev, ret, "IRQ %s\n", irq_names[i]);
	}

	dev_info(dev, "DECON0 Version 0x%08x übernommen (TRIG_CON 0x%08x, Bildzähler %u)\n",
		 readl(decon->main + DECON_VERSION),
		 readl(decon->main + DECON_TRIG_CON),
		 readl(decon->main + DECON_FRAME_COUNT));
	debugfs_create_devm_seqfile(dev, "decon", gs101_debugfs_root,
				    gs101_decon_show);
	return component_add(dev, &gs101_decon_component_ops);
}

static const struct of_device_id gs101_decon_of_match[] = {
	{ .compatible = "google,gs101-decon" },
	{ }
};
MODULE_DEVICE_TABLE(of, gs101_decon_of_match);

struct platform_driver gs101_decon_driver = {
	.probe = gs101_decon_probe,
	.driver = {
		.name = "gs101-decon",
		.of_match_table = gs101_decon_of_match,
		.dev_groups = gs101_decon_groups,
		.suppress_bind_attrs = true,
	},
};
```

- [ ] **Schritt 3: DPP als Primärebene**

`linux/drivers/gpu/drm/gs101/gs101_dpp.c` vollständig ersetzen durch:
```c
// SPDX-License-Identifier: GPL-2.0-only
/*
 * DPP L0 (DPU_DMA + DPP) des gs101, in DRM die Primärebene. Je Commit
 * werden Bildadresse, Größen und Format gesetzt; alles Übrige bleibt, wie
 * der Bootloader es eingerichtet hat (Spec 4.2).
 *
 * Lokal für das Pixel 6, nicht für upstream.
 */
#include <linux/clk.h>
#include <linux/component.h>
#include <linux/debugfs.h>
#include <linux/dma-mapping.h>
#include <linux/io.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/seq_file.h>

#include <drm/drm_atomic.h>
#include <drm/drm_atomic_helper.h>
#include <drm/drm_device.h>
#include <drm/drm_fb_dma_helper.h>
#include <drm/drm_fourcc.h>
#include <drm/drm_framebuffer.h>
#include <drm/drm_modeset_helper_vtables.h>
#include <drm/drm_plane.h>
#include <drm/drm_print.h>
#include <drm/drm_rect.h>

#include "gs101_drm.h"
#include "gs101_hw.h"
#include "gs101_regs.h"

struct gs101_dpp {
	struct device *dev;
	void __iomem *dma;
	void __iomem *dpp;
	struct clk_bulk_data *clks;
	struct drm_plane plane;
	u32 format_override;	/* debugfs; > 0x3f = aus (Formattest, Aufgabe 5) */
};

static inline struct gs101_dpp *to_dpp(struct drm_plane *plane)
{
	return container_of(plane, struct gs101_dpp, plane);
}

static const u32 gs101_dpp_formats[] = {
	DRM_FORMAT_XRGB8888,
	DRM_FORMAT_ARGB8888,
};

static int gs101_dpp_show(struct seq_file *s, void *data)
{
	struct gs101_dpp *dpp = dev_get_drvdata(s->private);
	static const struct {
		const char *name;
		u32 reg;
	} regs[] = {
		{ "RDMA_ENABLE     ", RDMA_ENABLE },
		{ "RDMA_IN_CTRL_0  ", RDMA_IN_CTRL_0 },
		{ "RDMA_SRC_SIZE   ", RDMA_SRC_SIZE },
		{ "RDMA_SRC_OFFSET ", RDMA_SRC_OFFSET },
		{ "RDMA_IMG_SIZE   ", RDMA_IMG_SIZE },
		{ "RDMA_BASEADDR_Y8", RDMA_BASEADDR_Y8 },
	};
	unsigned int i;

	/* Spalte 2 = Schattenregister: das, was die Hardware gerade benutzt */
	for (i = 0; i < ARRAY_SIZE(regs); i++)
		seq_printf(s, "%s 0x%08x  Schatten 0x%08x\n", regs[i].name,
			   readl(dpp->dma + regs[i].reg),
			   readl(dpp->dma + DMA_SHD_OFFSET + regs[i].reg));
	seq_printf(s, "format_override 0x%x\n", dpp->format_override);
	return 0;
}

static int gs101_dpp_atomic_check(struct drm_plane *plane,
				  struct drm_atomic_commit *state)
{
	struct drm_plane_state *ps = drm_atomic_get_new_plane_state(state, plane);
	struct drm_crtc_state *cs;
	struct gs101_layout l;
	int ret;

	if (!ps->crtc)
		return 0;
	cs = drm_atomic_get_new_crtc_state(state, ps->crtc);
	ret = drm_atomic_helper_check_plane_state(ps, cs, DRM_PLANE_NO_SCALING,
						  DRM_PLANE_NO_SCALING,
						  false, false);
	if (ret || !ps->visible)
		return ret;

	l = (struct gs101_layout) {
		.fb_width = ps->fb->width,
		.fb_height = ps->fb->height,
		.pitch = ps->fb->pitches[0],
		.cpp = ps->fb->format->cpp[0],
		.src_x = ps->src.x1 >> 16,
		.src_y = ps->src.y1 >> 16,
		.src_w = drm_rect_width(&ps->src) >> 16,
		.src_h = drm_rect_height(&ps->src) >> 16,
		.mode_w = cs->mode.hdisplay,
		.mode_h = cs->mode.vdisplay,
	};
	ret = gs101_dpp_check_layout(&l);
	if (ret)
		drm_dbg_kms(plane->dev,
			    "Ebene abgelehnt: fb %ux%u pitch %u cpp %u src %u,%u %ux%u\n",
			    l.fb_width, l.fb_height, l.pitch, l.cpp,
			    l.src_x, l.src_y, l.src_w, l.src_h);
	return ret;
}

static void gs101_dpp_atomic_update(struct drm_plane *plane,
				    struct drm_atomic_commit *state)
{
	struct drm_plane_state *ps = drm_atomic_get_new_plane_state(state, plane);
	struct gs101_dpp *dpp = to_dpp(plane);
	struct drm_framebuffer *fb = ps->fb;
	dma_addr_t addr;
	int fmt;
	u32 v;

	if (!ps->visible || !fb)
		return;

	addr = drm_fb_dma_get_gem_addr(fb, ps, 0);
	if (upper_32_bits(addr)) {
		drm_err_ratelimited(plane->dev,
				    "Puffer bei %pad liegt über 4 GiB - nicht anzeigbar\n",
				    &addr);
		return;
	}

	fmt = dpp->format_override <= 0x3f ? dpp->format_override :
					     gs101_dpp_format(fb->format->format);
	v = readl(dpp->dma + RDMA_IN_CTRL_0) & ~IDMA_IMG_FORMAT_MASK;
	writel(v | IDMA_IMG_FORMAT(fmt), dpp->dma + RDMA_IN_CTRL_0);
	/* Pufferbreite samt Polsterung (kein Stride-Register), sichtbarer Bereich */
	writel(gs101_rdma_size(fb->pitches[0] / 4, fb->height),
	       dpp->dma + RDMA_SRC_SIZE);
	writel(0, dpp->dma + RDMA_SRC_OFFSET);
	writel(gs101_rdma_size(drm_rect_width(&ps->src) >> 16,
			       drm_rect_height(&ps->src) >> 16),
	       dpp->dma + RDMA_IMG_SIZE);
	writel(lower_32_bits(addr), dpp->dma + RDMA_BASEADDR_Y8);
}

static const struct drm_plane_helper_funcs gs101_dpp_helper_funcs = {
	.atomic_check = gs101_dpp_atomic_check,
	.atomic_update = gs101_dpp_atomic_update,
};

static const struct drm_plane_funcs gs101_dpp_plane_funcs = {
	.update_plane = drm_atomic_helper_update_plane,
	.disable_plane = drm_atomic_helper_disable_plane,
	.destroy = drm_plane_cleanup,
	.reset = drm_atomic_helper_plane_reset,
	.atomic_duplicate_state = drm_atomic_helper_plane_duplicate_state,
	.atomic_destroy_state = drm_atomic_helper_plane_destroy_state,
};

static int gs101_dpp_bind(struct device *dev, struct device *master,
			  void *data)
{
	struct gs101_dpp *dpp = dev_get_drvdata(dev);
	struct drm_device *drm = data;
	int ret;

	/* GEM-Puffer gegen den DPP anlegen: 32-Bit-DMA-Maske, CMA, kein IOMMU */
	drm_dev_set_dma_dev(drm, dev);

	ret = drm_universal_plane_init(drm, &dpp->plane, 0,
				       &gs101_dpp_plane_funcs,
				       gs101_dpp_formats,
				       ARRAY_SIZE(gs101_dpp_formats), NULL,
				       DRM_PLANE_TYPE_PRIMARY, NULL);
	if (ret)
		return ret;
	drm_plane_helper_add(&dpp->plane, &gs101_dpp_helper_funcs);
	return 0;
}

static const struct component_ops gs101_dpp_component_ops = {
	.bind = gs101_dpp_bind,
};

static int gs101_dpp_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	struct gs101_dpp *dpp;
	const char *why;
	u32 size, base;
	int ret;

	dpp = devm_kzalloc(dev, sizeof(*dpp), GFP_KERNEL);
	if (!dpp)
		return -ENOMEM;
	dpp->dev = dev;
	dpp->format_override = U32_MAX;
	platform_set_drvdata(pdev, dpp);

	dpp->dma = devm_platform_ioremap_resource_byname(pdev, "dma");
	if (IS_ERR(dpp->dma))
		return PTR_ERR(dpp->dma);
	dpp->dpp = devm_platform_ioremap_resource_byname(pdev, "dpp");
	if (IS_ERR(dpp->dpp))
		return PTR_ERR(dpp->dpp);

	/* RDMA_BASEADDR_Y8 hat 32 Bit, die SysMMU bleibt umgangen (Spec 4.1) */
	ret = dma_set_mask_and_coherent(dev, DMA_BIT_MASK(32));
	if (ret)
		return dev_err_probe(dev, ret, "keine 32-Bit-DMA-Maske\n");

	ret = devm_clk_bulk_get_all_enabled(dev, &dpp->clks);
	if (ret < 0)
		return dev_err_probe(dev, ret, "cmu_dpu-Takte fehlen\n");

	size = readl(dpp->dma + RDMA_IMG_SIZE);
	base = readl(dpp->dma + RDMA_BASEADDR_Y8);
	ret = gs101_dpp_check_boot(size, base, &why);
	if (ret)
		return dev_err_probe(dev, ret,
			"Bootzustand passt nicht: %s (IMG_SIZE 0x%08x BASEADDR 0x%08x) - simpledrm bleibt\n",
			why, size, base);

	dev_info(dev, "DPP L0 Version 0x%08x/0x%08x übernommen, Bild bei 0x%08x\n",
		 readl(dpp->dpp + DPP_COM_VERSION),
		 readl(dpp->dma + GLB_DPU_DMA_VERSION), base);
	debugfs_create_devm_seqfile(dev, "dpp", gs101_debugfs_root,
				    gs101_dpp_show);
	debugfs_create_x32("dpp_format_override", 0600, gs101_debugfs_root,
			   &dpp->format_override);
	return component_add(dev, &gs101_dpp_component_ops);
}

static const struct of_device_id gs101_dpp_of_match[] = {
	{ .compatible = "google,gs101-dpp" },
	{ }
};
MODULE_DEVICE_TABLE(of, gs101_dpp_of_match);

struct platform_driver gs101_dpp_driver = {
	.probe = gs101_dpp_probe,
	.driver = {
		.name = "gs101-dpp",
		.of_match_table = gs101_dpp_of_match,
		.suppress_bind_attrs = true,
	},
};
```

- [ ] **Schritt 4: DSIM als Encoder mit Panel-Bridge und Connector**

In `linux/drivers/gpu/drm/gs101/gs101_dsim.c` (Stand aus Aufgabe 4) folgende Änderungen:

a) Nach `#include <linux/debugfs.h>` ergänzen:
```c
#include <linux/component.h>
```
und nach `#include <drm/drm_mipi_dsi.h>` ergänzen:
```c
#include <drm/drm_bridge.h>
#include <drm/drm_bridge_connector.h>
#include <drm/drm_connector.h>
#include <drm/drm_crtc.h>
#include <drm/drm_encoder.h>
#include <drm/drm_simple_kms_helper.h>
```
b) In `struct gs101_dsim` nach `struct drm_panel *panel;` ergänzen:
```c
	struct drm_encoder encoder;
```
c) Direkt vor `static int gs101_dsim_attach(` einfügen:
```c
static int gs101_dsim_bind(struct device *dev, struct device *master,
			   void *data)
{
	struct gs101_dsim *dsim = dev_get_drvdata(dev);
	struct drm_device *drm = data;
	struct drm_connector *connector;
	struct drm_bridge *bridge;
	int ret;

	ret = drm_simple_encoder_init(drm, &dsim->encoder, DRM_MODE_ENCODER_DSI);
	if (ret)
		return ret;
	dsim->encoder.possible_crtcs = drm_crtc_mask(drm_crtc_from_index(drm, 0));

	bridge = drmm_panel_bridge_add(drm, dsim->panel);
	if (IS_ERR(bridge))
		return PTR_ERR(bridge);
	ret = drm_bridge_attach(&dsim->encoder, bridge, NULL,
				DRM_BRIDGE_ATTACH_NO_CONNECTOR);
	if (ret)
		return ret;

	connector = drm_bridge_connector_init(drm, &dsim->encoder);
	if (IS_ERR(connector))
		return PTR_ERR(connector);
	return drm_connector_attach_encoder(connector, &dsim->encoder);
}

static const struct component_ops gs101_dsim_component_ops = {
	.bind = gs101_dsim_bind,
};

```
d) In `gs101_dsim_attach()` die letzte Zeile `	return 0;` ersetzen durch:
```c
	/* erst jetzt mitbinden: Das Panel hält VCI, bevor simpledrm verdrängt wird */
	return component_add(dsim->dev, &gs101_dsim_component_ops);
```
e) `gs101_dsim_detach()` ersetzen durch:
```c
static int gs101_dsim_detach(struct mipi_dsi_host *host,
			     struct mipi_dsi_device *device)
{
	struct gs101_dsim *dsim = host_to_dsim(host);

	component_del(dsim->dev, &gs101_dsim_component_ops);
	dsim->panel = NULL;
	return 0;
}
```

- [ ] **Schritt 5: Testschalter aus dem Panel-Treiber entfernen**

In `linux/drivers/gpu/drm/panel/panel-samsung-s6e3fc3.c` entfernen:
- in `struct s6e3fc3` die Zeile `	struct dentry *debugfs;`
- den ganzen Block von `/* Testschalter für Aufgabe 4 (ohne DRM-Gerät): 0 = aus, 1 = an */` bis einschließlich `			 s6e3fc3_debug_power_set, "%llu\n");`
- im Probe die drei Zeilen ab `	ctx->debugfs = debugfs_create_dir("panel-s6e3fc3", NULL);` bis `				   &s6e3fc3_debug_power_fops);`
- `#include <linux/debugfs.h>`

Begründung: Ab jetzt schaltet DRM das Panel; ein zweiter Weg würde den Zustand verfälschen.

- [ ] **Schritt 6: Übersetzen, KUnit, Commit, Export, Paket r15**

```bash
cd ~/Projekte/Pixel6/linux
make ARCH=arm64 LLVM=1 O=../linux-out -j24 W=1 drivers/gpu/drm/gs101/ drivers/gpu/drm/panel/panel-samsung-s6e3fc3.o 2>&1 | grep -E "warning|error"; echo "exit=${PIPESTATUS[0]}"
./tools/testing/kunit/kunit.py run --arch=arm64 --make_options LLVM=1 --build_dir=../linux-kunit --kunitconfig=drivers/gpu/drm/gs101 --jobs=24 | tail -3
git add -A && git commit -q -m "drm/gs101: DRM-Gerät, CRTC mit Einzelbild-Trigger, Primärebene, DSI-Connector"
~/Projekte/Pixel6/scripts/export-gs101-display.sh
```
Erwartet: keine Warnungen, `exit=0`; KUnit 11/11. Danach in `APKBUILD` `pkgrel=14` → `pkgrel=15`.

- [ ] **Schritt 7: Testbild-Skript**

`scripts/testbild-fb.py`:
```python
#!/usr/bin/env python3
# Farbtestbild für /dev/fb0 (fbdev-Emulation von gs101-drm, XRGB8888):
# von oben Rot, Grün, Blau, Weiß, Schwarz, Grau. Das vierte Byte ist
# absichtlich 0: Wertet die Hardware es als Alpha, wird das Bild schwarz
# statt farbig – genau das soll der Formattest erkennen (Aufgabe 5).
stride = int(open('/sys/class/graphics/fb0/stride').read())
w, h = (int(x) for x in open('/sys/class/graphics/fb0/virtual_size').read().split(','))
h = min(h, 2400)
bands = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255), (0, 0, 0), (128, 128, 128)]
out = bytearray()
for y in range(h):
    r, g, b = bands[min(y * len(bands) // h, len(bands) - 1)]
    line = bytes((b, g, r, 0)) * w
    out += line + bytes(stride - len(line))
with open('/dev/fb0', 'wb') as f:
    f.write(out)
```

- [ ] **Schritt 8: Bauen und RAM-Boot r15**

Gerätetest-Ablauf G2–G8 mit r15. Danach:
```bash
ssh user@172.16.42.1 'journalctl -b -o short-monotonic --no-pager | grep -E "gs101-drm angemeldet|Started greetd|s6e3fc3|gs101-decon.*(Bildende|Fehler)"; for c in /sys/class/drm/card*-DSI-1; do echo $c $(cat $c/status) $(cat $c/modes); done; ls -l /proc/$(pgrep -x phoc)/fd 2>/dev/null | grep dri; ls -l /sys/class/drm/card*/device/driver'
```
Erwartet:
- `gs101-drm angemeldet, simpledrm verdrängt`, und zwar **vor** `Started greetd.service`
- `cardN-DSI-1 connected 1080x2400`
- phoc hält `/dev/dri/cardN` offen, und dessen `device/driver` zeigt auf `gs101-drm`
- Nutzer: Phosh erscheint mit Skalierung 2.5, Touch funktioniert, Bild ohne Fehler

Startet phoc zu früh, noch auf simpledrm (die Reihenfolge im Journal stimmt dann nicht, oder es gibt keine Anzeige): `sudo systemctl restart greetd` als Notlösung testen und im Logbuch vermerken. Die Startreihenfolge wird dann ein eigener Folgeschritt.

- [ ] **Schritt 9: Formattest (Review-Fokus 2)**

Nutzer: `! ssh -t user@172.16.42.1 'sudo systemctl stop greetd'`. Die Konsole oder ein schwarzer Bildschirm erscheint. Dann:
```bash
scp ~/Projekte/Pixel6/scripts/testbild-fb.py user@172.16.42.1:~/ && ssh user@172.16.42.1 'python3 ~/testbild-fb.py'
```
Erwartet (Nutzer): von oben die Streifen Rot, Grün, Blau, Weiß, Schwarz, Grau.
Bei falschen Farben oder schwarzem Bild nacheinander die Kandidaten 7, 0 und 3 probieren und das Testbild neu schreiben (Nutzer):
```
! ssh -t user@172.16.42.1 'echo 7 | sudo tee /sys/kernel/debug/gs101-drm/dpp_format_override; python3 ~/testbild-fb.py'
```
- Der Wert, der korrekte Farben liefert, ist der XRGB8888-Code.
- Danach mit `gs101_dpp_format()` und den KUnit-Erwartungen in `gs101_hw_test.c` abgleichen; ARGB8888 entsprechend (Android-Paar 3/7 oder Bootloader-Paar 0/4).
- Nach einer Korrektur: KUnit rot → grün, Commit, und bei r16 den Gerätetest-Ablauf wiederholen.

Zum Schluss Override aus: `echo 0xffffffff | sudo tee …/dpp_format_override`. Nutzer: `sudo systemctl start greetd`, entsperren, „Developer“.

- [ ] **Schritt 10: Ohne Kopie, Stillstand, GPU-Leistung**

Nutzer:
```
! ssh -t user@172.16.42.1 'sudo cat /sys/kernel/debug/gs101-drm/dpp /sys/kernel/debug/gs101-drm/decon; sudo grep -A8 "plane\[" /sys/kernel/debug/dri/*/state | grep -E "plane|fb=|format|pitch|size"'
```
Erwartet:
- `RDMA_BASEADDR_Y8` ≠ `0xfac00000`; die Adresse liegt im CMA-Bereich aus Aufgabe 3.
- `RDMA_SRC_SIZE` ist `0x09600438` oder gepolstert `0x09600440` (Review-Fokus 1).
- Das Bild ist dabei nicht verschert (Nutzer).

Stillstand (ohne root):
```bash
ssh user@172.16.42.1 'F=/sys/bus/platform/devices/1c300000.display-controller/frame_count; a=$(cat $F); sleep 10; b=$(cat $F); echo "Bilder in 10 s: $((b-a))"'
```
Erwartet: 0–2 Bilder in 10 s, ohne Berührung (die Uhr ändert sich einmal pro Minute). Beim Wischen durch die App-Übersicht steigt der Zähler deutlich.

GPU:
```bash
ssh user@172.16.42.1 'export XDG_RUNTIME_DIR=/run/user/$(id -u) WAYLAND_DISPLAY=wayland-0; glmark2-es2-wayland --fullscreen 2>&1 | tail -2; journalctl -k -b --no-pager | grep -ci -E "panfrost.*(fault|timeout)"'
```
Erwartet: Score ≥ 488, 0 GPU-Fehler. Nutzer beurteilt die Flüssigkeit beim Wischen im Vergleich zu r12.

- [ ] **Schritt 11: Commits und Doku**

```bash
cd ~/Projekte/Pixel6/pmaports && git add -A device/testing/linux-postmarketos-gs101 && git commit -m "local: linux-postmarketos-gs101: gs101-drm DRM-Gerät (ohne Kopie, Einzelbild), pkgrel 15"
cd ~/Projekte/Pixel6 && find patches/pmaports -name "*.patch" -delete && git -C pmaports format-patch -q origin/main..HEAD -o "$PWD/patches/pmaports/"
git add scripts/testbild-fb.py patches/pmaports logbuch.md CLAUDE.md && git commit -m "Phase 5a: r15 – gs101-drm ersetzt simpledrm" && git push
```
Logbuch: Startreihenfolge, Formattest-Ergebnis, Bildadresse, Stillstand-Zähler, glmark2. Status in `CLAUDE.md`.

---

### Aufgabe 6: Display aus/an mit Phosh, Abnahme, Flashen, Doku

**Dateien:**
- Ändern: `logbuch.md`, `CLAUDE.md`, `docs/roadmap.md`, `.claude/skills/oriole-ui/SKILL.md`, `patches/pmaports/`

- [ ] **Schritt 1: Display aus über Phosh – Power-Mode und Strom (Abnahme 4)**

Nutzer: Power-Taste drücken (Phosh-Blank). Dann:
```bash
ssh user@172.16.42.1 'journalctl -k -b --no-pager | grep "s6e3fc3" | tail -2; systemd-run --user --unit=strom-a5 sh ~/stromkurz.sh'
```
Erwartet: `aus: … Power-Mode 0x08` bzw. `0x00`, also Sleep.
Nutzer: Kabel innerhalb von 30 s ziehen, etwa 3 Minuten warten, einstecken, aufwecken, entsperren, „Developer“ wählen.
Auswerten wie in Aufgabe 1 Schritt 3, Ergebnis in `$S/strom-r15-A.log`.
Erwartet: **Mittel ≤ 245 mA** (r12: ≈ 313 mA).

- [ ] **Schritt 2: Display an, Stillstand (Abnahme 5)**

Wie Aufgabe 1 Schritt 4: Unit `strom-b5`, Ergebnis in `$S/strom-r15-B.log`.
Erwartet: messbar unter dem r12-Wert B. Es gibt keine feste Grenze; das Ergebnis wird dokumentiert.

- [ ] **Schritt 3: 20 Aus/An-Zyklen, Helligkeit, Touch (Abnahme 6, Review-Fokus 3 und 4)**

- Nutzer: 20-mal Power-Taste (aus/an), jeweils kurz warten, bis das Bild da ist.
- Dann ohne root: `ssh user@172.16.42.1 'journalctl -k -b --no-pager | grep -c "s6e3fc3.*: an:"; journalctl -k -b --no-pager | grep -E "Einschalten fehlgeschlagen|DSI-Senden hängt|keine DSI-Antwort|kein Bildende" | tail -5'`
- Erwartet: ≥ 20 `an:`-Zeilen und keine Fehlerzeilen.
- Nutzer: Touch funktioniert (App öffnen, wischen). Helligkeitsregler in Phosh ganz links, Mitte, ganz rechts → sichtbar dunkel, mittel, hell. Danach aus/an → die Helligkeit bleibt erhalten.
- Helligkeit während des Schaltens (Nutzer, während ein zweiter Mensch bzw. der Nutzer selbst etwa 5-mal die Power-Taste drückt):
  ```
  ! ssh -t user@172.16.42.1 'for i in $(seq 1 60); do echo $((RANDOM % 2044 + 4)) | sudo tee /sys/class/backlight/s6e3fc3/brightness >/dev/null; sleep 0.5; done; echo fertig'
  ```
  Erwartet: kein Hänger, keine Fehlerzeilen im Journal, Bild nach dem letzten Einschalten korrekt.

- [ ] **Schritt 4: 30 Minuten Nutzung, CMA (Abnahme 7, Review-Fokus 5)**

Vorher und nachher: `ssh user@172.16.42.1 'grep -E "CmaTotal|CmaFree" /proc/meminfo; journalctl -k -b --no-pager | grep -c -E "kein Bildende|DSI-Senden hängt|keine DSI-Antwort|DECON-Fehler|über 4 GiB"'`
Nutzer: 30 Minuten normal benutzen (Apps, App-Übersicht, Tastatur, Einstellungen, mehrfach aus/an).
Erwartet: Fehlerzähler 0. `CmaFree` liegt nachher im selben Bereich wie vorher; er darf schwanken, aber nicht stetig fallen.

- [ ] **Schritt 5: Neustart und Ausschalten aus beiden Zuständen (Review-Fokus 5)**

- (a) Display an → Nutzer: `! ssh -t user@172.16.42.1 sudo reboot`. Erwartet: Das Gerät startet neu (in den geflashten r12), ohne Hänger.
- (b) r15 erneut per RAM-Boot starten (G7–G8). Display aus (Power-Taste) → Nutzer: `sudo reboot` per SSH. Erwartet wie (a).
- (c) r15 per RAM-Boot. Nutzer: `sudo poweroff` per SSH. Erwartet: Das Gerät ist aus. Einschalten mit der Power-Taste bootet r12.

- [ ] **Schritt 6: Notbremse (Abnahme 8)**

r15 per RAM-Boot (G7–G8). Nutzer:
```
! ssh -t user@172.16.42.1 'printf "blacklist gs101_drm\nblacklist panel_samsung_s6e3fc3\n" | sudo tee /etc/modprobe.d/gs101-drm-aus.conf && sudo systemctl reboot --reboot-argument=bootloader'
```
Dann `fastboot stage …/vendor_boot.img && fastboot boot …/boot.img` (r15). Prüfen:
```bash
ssh user@172.16.42.1 'lsmod | grep -c gs101_drm; ls /sys/class/drm/ | grep -c Unknown-1'
```
Erwartet: `0` (Modul nicht geladen) und `1` (simpledrm aktiv). Nutzer sieht Phosh wie unter r12.
Danach Nutzer: `sudo rm /etc/modprobe.d/gs101-drm-aus.conf`.

- [ ] **Schritt 7: Abnahme-Zusammenfassung und Flash-Freigabe**

Dem Nutzer eine Tabelle der Abnahmekriterien 1–8 (Spec 5) mit Messwert, Erwartung und ✅/❌ zeigen.
- **Nur wenn alle ✅:** Freigabe einholen („r15 dauerhaft flashen?“).
- Mit Freigabe: Nutzer bootet in den Bootloader, dann:
  ```bash
  fastboot getvar current-slot   # muss a sein
  fastboot flash boot_a $S/r15/boot.img && fastboot flash vendor_boot_a $S/r15/vendor_boot.img && fastboot reboot
  ```
- Nach dem Start: `ssh user@172.16.42.1 'uname -v'` → `#16-postmarketOS`, und Phosh läuft auf `DSI-1`.

- [ ] **Schritt 8: Dokumentation**

- `CLAUDE.md`:
  - Status Phase 5a ✅ mit Messwerten
  - Fakten Anzeige: `gs101-drm` statt simpledrm, `DSI-1`, Backlight `s6e3fc3` 0–2047, Bildzähler-Pfad, Notbremse `/etc/modprobe.d/gs101-drm-aus.conf`
  - Kernel `r15 geflasht`, Gerätepaket r7
  - nächster Schritt: Phase 5b
- `.claude/skills/oriole-ui/SKILL.md`: Abschnitt „Anzeige (gs101-drm)“ mit
  - Prüfen (Journal-Meldungen, `cardN-DSI-1`, `frame_count`, debugfs-Dateien)
  - Helligkeit
  - Notbremse
  - „Bildschirm schwarz nach Aus/An“ → Journal `s6e3fc3`, Parameter `lp_cmds`
- `docs/roadmap.md`: Teil D um 5a–5e ergänzen, 5a ✅.
- Logbuch-Eintrag zur Abnahme.
- Patches exportieren:
  ```bash
  cd ~/Projekte/Pixel6 && find patches/pmaports -name "*.patch" -delete && git -C pmaports format-patch -q origin/main..HEAD -o "$PWD/patches/pmaports/"
  git add -A CLAUDE.md docs .claude/skills/oriole-ui logbuch.md patches/pmaports && git commit -m "Phase 5a abgeschlossen: gs101-drm + Panel S6E3FC3, r15 geflasht" && git push
  ```
