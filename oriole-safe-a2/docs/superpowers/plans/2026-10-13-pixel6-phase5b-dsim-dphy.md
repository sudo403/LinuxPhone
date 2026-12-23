# Phase 5b: DSIM und D-PHY selbst initialisieren – Umsetzungsplan

> **Für ausführende Agenten:** PFLICHT-UNTERSKILL: superpowers:subagent-driven-development (empfohlen) oder superpowers:executing-plans, Task für Task. Schritte sind Checkboxen (`- [ ]`). Geräteschritte (Flashen, RAM-Boot, Messungen, Power-Taste) führt der Koordinator zusammen mit dem Nutzer aus, nicht ein Subagent.

**Ziel:** `gs101-drm` stoppt DSIM0 und D-PHY bei „Display aus“ vollständig (HS-Takt, Lanes, PLL aus, PHY isoliert) und initialisiert sie bei „Display an“ selbst; beim Boot bleibt die Übernahme des Bootloader-Zustands.

**Architektur:** Die Init- und Stoppabläufe nach Android `cal_9845/dsim_reg.c` entstehen als reine Daten (`gs101_dsim_seq.c`: Schritte „Schreiben/RMW/Warten“ je Registerbereich). KUnit spielt sie gegen ein Registermodell ab und vergleicht jedes Register mit dem Bootloader-Dump. `gs101_dsim.c` führt die Schritte aus, schaltet die PHY-Isolation über den PMU-Regmap (SMC), hängt sich als Encoder (`atomic_enable/disable`) in die DRM-Kette zwischen Panel-`prepare` und Panel-`enable` und rettet DSI-Hänger per komplettem Aus/An.

**Technik:** Linux 7.3-rc6 (`tensor-master` `e8f42849` + lokale Patches 0001–0008), DRM-Atomic, MIPI-DSI, Regmap/Syscon, pinctrl, KUnit (arm64/QEMU), pmbootstrap 3.12.0.

**Spec:** `docs/superpowers/specs/2026-10-13-pixel6-phase5b-dsim-dphy-design.md`

## Globale Vorgaben

Diese Werte gelten für jeden Task; sie stammen aus Spec und `CLAUDE.md`.

**Projektregeln:**
- **Pfade:** `R` = Wurzel des Pixel6-Repos auf dem ausführenden Rechner – Baurechner `~/Projekte/Pixel6`, Laptop x1 `~/Projekte/pixel6` (klein!). In jeder Shell zuerst setzen, z. B. `R=~/Projekte/pixel6`. Alle Befehle unten nutzen `$R`.
- Privat: **nichts upstream**, im pmaports-Klon nie `git push`. Kernel-Änderungen kommen als `local:`-Patches in pmaports (aktueller Zweig des Klons: Baurechner `local/x1-akku`, Laptop nach Task 0 `local/5b`); danach `patches/pmaports/` neu exportieren.
- Schreibende Gerätebefehle (`fastboot flash/erase`) nur nach ausdrücklicher Freigabe. `fastboot stage` und `fastboot boot` (RAM-Boot) schreiben nicht.
- Jeder Geräteversuch kommt ins `logbuch.md`. Nach jedem Task den Abschnitt „Status“ in `CLAUDE.md` aktualisieren. Das Pixel6-Repo nach jedem Task pushen.
- **Bauen:** in der tmux-Sitzung `pixel6-build` des ausführenden Rechners (Fenster 0, Bereich 0 = Befehle, Bereich 1 = `pmbootstrap log`, Anlage siehe Task 0), immer `pmbootstrap build --lax`, pmbootstrap außerhalb der Claude-Sandbox. Kernelbau: Baurechner ≈ 7 min, Laptop x1 ≈ 53 min – Wartezeit dem Nutzer vorher sagen und Zwischenstände melden.
- Interaktive Befehle (sudo auf dem Handy, Passwort) führt der Nutzer mit `! …` aus.
- **`/dev/mem` auf dem Handy:** niemals PMU (`0x1746xxxx`), SysMMU DPU (`0x1C10_0000`…) oder CMU_DISP (`0x1C20_0000`) lesen – das Gerät hängt. SYSREG_DISP (`0x1C22xxxx`) nur im Einzeltest von Task 1, genau ein Register.
- **PMU** nur über `regmap_update_bits` (SMC-RMW), nie lesen.

**Treiber-Konstanten (Spec 5b, Abschnitt 3):**
- Link: 1120 Mbit/s, 4 Datenlanes, Escape angefordert 20 MHz → Teiler **4** (17,5 MHz), `b_dphyctl` **0x1A9**
- PLL: P 2, M 0xB6, S 2, K 0x4AAB, Lock-Zeit 1000 (0x3E8), `WCLK_BUF_SFT` 3
- D-PHY-Timing 1120 Mbit/s: `clk_prepare` 44, `clk_zero` 18, `clk_post` 4, `clk_trail` 64, `hs_prepare` 44, `hs_zero` 7, `hs_trail` 57, `lpx` 33, `hs_exit` 6
- Bootloader-Werte statt CAL-Formel: UNDERRUN_CTRL **0x1DA7**, CMD_TE_CTRL0 **0x40**, CMD_TE_CTRL1 **0x2B343138**, INTMSK **0xFFFFE447**, CONFIG **0x04887CFF**, SLICE23 **0x00180018**
- PMU `GS101_PHY_CTRL_MIPI_DCPHY_M4M4` (0x3eb8), Bit 0 `ISO_BYPASS`: 1 = PHY an, 0 = isoliert
- SYSREG_DISP `0x1C221000`, Register `+0x8`: Bit 4 `SEL_RESET_DPHY0` (0 = Reset aus dem SYSREG), Bit 0 `M_RESETN_M0` (0 = Reset)
- **Zeiten:** Warteschritt in einem Ablauf ≤ 2 ms (Abtastung 10 µs); DSI-FIFO 80 ms (unverändert); Warten auf laufendes Bild beim Abschalten 100 ms; Rettung höchstens alle 10 s, höchstens 3 in Folge ohne Bild dazwischen
- Modulparameter: `gs101_drm.dsim_keep` (bool, 0644, Standard 0) neu; `gs101_drm.lp_cmds` bleibt
- Sprache: deutsche Kommentare und Meldungen; Dateikopf endet mit `Lokal für das Pixel 6, nicht für upstream.`

**Abnahme-Grenzwerte:** Display aus ≤ 243 mA im Akkubetrieb; glmark2 onscreen ≥ 488; KUnit vollständig grün.

## Review-Fokus

Fünf Eingaben bzw. Fehlerfälle, die die Spec impliziert, die aber kein Unit-Test abdeckt. Jeder Punkt hat einen Prüfschritt im genannten Task.

1. **Helligkeit ändern, während das Display aus- oder angeht.** Im Zustand `aus` muss `transfer()` sofort `-ENODEV` liefern, ohne Registerzugriff und ohne 80-ms-Hänger; der Wert bleibt erhalten. Geprüft mit Helligkeitsschleife plus Power-Taste in Task 4 (Schritt 12).
2. **Abschalten durch Phosh-Leerlauf statt Power-Taste.** Erwartet: derselbe Stopp, Wiederanschalten durch Berühren/Taste. Geprüft in Task 4 (Schritt 13).
3. **Neustart und Ausschalten bei Display aus** (PLL aus, PHY isoliert). Erwartet: Der Bootloader bringt beim Neustart das Bild wieder (Logo, pmOS mit Bild); Ausschalten klappt. Geprüft in Task 6 (Schritt 3).
4. **Rettung bei ausgeschaltetem Display** (DSI-Timeout im Panel-`disable` oder debugfs `recover`). Erwartet: Display bleibt aus, kein ungewolltes Einschalten. Geprüft in Task 5 (Schritt 11).
5. **debugfs lesen, während das Display schaltet** (`dsim`, `dsim-regs`). Erwartet: kein Hänger, im Zustand `aus` keine D-PHY-Lesezugriffe. Geprüft in Task 4 (Schritt 12, Leseschleife parallel).

---

## Dateistruktur

| Datei | Verantwortung | Task |
|---|---|---|
| `linux/drivers/gpu/drm/gs101/gs101_regs.h` | zusätzliche DSIM-, D-PHY-, PMU- und SYSREG-Register | 2 |
| `linux/drivers/gpu/drm/gs101/gs101_dsim_seq.{h,c}` (neu) | reine Abläufe Init/Stopp als Daten, Escape-Teiler, `b_dphyctl`, Timing-Zeile | 2 |
| `linux/drivers/gpu/drm/gs101/gs101_dsim_seq_test.c` (neu) | KUnit: Registermodell, Dump-Vergleich, Reihenfolge | 2 |
| `linux/drivers/gpu/drm/gs101/Makefile` | neue Objekte | 2 |
| `linux/drivers/gpu/drm/gs101/gs101_dsim.c` | Ressourcen (D-PHY, Bias, PMU, SYSREG, pinctrl), debugfs `dsim`/`dsim-regs` (3); Ausführen der Abläufe, Zustände, Encoder, `dsim_keep` (4); Rettung, `recover` (5) | 3, 4, 5 |
| `linux/drivers/gpu/drm/gs101/gs101_decon.c`, `gs101_drm.h` | `gs101_decon_quiesce()` (4), `gs101_decon_frames()` (5) | 4, 5 |
| `linux/drivers/gpu/drm/panel/panel-samsung-s6e3fc3.c` | Reset nach `enable` (4); Status-debugfs, Helligkeit 0 → 4, `powered`-Prüfung, Probe-Reihenfolge (5) | 4, 5 |
| `linux/arch/arm64/boot/dts/exynos/google/gs101.dtsi`, `gs101-oriole.dts` | `samsung,pmu-syscon`, TE-pinctrl, ggf. SYSREG-Knoten | 3 |
| `pmaports/device/testing/linux-postmarketos-gs101/{APKBUILD,0006–0008-*.patch}` | pkgrel 19/20/21, Patches | 3, 4, 5 |
| `logbuch.md`, `CLAUDE.md`, `docs/roadmap.md`, `.claude/skills/oriole-ui/SKILL.md`, `patches/pmaports/` | Doku | alle |

`linux/`, `linux-out/` und `linux-kunit/` sind im Pixel6-Repo ignoriert; der Kernel-Baum `linux/` hat ein eigenes lokales Git (Tag `gs101-basis`).

## Befehle, die mehrfach vorkommen

**KUnit (K):**
```bash
cd $R/linux && ./tools/testing/kunit/kunit.py run --arch=arm64 --make_options LLVM=1 \
	--build_dir=../linux-kunit --kunitconfig=drivers/gpu/drm/gs101 --jobs=$(nproc)
```
Scheitert QEMU mit `Failed to initialize io_uring: Cannot allocate memory` (memlock durch MCP-Prozesse erschöpft, Ledger 5a), denselben Befehl mit `--arch=um` statt `--arch=arm64` und ohne `--make_options LLVM=1` versuchen; geht auch das nicht, Logbuch-Eintrag und Nutzer fragen. Kein Task gilt mit rotem oder nicht gelaufenem KUnit als fertig.

**W=1-Build (W):**
```bash
cd $R/linux
make ARCH=arm64 LLVM=1 O=../linux-out olddefconfig >/dev/null
make ARCH=arm64 LLVM=1 O=../linux-out -j$(nproc) modules_prepare >/dev/null
make ARCH=arm64 LLVM=1 O=../linux-out -j$(nproc) W=1 drivers/gpu/drm/gs101/ drivers/gpu/drm/panel/panel-samsung-s6e3fc3.o 2>&1 | grep -E "warning|error"; echo "exit=${PIPESTATUS[0]}"
make ARCH=arm64 LLVM=1 O=../linux-out exynos/google/gs101-oriole.dtb 2>&1 | tail -3
```
Erwartet: keine `warning`/`error`-Zeile, `exit=0`, DTB gebaut.

**Registervergleich (RV):** vergleicht eine `dsim-regs`-Ausgabe mit dem Bootloader-Dump und zeigt nur abweichende Register.
```bash
awk 'NR == FNR { if ($1 == "DSIM0" || $1 == "DCPHY") d[$2] = $NF; next }
     ($2 in d) && d[$2] != $NF { printf "%-6s %s %s  Dump %s  jetzt %s\n", $1, $2, $3, d[$2], $NF }' \
    $R/docs/phase5/2026-10-13-regdump-2.txt "$DATEI"
```

## Gerätetest-Ablauf (G1–G9)

Gilt überall, wo ein Task „Gerätetest-Ablauf mit r<N>“ sagt. `<N>` ist die pkgrel des Kernelpakets. `S` ist das Scratchpad der ausführenden Sitzung (steht im Systemprompt), `P` der Kernel-Paketordner:
```bash
S=<Scratchpad dieser Sitzung>
P=$R/pmaports/device/testing/linux-postmarketos-gs101
```

- **G1 Export:** `$R/scripts/export-gs101-display.sh` (vorher im Kernel-Baum committen – das Skript exportiert `git diff gs101-basis HEAD`). Prüfen, dass `0006`–`0008` geschrieben wurden.
- **G2 Prüfsummen** (außerhalb der Sandbox): `cd $R/pmaports && pmbootstrap checksum linux-postmarketos-gs101`
- **G3 Bauen:**
  ```bash
  tmux send-keys -t pixel6-build:0.0 "cd $R/pmaports && pmbootstrap build --lax linux-postmarketos-gs101" Enter
  ```
  Dem Nutzer sagen, dass der Fortschritt im Log-Bereich zu sehen ist. Fertig, wenn `~/.local/var/pmbootstrap/packages/edge/aarch64/linux-postmarketos-gs101-7.3-r<N>.apk` existiert und `tmux capture-pane -p -t pixel6-build:0.0 | tail -3` wieder einen Prompt zeigt. Zwischendurch von sich aus Stand melden. Bricht der Build ab: Fehler aus `pmbootstrap log` lesen, im Kernel-Baum beheben, ab G1 wiederholen.
- **G4 Kopieren:** `scp ~/.local/var/pmbootstrap/packages/edge/aarch64/linux-postmarketos-gs101-7.3-r<N>.apk user@172.16.42.1:/tmp/`
- **G5 Installieren** (Nutzer):
  ```
  ! ssh -t user@172.16.42.1 'sudo apk add --no-network --allow-untrusted /tmp/linux-postmarketos-gs101-7.3-r<N>.apk'
  ```
  Hängt apk an „Unable to lock database“: `ssh user@172.16.42.1 'pkill gnome-software'`, Nutzer `sudo pkill -f "[a]pk-polkit-server"`.
- **G6 Images holen:**
  ```bash
  mkdir -p $S/r<N>
  scp user@172.16.42.1:/boot/boot.img user@172.16.42.1:/boot/vendor_boot.img $S/r<N>/
  ssh user@172.16.42.1 'sha256sum /boot/boot.img /boot/vendor_boot.img'; sha256sum $S/r<N>/*.img
  ```
  Prüfsummen müssen übereinstimmen; bei USB-Aussetzern Datei einzeln mit `timeout 120 scp …` wiederholen.
- **G7 RAM-Boot:** Nutzer `! ssh -t user@172.16.42.1 sudo systemctl reboot --reboot-argument=bootloader`; dann `fastboot devices` (Seriennummer `SERIENNUMMER`), dann `fastboot stage $S/r<N>/vendor_boot.img && fastboot boot $S/r<N>/boot.img`.
- **G8 Verbinden:** Nutzer entsperrt und wählt USB-Modus „Developer“ (Skill `oriole-ssh`). `ssh user@172.16.42.1 'uname -v'` → `#<N+1>-postmarketOS`.
- **G9 Logbuch:** Eintrag `## 2026-10-13 HH:MM – Phase 5b: <Task>` mit Befehl, Ergebnis und Stand („r<N> RAM-gebootet, geflasht ist r18“).

Hinweis: Ein Neustart nach einem RAM-Boot startet wieder den geflashten Kernel (r18).

**Paketschritt (PK) für r<N>:** In `$P/APKBUILD` `pkgrel=<N-1>` → `pkgrel=<N>`. Dann G1, G2, G3. Danach:
```bash
cd $R/pmaports && git add -A device/testing/linux-postmarketos-gs101 && git commit -q -m "local: linux-postmarketos-gs101: <Inhalt>, pkgrel <N>"
cd $R && find patches/pmaports -name "*.patch" -delete && git -C pmaports format-patch -q origin/main..HEAD -o "$PWD/patches/pmaports/"
ls patches/pmaports | wc -l
```

---

### Task 0: Rechner vorbereiten (nur auf einem Rechner ohne Kernel-Arbeitsbaum, z. B. Laptop x1)

Auf dem Baurechner `baurechner` ist alles vorhanden – dort diesen Task überspringen. Kein Code, keine Gerätebefehle.

**Dateien:** keine im Repo (nur `linux/`, `linux-out/`, `linux-kunit/`, `pmaports/`, alle ignoriert)

- [ ] **Schritt 1: Repo aktualisieren**

```bash
R=~/Projekte/pixel6        # Laptop x1; auf anderen Rechnern anpassen
git -C $R pull --ff-only && git -C $R log --oneline -1
```
Erwartet: oberster Commit ist dieser Plan oder neuer.

- [ ] **Schritt 2: pmaports, Kernel-Arbeitsbaum, Build-Ordner, tmux**

`docs/laptop-setup.md` Schritte 4b, 7 und 8 ausführen (pmaports auf den Patchstand bringen, `linux/` aus Tarball + Patches 0001–0008 anlegen, `linux-out/` und `linux-kunit/`, tmux-Sitzung `pixel6-build`).
Erwartet:
- `git -C $R/pmaports log --oneline ec98dddc8d..HEAD | wc -l` = `ls $R/patches/pmaports | wc -l` (32)
- Export-Gegenprobe in Schritt 7: `git -C $R/pmaports status --short device/testing/linux-postmarketos-gs101` zeigt nichts – `linux/` entspricht genau den Patches 0006–0008 (Stand r18)
- KUnit (K): 13/13 bestanden
- `tmux ls` zeigt `pixel6-build`

- [ ] **Schritt 3: USB-Netz und SSH**

Skill `oriole-ssh` (Laptop: kein Virenscanner, eigener Schnittstellenname). `ssh user@172.16.42.1 'uname -v'` → `#19-postmarketOS` (r18 geflasht).

---

### Task 1: SYSREG_DISP-Einzeltest (Spec 4.7, Abnahme 0)

Klärt, ob der D-PHY-Reset im SYSREG_DISP benutzbar ist. Ergebnis entscheidet Task 3, Schritt 6. Kein Code.

**Dateien:**
- Ändern: `logbuch.md`, `CLAUDE.md`

- [ ] **Schritt 1: Gerät prüfen**

Ausführen: `ssh user@172.16.42.1 'uname -v; cat /sys/class/power_supply/max170xx_battery/capacity; command -v devmem2'`
Erwartet: `#19-postmarketOS` (r18 geflasht), Akku ≥ 30 %, Pfad zu `devmem2`. Fehlt `devmem2`: Nutzer `! ssh -t user@172.16.42.1 'sudo apk add devmem2'` (braucht kein Netz, wenn im lokalen Repo; sonst Nutzer fragen).

- [ ] **Schritt 2: Versuch vorher ins Logbuch, sichern**

Eintrag in `logbuch.md`:
```markdown
## 2026-10-13 HH:MM – Phase 5b: SYSREG_DISP-Einzeltest
- **Vorhaben:** genau ein 32-Bit-Lesezugriff auf `0x1C221008` (DISP_DPU_MIPI_PHY_CON) mit `devmem2`, r18. Android liest/schreibt das Register aus EL1 (`dsim_reg_init`), wir noch nie. Nachbar CMU_DISP (0x1C200000) hat beim Lesen das Gerät aufgehängt.
- **Bei Hänger:** Power-Taste lang halten (bis zum Neustart), r18 startet aus dem Flash.
```
```bash
cd $R && git add logbuch.md && git commit -q -m "Phase 5b: Logbuch – SYSREG_DISP-Einzeltest angekündigt" && git push -q
ssh user@172.16.42.1 sync
```

- [ ] **Schritt 3: Einzeltest** (Nutzer)

Dem Nutzer vorher sagen: Das Gerät kann hängen; dann Power-Taste lang halten. Dann:
```
! ssh -t user@172.16.42.1 'sudo devmem2 0x1C221008 w'
```
- **Fall A – Wert erscheint** (`Value at address 0x1C221008 …: 0x…`): Wert notieren. Bit 0 (`M_RESETN_M0`) muss 1 sein (Bild läuft), Bit 4 (`SEL_RESET_DPHY0`) notieren. Ist Bit 0 = 0, abbrechen und dem Nutzer melden (Widerspruch zur Annahme, Ruling nötig).
- **Fall B – Gerät hängt** (keine Ausgabe, SSH weg, Ping weg nach 30 s): Nutzer macht den Hard-Reset, entsperrt, wählt „Developer“. Prüfen: `ssh user@172.16.42.1 'uname -v'`.

- [ ] **Schritt 4: Ergebnis dokumentieren**

Logbuch-Eintrag ergänzen (`- **Ergebnis:** …`, Fall A mit Wert und Bitdeutung, Fall B mit Hänger). In `CLAUDE.md` unter „Fakten“ beim Eintrag `/dev/mem auf gs101` ergänzen: Fall A „SYSREG_DISP 0x1C221008 lesbar (Wert 0x…)“, Fall B „SYSREG_DISP 0x1C221008 hängt ebenfalls“. Status-Zeile 5b: „Task 1 erledigt: SYSREG ja/nein“.
```bash
cd $R && git add logbuch.md CLAUDE.md && git commit -q -m "Phase 5b: SYSREG_DISP-Einzeltest – <lesbar 0x…|hängt>" && git push -q
```

---

### Task 2: Abläufe als Daten, KUnit gegen den Bootloader-Dump

**Dateien:**
- Ändern: `linux/drivers/gpu/drm/gs101/gs101_regs.h` (vor `#endif` anhängen)
- Erstellen: `linux/drivers/gpu/drm/gs101/gs101_dsim_seq.h`, `gs101_dsim_seq.c`, `gs101_dsim_seq_test.c`
- Ändern: `linux/drivers/gpu/drm/gs101/Makefile`

**Interfaces:**
- Erzeugt (für Task 3–5):
  - `enum gs101_seq_region { GS101_RG_DSIM, GS101_RG_DPHY, GS101_RG_BIAS, GS101_RG_SYSREG, GS101_RG_COUNT }`
  - `enum gs101_seq_kind { GS101_OP_WRITE, GS101_OP_RMW, GS101_OP_POLL }`
  - `struct gs101_seq_op { u8 region; u8 kind; u16 off; u32 mask; u32 val; }`
  - `#define GS101_SEQ_MAX_OPS 160`, `#define GS101_SEQ_POLL_US 2000`
  - `int gs101_dsim_init_seq(bool sysreg, struct gs101_seq_op *ops, size_t max)` → Anzahl Schritte oder `-E2BIG`/`-EINVAL`
  - `int gs101_dsim_stop_seq(bool sysreg, struct gs101_seq_op *ops, size_t max)` → dito
  - `u32 gs101_dsim_esc_div(u32 hs_mbps, u32 esc_mhz)`, `int gs101_dphy_b_dphyctl(u32 esc_mhz)`, `int gs101_dphy_timing(u32 hs_mbps, struct gs101_dphy_timing *t)`
  - Register-Makros in `gs101_regs.h` (unten)

- [ ] **Schritt 1: Register in `gs101_regs.h` ergänzen**

Vor der Zeile `#endif` einfügen:
```c
/*
 * Phase 5b: zusätzlich für Init und Stopp von DSIM0 und D-PHY
 * (cal_9845/regs-dsim.h, dsim_reg.c). Feldnamen mit DSIM_CFG_ statt
 * CONFIG_, damit sie nicht wie Kconfig-Symbole aussehen.
 */
#define DSIM_SWRST			0x0004
#define  SWRST_RESET			BIT(0)
#define DSIM_DPHY_STATUS		0x001C
#define  DPHY_STATUS_STOPSTATE_CLK	BIT(8)
#define DSIM_CLK_CTRL			0x0020
#define  CLK_CTRL_CLOCK_SEL		BIT(26)	/* 1 = Wort-Takt, 0 = OSC */
#define  CLK_CTRL_NONCONT_CLOCK_LANE	BIT(25)
#define  CLK_CTRL_TX_REQUEST_HSCLK	BIT(20)
#define  CLK_CTRL_WORDCLK_EN		BIT(17)
#define  CLK_CTRL_ESCCLK_EN		BIT(16)
#define  CLK_CTRL_LANE_ESCCLK_EN	GENMASK(12, 8)
#define  CLK_CTRL_ESC_PRESCALER		GENMASK(7, 0)
#define DSIM_DESKEW_CTRL		0x0024
#define  DESKEW_CTRL_HW_EN		BIT(15)
#define DSIM_TIMEOUT			0x0028
#define  ESCMODE_STOP_STATE_CNT		GENMASK(31, 21)
#define DSIM_NUM_OF_TRANSFER		0x0030
#define DSIM_UNDERRUN_CTRL		0x0034
#define DSIM_THRESHOLD			0x0038
#define DSIM_RESOL			0x003C
#define DSIM_CONFIG			0x004C
#define  DSIM_CFG_BURST_MODE		BIT(26)	/* nur Video-Mode */
#define  DSIM_CFG_HSE_DISABLE		BIT(23)	/* nur Video-Mode */
#define  DSIM_CFG_CPRS_EN		BIT(19)
#define  DSIM_CFG_VIDEO_MODE		BIT(18)
#define  DSIM_CFG_VC_ID			GENMASK(16, 15)
#define  DSIM_CFG_PIXEL_FORMAT		GENMASK(14, 9)
#define  DSIM_CFG_PER_FRAME_READ_EN	BIT(8)
#define  DSIM_CFG_EOTP_EN		BIT(7)
#define  DSIM_CFG_NUM_OF_DATA_LANE	GENMASK(6, 5)
#define  DSIM_CFG_LANES_EN		GENMASK(4, 0)	/* Bit 0 = Taktlane */
#define  INTSRC_PLL_STABLE		BIT(31)
#define DSIM_INTMSK			0x0054
#define DSIM_SFR_CTRL			0x0064
#define  SFR_CTRL_SHADOW_REG_READ_EN	BIT(1)
#define  SFR_CTRL_SHADOW_EN		BIT(0)
#define DSIM_CPRS_CTRL			0x0074
#define  CPRS_CTRL_MULTI_SLICE		BIT(3)
#define  CPRS_CTRL_NUM_SLICE		GENMASK(2, 0)
#define DSIM_SLICE01			0x0078
#define DSIM_SLICE23			0x007C
#define DSIM_CMD_CONFIG			0x0080
#define  CMD_CONFIG_PKT_GO_EN		BIT(16)
#define DSIM_CMD_TE_CTRL0		0x0084
#define DSIM_CMD_TE_CTRL1		0x0088
#define DSIM_REGS_END			0x011C	/* letztes Register im Regdump */

/* D-PHY von DSIM0 („dphy“, 0x1C2E0100) und Bias („dphy-bias“, 0x1C2E0000) */
#define DPHY_BIAS_CON(n)		(0x0000 + 4 * (n))
#define DPHY_PLL_CON(n)			(0x0000 + 4 * (n))
#define  PLL_CON0_PLL_EN		BIT(12)
#define  PLL_CON0_PMS_S			GENMASK(10, 8)
#define  PLL_CON0_PMS_P			GENMASK(5, 0)
#define  PLL_CON2_PMS_M			GENMASK(9, 0)
#define  PLL_CON6_WCLK_BUF_SFT		GENMASK(11, 8)
#define DPHY_PLL_STAT0			0x0040
#define  PLL_STAT0_LOCK			BIT(0)
#define DPHY_MC_GNR_CON0		0x0200
#define DPHY_MC_GNR_CON1		0x0204
#define  GNR_CON0_PHY_READY		BIT(1)
#define  GNR_CON0_PHY_ENABLE		BIT(0)
#define DPHY_MC_ANA_CON(n)		(0x0208 + 4 * (n))
#define DPHY_MC_TIME_CON(n)		(0x0230 + 4 * (n))
#define DPHY_MC_DESKEW_CON0		0x0250
#define DPHY_MD_GNR_CON0(l)		(0x0300 + 0x100 * (l))
#define DPHY_MD_GNR_CON1(l)		(0x0304 + 0x100 * (l))
#define DPHY_MD_ANA_CON(l, n)		(0x0308 + 0x100 * (l) + 4 * (n))
#define DPHY_MD_TIME_CON(l, n)		(0x0330 + 0x100 * (l) + 4 * (n))
#define  TIME_CON0_HSTX_CLK_SEL		BIT(12)
#define  TIME_CON0_TLPX(x)		((x) << 4)
#define  TIME_CON1_ZERO(x)		((x) << 8)	/* TCLK_ZERO bzw. THS_ZERO */
#define  TIME_CON2_THS_EXIT(x)		((x) << 8)
#define  TIME_CON3_TTA_GET(x)		((x) << 4)
#define DPHY_LANES			4
#define DPHY_REGS_SIZE			0x0700
#define DPHY_BIAS_SIZE			0x0100

/* PMU GS101_PHY_CTRL_MIPI_DCPHY_M4M4 (Android phy-exynos-mipi.c) */
#define MIPI_PHY_ISO_BYPASS		BIT(0)	/* 1 = PHY an, 0 = isoliert */

/* SYSREG_DISP (0x1C221000), DISP_DPU_MIPI_PHY_CON */
#define SYSREG_DISP_MIPI_PHY_CON	0x0008
#define  MIPI_PHY_CON_SEL_RESET_DPHY0	BIT(4)	/* 0 = Reset kommt aus dem SYSREG */
#define  MIPI_PHY_CON_M_RESETN_M0	BIT(0)	/* 0 = D-PHY von DSIM0 im Reset */
#define SYSREG_DISP_SIZE		0x0010
```

- [ ] **Schritt 2: Header `gs101_dsim_seq.h` schreiben**

```c
/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Init- und Stoppablauf von DSIM0 + D-PHY als Daten (Phase 5b), nach
 * Android cal_9845/dsim_reg.c (dsim_reg_init, dsim_reg_start,
 * dsim_reg_stop). Rein, ohne Hardwarezugriff: gs101_dsim.c führt die
 * Schritte aus, KUnit (gs101_dsim_seq_test.c) spielt sie gegen ein
 * Registermodell ab und vergleicht mit dem Bootloader-Dump.
 *
 * Lokal für das Pixel 6, nicht für upstream.
 */
#ifndef __GS101_DSIM_SEQ_H__
#define __GS101_DSIM_SEQ_H__

#include <linux/types.h>

enum gs101_seq_region {
	GS101_RG_DSIM,		/* „dsi“, 0x1C2C0000 */
	GS101_RG_DPHY,		/* „dphy“, 0x1C2E0100 */
	GS101_RG_BIAS,		/* „dphy-bias“, 0x1C2E0000 */
	GS101_RG_SYSREG,	/* SYSREG_DISP (Regmap), nur RMW, optional */
	GS101_RG_COUNT,
};

enum gs101_seq_kind {
	GS101_OP_WRITE,		/* reg = val */
	GS101_OP_RMW,		/* reg = (reg & ~mask) | (val & mask) */
	GS101_OP_POLL,		/* warten, bis (reg & mask) == val */
};

struct gs101_seq_op {
	u8 region;		/* enum gs101_seq_region */
	u8 kind;		/* enum gs101_seq_kind */
	u16 off;
	u32 mask;
	u32 val;
};

/* Link des S6E3FC3: 1080×2400 bei 60 Hz, 4 Lanes, DSC 2 × 540 Pixel */
#define GS101_DSI_HS_MBPS	1120
#define GS101_DSI_ESC_MHZ	20	/* angefordert; wirksam 17,5 MHz (Teiler 4) */
#define GS101_SEQ_POLL_US	2000	/* wie die CAL: höchstens 2 ms je Warteschritt */
#define GS101_SEQ_MAX_OPS	160

struct gs101_dphy_timing {
	u8 clk_prepare;
	u8 clk_zero;
	u8 clk_post;
	u8 clk_trail;
	u8 hs_prepare;
	u8 hs_zero;
	u8 hs_trail;
	u8 lpx;
	u8 hs_exit;
};

u32 gs101_dsim_esc_div(u32 hs_mbps, u32 esc_mhz);
int gs101_dphy_b_dphyctl(u32 esc_mhz);
int gs101_dphy_timing(u32 hs_mbps, struct gs101_dphy_timing *t);
int gs101_dsim_init_seq(bool sysreg, struct gs101_seq_op *ops, size_t max);
int gs101_dsim_stop_seq(bool sysreg, struct gs101_seq_op *ops, size_t max);

#endif
```

- [ ] **Schritt 3: Den fehlschlagenden Test `gs101_dsim_seq_test.c` schreiben**

```c
// SPDX-License-Identifier: GPL-2.0-only
/*
 * KUnit-Tests der DSIM/D-PHY-Abläufe (gs101_dsim_seq.c). Die Abläufe laufen
 * gegen ein einfaches Registermodell (PLL-Lock, Lane-Bereit, Stop-Zustand
 * der Taktlane und Software-Reset nachgebildet). Danach muss jedes
 * Konfigurationsregister dem Bootloader-Dump entsprechen (Pixel6-Repo,
 * docs/phase5/2026-10-13-regdump-2.txt, Spec 5b Abschnitt 3).
 *
 * Lokal für das Pixel 6, nicht für upstream.
 */
#include <kunit/test.h>
#include <linux/errno.h>
#include <linux/string.h>

#include "gs101_dsim_seq.h"
#include "gs101_regs.h"

static const u32 gs101_rg_size[GS101_RG_COUNT] = {
	[GS101_RG_DSIM] = 0x300,
	[GS101_RG_DPHY] = DPHY_REGS_SIZE,
	[GS101_RG_BIAS] = DPHY_BIAS_SIZE,
	[GS101_RG_SYSREG] = SYSREG_DISP_SIZE,
};

struct gs101_model {
	u32 rg[GS101_RG_COUNT][DPHY_REGS_SIZE / 4];
};

/* Lane meldet „bereit“, wenn sie an ist und die PLL läuft */
static void model_ready(u32 *gnr, bool pll)
{
	if ((*gnr & GNR_CON0_PHY_ENABLE) && pll)
		*gnr |= GNR_CON0_PHY_READY;
	else
		*gnr &= ~GNR_CON0_PHY_READY;
}

/* Hardware-Antworten, auf die die Abläufe warten */
static void model_hw(struct gs101_model *m)
{
	u32 *dsim = m->rg[GS101_RG_DSIM], *dphy = m->rg[GS101_RG_DPHY];
	u32 con0 = dphy[DPHY_PLL_CON(0) / 4];
	bool lock = (con0 & PLL_CON0_PLL_EN) && (con0 & PLL_CON0_PMS_P) &&
		    (dphy[DPHY_PLL_CON(2) / 4] & PLL_CON2_PMS_M);
	unsigned int l;

	if (lock)
		dphy[DPHY_PLL_STAT0 / 4] |= PLL_STAT0_LOCK;
	else
		dphy[DPHY_PLL_STAT0 / 4] &= ~PLL_STAT0_LOCK;
	model_ready(&dphy[DPHY_MC_GNR_CON0 / 4], lock);
	for (l = 0; l < DPHY_LANES; l++)
		model_ready(&dphy[DPHY_MD_GNR_CON0(l) / 4], lock);
	if (dsim[DSIM_CLK_CTRL / 4] & CLK_CTRL_TX_REQUEST_HSCLK)
		dsim[DSIM_DPHY_STATUS / 4] &= ~DPHY_STATUS_STOPSTATE_CLK;
	else
		dsim[DSIM_DPHY_STATUS / 4] |= DPHY_STATUS_STOPSTATE_CLK;
}

static void model_run(struct kunit *test, struct gs101_model *m,
		      const struct gs101_seq_op *ops, int n)
{
	int i;

	KUNIT_ASSERT_GT(test, n, 0);
	for (i = 0; i < n; i++) {
		const struct gs101_seq_op *op = &ops[i];
		u32 *r;

		KUNIT_ASSERT_LT_MSG(test, op->region, GS101_RG_COUNT, "Schritt %d", i);
		KUNIT_ASSERT_LT_MSG(test, op->off, gs101_rg_size[op->region], "Schritt %d", i);
		KUNIT_ASSERT_EQ_MSG(test, op->off % 4, 0, "Schritt %d", i);
		if (op->region == GS101_RG_SYSREG)
			KUNIT_EXPECT_EQ_MSG(test, op->kind, GS101_OP_RMW,
					    "Schritt %d: SYSREG nur per regmap_update_bits", i);
		r = &m->rg[op->region][op->off / 4];
		switch (op->kind) {
		case GS101_OP_WRITE:
			*r = op->val;
			break;
		case GS101_OP_RMW:
			*r = (*r & ~op->mask) | (op->val & op->mask);
			break;
		case GS101_OP_POLL:
			KUNIT_EXPECT_EQ_MSG(test, *r & op->mask, op->val,
					    "Schritt %d wartet vergeblich (Bereich %u +0x%03x)",
					    i, op->region, op->off);
			break;
		default:
			KUNIT_FAIL(test, "Schritt %d: unbekannte Art %u", i, op->kind);
		}
		/* Software-Reset: DSIM-Register auf Reset-Werte (Modell: 0) */
		if (op->region == GS101_RG_DSIM && op->off == DSIM_SWRST &&
		    op->kind == GS101_OP_WRITE && (op->val & SWRST_RESET))
			memset(m->rg[GS101_RG_DSIM], 0, sizeof(m->rg[GS101_RG_DSIM]));
		model_hw(m);
	}
}

struct gs101_dump_val {
	u8 region;
	u16 off;
	u32 val;
};

/* regdump-2.txt; D-PHY-Offsets relativ zu 0x1C2E0100, Bias zu 0x1C2E0000 */
static const struct gs101_dump_val gs101_dump[] = {
	{ GS101_RG_DSIM, 0x020, 0x06131F04 },	/* CLK_CTRL */
	{ GS101_RG_DSIM, 0x024, 0x00000000 },	/* DESKEW_CTRL */
	{ GS101_RG_DSIM, 0x028, 0x00FFFFFF },	/* TIMEOUT */
	{ GS101_RG_DSIM, 0x02C, 0x01400000 },	/* ESCMODE */
	{ GS101_RG_DSIM, 0x030, 0x00000960 },	/* NUM_OF_TRANSFER */
	{ GS101_RG_DSIM, 0x034, 0x00001DA7 },	/* UNDERRUN_CTRL */
	{ GS101_RG_DSIM, 0x038, 0x00000168 },	/* THRESHOLD */
	{ GS101_RG_DSIM, 0x03C, 0x09600168 },	/* RESOL */
	{ GS101_RG_DSIM, 0x04C, 0x04887CFF },	/* CONFIG */
	{ GS101_RG_DSIM, 0x054, 0xFFFFE447 },	/* INTMSK */
	{ GS101_RG_DSIM, 0x064, 0x00000003 },	/* SFR_CTRL */
	{ GS101_RG_DSIM, 0x074, 0x0000000A },	/* CPRS_CTRL */
	{ GS101_RG_DSIM, 0x078, 0x021C021C },	/* SLICE01 */
	{ GS101_RG_DSIM, 0x07C, 0x00180018 },	/* SLICE23 */
	{ GS101_RG_DSIM, 0x080, 0x00000000 },	/* CMD_CONFIG */
	{ GS101_RG_DSIM, 0x084, 0x00000040 },	/* CMD_TE_CTRL0 */
	{ GS101_RG_DSIM, 0x088, 0x2B343138 },	/* CMD_TE_CTRL1 */
	{ GS101_RG_BIAS, 0x000, 0x00000010 },	/* BIAS_CON0–4 */
	{ GS101_RG_BIAS, 0x004, 0x00000110 },
	{ GS101_RG_BIAS, 0x008, 0x00003223 },
	{ GS101_RG_BIAS, 0x00C, 0x00000000 },
	{ GS101_RG_BIAS, 0x010, 0x00000000 },
	{ GS101_RG_DPHY, 0x000, 0x00001202 },	/* PLL_CON0–8 */
	{ GS101_RG_DPHY, 0x004, 0x00004AAB },
	{ GS101_RG_DPHY, 0x008, 0x000000B6 },
	{ GS101_RG_DPHY, 0x00C, 0x00000000 },
	{ GS101_RG_DPHY, 0x010, 0x00000000 },
	{ GS101_RG_DPHY, 0x014, 0x00000500 },
	{ GS101_RG_DPHY, 0x018, 0x0000038E },
	{ GS101_RG_DPHY, 0x01C, 0x000003E8 },
	{ GS101_RG_DPHY, 0x020, 0x00000A28 },
	{ GS101_RG_DPHY, 0x040, 0x00000001 },	/* PLL_STAT0 (Lock) */
	{ GS101_RG_DPHY, 0x200, 0x00000003 },	/* MC_GNR_CON0 (an + bereit) */
	{ GS101_RG_DPHY, 0x204, 0x00001450 },	/* MC_GNR_CON1 */
	{ GS101_RG_DPHY, 0x208, 0x00007033 },	/* MC_ANA_CON0/1 */
	{ GS101_RG_DPHY, 0x20C, 0x00000000 },
	{ GS101_RG_DPHY, 0x230, 0x00001210 },	/* MC_TIME_CON0–4 */
	{ GS101_RG_DPHY, 0x234, 0x0000122C },
	{ GS101_RG_DPHY, 0x238, 0x00000640 },
	{ GS101_RG_DPHY, 0x23C, 0x00000004 },
	{ GS101_RG_DPHY, 0x240, 0x000001A9 },
	{ GS101_RG_DPHY, 0x250, 0x00000000 },	/* MC_DESKEW_CON0 */
};

/* Datenlane 0; die Lanes 1–3 liegen je 0x100 weiter (Dump 0x1C2E0400 …0700) */
static const struct { u16 off; u32 val; } gs101_dump_md[] = {
	{ 0x300, 0x00000003 }, { 0x304, 0x00001450 },
	{ 0x308, 0x00007033 }, { 0x30C, 0x00000000 },
	{ 0x310, 0x00000000 }, { 0x314, 0x00000000 },
	{ 0x330, 0x00001210 }, { 0x334, 0x0000072C },
	{ 0x338, 0x00000639 }, { 0x33C, 0x00000030 },
	{ 0x340, 0x000001A9 },
};

static void expect_dump(struct kunit *test, const struct gs101_model *m)
{
	unsigned int i, l;

	for (i = 0; i < ARRAY_SIZE(gs101_dump); i++)
		KUNIT_EXPECT_EQ_MSG(test,
			m->rg[gs101_dump[i].region][gs101_dump[i].off / 4],
			gs101_dump[i].val, "Bereich %u +0x%03x",
			gs101_dump[i].region, gs101_dump[i].off);
	for (l = 0; l < DPHY_LANES; l++)
		for (i = 0; i < ARRAY_SIZE(gs101_dump_md); i++)
			KUNIT_EXPECT_EQ_MSG(test,
				m->rg[GS101_RG_DPHY][(gs101_dump_md[i].off + 0x100 * l) / 4],
				gs101_dump_md[i].val, "Datenlane %u +0x%03x",
				l, gs101_dump_md[i].off);
}

static struct gs101_model *model_new(struct kunit *test)
{
	struct gs101_model *m = kunit_kzalloc(test, sizeof(*m), GFP_KERNEL);

	KUNIT_ASSERT_NOT_NULL(test, m);
	return m;
}

static int seq_build(struct kunit *test, bool init, bool sysreg,
		     struct gs101_seq_op **ops)
{
	int n;

	*ops = kunit_kcalloc(test, GS101_SEQ_MAX_OPS, sizeof(**ops), GFP_KERNEL);
	KUNIT_ASSERT_NOT_NULL(test, *ops);
	n = init ? gs101_dsim_init_seq(sysreg, *ops, GS101_SEQ_MAX_OPS) :
		   gs101_dsim_stop_seq(sysreg, *ops, GS101_SEQ_MAX_OPS);
	KUNIT_ASSERT_GT(test, n, 0);
	return n;
}

/* erster Schritt mit Bereich/Art/Offset, dessen Maske @mask abdeckt und unter @mask @val schreibt bzw. erwartet */
static int find_op(const struct gs101_seq_op *ops, int n, u8 rg, u8 kind,
		   u16 off, u32 mask, u32 val)
{
	int i;

	for (i = 0; i < n; i++)
		if (ops[i].region == rg && ops[i].kind == kind &&
		    ops[i].off == off && (ops[i].mask & mask) == mask &&
		    (ops[i].val & mask) == (val & mask))
			return i;
	return -1;
}

static void gs101_test_esc(struct kunit *test)
{
	/* Wort-Takt 70 MHz: Teiler 3 ergäbe 23 MHz > 20 → 4 (17,5 MHz) */
	KUNIT_EXPECT_EQ(test, gs101_dsim_esc_div(1120, 20), 4U);
	KUNIT_EXPECT_EQ(test, gs101_dsim_esc_div(1120, 0), 0U);
	/* Wort-Takt unter dem Wunsch: Teiler 1 statt Division durch 0 */
	KUNIT_EXPECT_EQ(test, gs101_dsim_esc_div(160, 20), 1U);
	KUNIT_EXPECT_EQ(test, gs101_dphy_b_dphyctl(17), 0x1A9);	/* Dump MC_TIME_CON4 */
	KUNIT_EXPECT_EQ(test, gs101_dphy_b_dphyctl(7), 0x0AF);
	KUNIT_EXPECT_EQ(test, gs101_dphy_b_dphyctl(20), 0x1F4);
	KUNIT_EXPECT_EQ(test, gs101_dphy_b_dphyctl(6), -EINVAL);
	KUNIT_EXPECT_EQ(test, gs101_dphy_b_dphyctl(21), -EINVAL);
}

static void gs101_test_dphy_timing(struct kunit *test)
{
	struct gs101_dphy_timing t;

	KUNIT_ASSERT_EQ(test, gs101_dphy_timing(1120, &t), 0);
	KUNIT_EXPECT_EQ(test, t.clk_prepare, 44);
	KUNIT_EXPECT_EQ(test, t.clk_zero, 18);
	KUNIT_EXPECT_EQ(test, t.clk_post, 4);
	KUNIT_EXPECT_EQ(test, t.clk_trail, 64);
	KUNIT_EXPECT_EQ(test, t.hs_prepare, 44);
	KUNIT_EXPECT_EQ(test, t.hs_zero, 7);
	KUNIT_EXPECT_EQ(test, t.hs_trail, 57);
	KUNIT_EXPECT_EQ(test, t.lpx, 33);
	KUNIT_EXPECT_EQ(test, t.hs_exit, 6);
	/* nur die eine benutzte Zeile ist hinterlegt */
	KUNIT_EXPECT_EQ(test, gs101_dphy_timing(1100, &t), -EINVAL);
}

/* Init ohne SYSREG vom Reset-Zustand: jedes Register wie im Dump */
static void gs101_test_init_dump(struct kunit *test)
{
	struct gs101_model *m = model_new(test);
	struct gs101_seq_op *ops;
	int n = seq_build(test, true, false, &ops), i;

	for (i = 0; i < n; i++)
		KUNIT_EXPECT_NE_MSG(test, ops[i].region, GS101_RG_SYSREG,
				    "Schritt %d nutzt SYSREG ohne SYSREG", i);
	model_run(test, m, ops, n);
	expect_dump(test, m);
}

/* mit SYSREG: Reset vor „PLL an“ gesetzt, erst nach „Lanes bereit“ gelöst */
static void gs101_test_init_sysreg(struct kunit *test)
{
	struct gs101_model *m = model_new(test);
	struct gs101_seq_op *ops;
	int n = seq_build(test, true, true, &ops);
	int i_rst, i_pll, i_ready, i_rel;

	model_run(test, m, ops, n);
	expect_dump(test, m);
	KUNIT_EXPECT_EQ(test, m->rg[GS101_RG_SYSREG][SYSREG_DISP_MIPI_PHY_CON / 4],
			(u32)MIPI_PHY_CON_M_RESETN_M0);
	i_rst = find_op(ops, n, GS101_RG_SYSREG, GS101_OP_RMW, SYSREG_DISP_MIPI_PHY_CON,
			MIPI_PHY_CON_M_RESETN_M0, 0);
	i_pll = find_op(ops, n, GS101_RG_DPHY, GS101_OP_RMW, DPHY_PLL_CON(0),
			PLL_CON0_PLL_EN, PLL_CON0_PLL_EN);
	i_ready = find_op(ops, n, GS101_RG_DPHY, GS101_OP_POLL,
			  DPHY_MD_GNR_CON0(DPHY_LANES - 1), GNR_CON0_PHY_READY,
			  GNR_CON0_PHY_READY);
	i_rel = find_op(ops, n, GS101_RG_SYSREG, GS101_OP_RMW, SYSREG_DISP_MIPI_PHY_CON,
			MIPI_PHY_CON_M_RESETN_M0, MIPI_PHY_CON_M_RESETN_M0);
	KUNIT_EXPECT_GE(test, i_rst, 0);
	KUNIT_EXPECT_GT(test, i_pll, i_rst);
	KUNIT_EXPECT_GT(test, i_ready, i_pll);
	KUNIT_EXPECT_GT(test, i_rel, i_ready);
}

/* Reihenfolge wie dsim_reg_init/dsim_reg_set_config/dsim_reg_start */
static void gs101_test_init_order(struct kunit *test)
{
	struct gs101_seq_op *ops;
	int n = seq_build(test, true, false, &ops);
	int i_m = find_op(ops, n, GS101_RG_DPHY, GS101_OP_RMW, DPHY_PLL_CON(2),
			  PLL_CON2_PMS_M, 0xB6);
	int i_en = find_op(ops, n, GS101_RG_DPHY, GS101_OP_RMW, DPHY_PLL_CON(0),
			   PLL_CON0_PLL_EN, PLL_CON0_PLL_EN);
	int i_ready = find_op(ops, n, GS101_RG_DPHY, GS101_OP_POLL,
			      DPHY_MD_GNR_CON0(DPHY_LANES - 1), GNR_CON0_PHY_READY,
			      GNR_CON0_PHY_READY);
	int i_word = find_op(ops, n, GS101_RG_DSIM, GS101_OP_RMW, DSIM_CLK_CTRL,
			     CLK_CTRL_CLOCK_SEL, CLK_CTRL_CLOCK_SEL);
	int i_shadow = find_op(ops, n, GS101_RG_DSIM, GS101_OP_RMW, DSIM_SFR_CTRL,
			       SFR_CTRL_SHADOW_EN, SFR_CTRL_SHADOW_EN);
	int i_cfg = find_op(ops, n, GS101_RG_DSIM, GS101_OP_WRITE, DSIM_CONFIG,
			    ~0U, 0x04887CFF);
	int i_te = find_op(ops, n, GS101_RG_DSIM, GS101_OP_WRITE, DSIM_CMD_TE_CTRL1,
			   ~0U, 0x2B343138);
	int i_hs = find_op(ops, n, GS101_RG_DSIM, GS101_OP_RMW, DSIM_CLK_CTRL,
			   CLK_CTRL_TX_REQUEST_HSCLK, CLK_CTRL_TX_REQUEST_HSCLK);

	KUNIT_EXPECT_GE(test, i_m, 0);
	KUNIT_EXPECT_GE(test, i_shadow, 0);
	KUNIT_EXPECT_GE(test, i_te, 0);
	KUNIT_EXPECT_GT(test, i_en, i_m);	/* PMS vor PLL an */
	KUNIT_EXPECT_GT(test, i_word, i_ready);	/* Wort-Takt erst mit bereiten Lanes */
	KUNIT_EXPECT_GT(test, i_cfg, i_shadow);	/* Command-Mode/DSC nur mit Shadow */
	KUNIT_EXPECT_GT(test, i_hs, i_te);	/* HS-Takt erst nach der Konfiguration */
}

/* Stopp nach Init (mit SYSREG): PLL, Lanes aus, Software-Reset zuletzt */
static void gs101_test_stop(struct kunit *test)
{
	struct gs101_model *m = model_new(test);
	struct gs101_seq_op *init, *stop;
	int ni = seq_build(test, true, true, &init);
	int ns = seq_build(test, false, true, &stop);
	u32 *dphy = m->rg[GS101_RG_DPHY];
	int i_stop, i_osc, i_lane, i_pll;
	unsigned int l;

	model_run(test, m, init, ni);
	model_run(test, m, stop, ns);
	KUNIT_EXPECT_EQ(test, dphy[DPHY_PLL_CON(0) / 4] & PLL_CON0_PLL_EN, 0U);
	KUNIT_EXPECT_EQ(test, dphy[DPHY_PLL_STAT0 / 4], 0U);
	KUNIT_EXPECT_EQ(test, dphy[DPHY_MC_GNR_CON0 / 4], 0U);
	for (l = 0; l < DPHY_LANES; l++)
		KUNIT_EXPECT_EQ(test, dphy[DPHY_MD_GNR_CON0(l) / 4], 0U);
	KUNIT_EXPECT_EQ(test, m->rg[GS101_RG_DSIM][DSIM_CLK_CTRL / 4], 0U);
	KUNIT_EXPECT_EQ(test, stop[ns - 1].kind, GS101_OP_POLL);
	KUNIT_EXPECT_EQ(test, stop[ns - 1].off, DSIM_SWRST);
	KUNIT_EXPECT_EQ(test, m->rg[GS101_RG_SYSREG][SYSREG_DISP_MIPI_PHY_CON / 4] &
			MIPI_PHY_CON_M_RESETN_M0, 0U);
	/* dsim_reg_stop(): HS aus → Stop-Zustand → OSC → Lanes aus → PLL aus */
	i_stop = find_op(stop, ns, GS101_RG_DSIM, GS101_OP_POLL, DSIM_DPHY_STATUS,
			 DPHY_STATUS_STOPSTATE_CLK, DPHY_STATUS_STOPSTATE_CLK);
	i_osc = find_op(stop, ns, GS101_RG_DSIM, GS101_OP_RMW, DSIM_CLK_CTRL,
			CLK_CTRL_CLOCK_SEL, 0);
	i_lane = find_op(stop, ns, GS101_RG_DPHY, GS101_OP_WRITE, DPHY_MC_GNR_CON0,
			 ~0U, 0);
	i_pll = find_op(stop, ns, GS101_RG_DPHY, GS101_OP_RMW, DPHY_PLL_CON(0),
			PLL_CON0_PLL_EN, 0);
	KUNIT_EXPECT_GE(test, i_stop, 0);
	KUNIT_EXPECT_GT(test, i_osc, i_stop);
	KUNIT_EXPECT_GT(test, i_lane, i_osc);
	KUNIT_EXPECT_GT(test, i_pll, i_lane);
}

/* zweites Einschalten: Init aus dem gestoppten Zustand ergibt wieder den Dump */
static void gs101_test_reinit(struct kunit *test)
{
	struct gs101_model *m = model_new(test);
	struct gs101_seq_op *init, *stop;
	int ni = seq_build(test, true, false, &init);
	int ns = seq_build(test, false, false, &stop);

	model_run(test, m, init, ni);
	model_run(test, m, stop, ns);
	model_run(test, m, init, ni);
	expect_dump(test, m);
}

/* zu kleiner Puffer: Fehler statt Überlauf */
static void gs101_test_overflow(struct kunit *test)
{
	struct gs101_seq_op ops[11];

	memset(ops, 0xa5, sizeof(ops));
	KUNIT_EXPECT_EQ(test, gs101_dsim_init_seq(false, ops, 10), -E2BIG);
	KUNIT_EXPECT_EQ(test, gs101_dsim_stop_seq(true, ops, 10), -E2BIG);
	KUNIT_EXPECT_EQ(test, ops[10].region, (u8)0xa5);
	KUNIT_EXPECT_EQ(test, ops[10].off, (u16)0xa5a5);
}

static struct kunit_case gs101_dsim_seq_cases[] = {
	KUNIT_CASE(gs101_test_esc),
	KUNIT_CASE(gs101_test_dphy_timing),
	KUNIT_CASE(gs101_test_init_dump),
	KUNIT_CASE(gs101_test_init_sysreg),
	KUNIT_CASE(gs101_test_init_order),
	KUNIT_CASE(gs101_test_stop),
	KUNIT_CASE(gs101_test_reinit),
	KUNIT_CASE(gs101_test_overflow),
	{ }
};

static struct kunit_suite gs101_dsim_seq_suite = {
	.name = "gs101-drm-dsim-seq",
	.test_cases = gs101_dsim_seq_cases,
};
kunit_test_suite(gs101_dsim_seq_suite);
```

`Makefile` ersetzen durch:
```make
# SPDX-License-Identifier: GPL-2.0-only
gs101-drm-y := gs101_drm_drv.o gs101_decon.o gs101_dpp.o gs101_dsim.o gs101_dsim_seq.o gs101_hw.o
gs101-drm-$(CONFIG_DRM_GS101_KUNIT_TEST) += gs101_hw_test.o gs101_dsim_seq_test.o
obj-$(CONFIG_DRM_GS101) += gs101-drm.o
```

- [ ] **Schritt 4: Test laufen lassen – muss scheitern**

Ausführen: KUnit (K).
Erwartet: Build-Fehler, u. a. `No rule to make target …gs101_dsim_seq.o` bzw. undefinierte Symbole `gs101_dsim_init_seq`, `gs101_dsim_stop_seq`, `gs101_dsim_esc_div`, `gs101_dphy_b_dphyctl`, `gs101_dphy_timing`.

- [ ] **Schritt 5: `gs101_dsim_seq.c` schreiben**

```c
// SPDX-License-Identifier: GPL-2.0-only
/*
 * Init- und Stoppablauf von DSIM0 + D-PHY als Daten (gs101_dsim_seq.h).
 * Reihenfolge und Werte nach Android cal_9845/dsim_reg.c: dsim_reg_init()
 * → dsim_reg_set_clocks() → dsim_reg_set_lanes_dphy() →
 * dsim_reg_set_config() → dsim_reg_start() bzw. dsim_reg_stop(). Wo der
 * Bootloader von der CAL-Formel abweicht, gilt sein Wert (Spec 5b,
 * Abschnitt 3; Dump docs/phase5/2026-10-13-regdump-2.txt).
 *
 * Lokal für das Pixel 6, nicht für upstream.
 */
#include <linux/bitfield.h>
#include <linux/errno.h>
#include <linux/kernel.h>
#include <linux/minmax.h>

#include "gs101_dsim_seq.h"
#include "gs101_regs.h"

/* PMSK aus dem Android-DT (gs101-display-timing.dtsi, Modus 1080x2400) */
#define GS101_PLL_P		2
#define GS101_PLL_M		0xB6
#define GS101_PLL_S		2
#define GS101_PLL_K		0x4AAB
#define GS101_PLL_LOCK_CNT	(500 * GS101_PLL_P)	/* PLL_LOCK_CNT_MUL × P */
#define GS101_WCLK_BUF_SFT	3
#define GS101_T_PHY_READY	0x1450

/* Link: 2400 Zeilen, DSC 2 Slices à 540 Pixel bei 8 bpp → 2 × 180 */
#define GS101_LINK_LINES	2400
#define GS101_LINK_WIDTH	360
#define GS101_SLICE_W		540
#define GS101_DSIM_LANES	4
#define GS101_DSIM_PIXFMT_RGB24	0x3E

/* Bootloader-Werte, wo die CAL-Formel abweicht (Spec 5b, Abschnitt 3) */
#define GS101_DSIM_UNDERRUN	0x00001DA7	/* CAL dsim_calc_underrun(): 0x1E79 */
#define GS101_DSIM_TE_CTRL0	0x00000040	/* CAL: 1080 × 2 / 100 = 0x15 */
#define GS101_DSIM_TE_CTRL1	0x2B343138	/* CAL dsim_reg_get_cmd_timer(): 0x2B4B3221 */
#define GS101_DSIM_INTMSK	0xFFFFE447	/* CAL entmaskt IRQs; der Treiber pollt */
#define GS101_DSIM_SLICE23	0x00180018	/* CAL schreibt es bei 2 Slices nicht */
/* 0x04887CFF: CAL-Felder plus Bit 26/23 (Video-Mode-Bits, im Command-Mode ohne Wirkung) */
#define GS101_DSIM_CONFIG	(DSIM_CFG_BURST_MODE | DSIM_CFG_HSE_DISABLE |		\
				 DSIM_CFG_CPRS_EN |					\
				 FIELD_PREP(DSIM_CFG_PIXEL_FORMAT, GS101_DSIM_PIXFMT_RGB24) | \
				 DSIM_CFG_EOTP_EN |					\
				 FIELD_PREP(DSIM_CFG_NUM_OF_DATA_LANE, GS101_DSIM_LANES - 1) | \
				 DSIM_CFG_LANES_EN)

/* Tabellen aus cal_9845/dsim_reg.c */
static const u32 gs101_bias_con[] = { 0x10, 0x110, 0x3223, 0, 0 };
static const u32 gs101_pll_con[] = { 0, 0, 0, 0, 0, 0x500, 0x8E, 0x1450, 0xA28 };
static const u32 gs101_mc_ana_con[] = { 0x7033, 0 };
static const u32 gs101_md_ana_con[] = { 0x7033, 0, 0, 0 };
/* b_dphyctl[]: ULPS-Ausstiegszeit je Escape-Takt 7–20 MHz */
static const u16 gs101_b_dphyctl[] = {
	0x0af, 0x0c8, 0x0e1, 0x0fa, 0x113, 0x12c, 0x145,
	0x15e, 0x177, 0x190, 0x1a9, 0x1c2, 0x1db, 0x1f4,
};
/* dphy_timing[], Zeile 1120 Mbit/s; weitere Takte erst bei Bedarf (5e) */
static const struct gs101_dphy_timing gs101_timing_1120 = {
	.clk_prepare = 44, .clk_zero = 18, .clk_post = 4, .clk_trail = 64,
	.hs_prepare = 44, .hs_zero = 7, .hs_trail = 57, .lpx = 33, .hs_exit = 6,
};

/* Escape-Teiler wie dsim_reg_set_clocks(): einmal aufrunden, wenn zu schnell */
u32 gs101_dsim_esc_div(u32 hs_mbps, u32 esc_mhz)
{
	u32 word = hs_mbps / 16, div;

	if (!esc_mhz)
		return 0;
	div = max(word / esc_mhz, 1U);
	if (word / div > esc_mhz)
		div++;
	return div;
}

int gs101_dphy_b_dphyctl(u32 esc_mhz)
{
	if (esc_mhz < 7 || esc_mhz > 20)
		return -EINVAL;
	return gs101_b_dphyctl[esc_mhz - 7];
}

int gs101_dphy_timing(u32 hs_mbps, struct gs101_dphy_timing *t)
{
	if (hs_mbps != 1120)
		return -EINVAL;
	*t = gs101_timing_1120;
	return 0;
}

struct gs101_seq {
	struct gs101_seq_op *ops;
	size_t n;
	size_t max;
};

static void seq_op(struct gs101_seq *s, u8 rg, u8 kind, u16 off, u32 mask, u32 val)
{
	if (s->n < s->max)
		s->ops[s->n] = (struct gs101_seq_op){
			.region = rg, .kind = kind, .off = off, .mask = mask, .val = val,
		};
	s->n++;		/* zählt weiter: seq_end() erkennt den Überlauf */
}

static void seq_w(struct gs101_seq *s, u8 rg, u16 off, u32 val)
{
	seq_op(s, rg, GS101_OP_WRITE, off, ~0U, val);
}

static void seq_rmw(struct gs101_seq *s, u8 rg, u16 off, u32 mask, u32 val)
{
	seq_op(s, rg, GS101_OP_RMW, off, mask, val);
}

static void seq_poll(struct gs101_seq *s, u8 rg, u16 off, u32 mask, u32 val)
{
	seq_op(s, rg, GS101_OP_POLL, off, mask, val);
}

static int seq_end(const struct gs101_seq *s)
{
	return s->n > s->max ? -E2BIG : (int)s->n;
}

/* dsim_reg_set_dphy_timing_values(): HS < 1500 Mbit/s → HSTX_CLK_SEL, kein Skew-Abgleich */
static void seq_dphy_timing(struct gs101_seq *s, const struct gs101_dphy_timing *t,
			    u32 b_dphyctl)
{
	u32 con0 = TIME_CON0_HSTX_CLK_SEL | TIME_CON0_TLPX(t->lpx);
	unsigned int l;

	seq_w(s, GS101_RG_DPHY, DPHY_MC_TIME_CON(4), b_dphyctl);
	seq_w(s, GS101_RG_DPHY, DPHY_MC_TIME_CON(0), con0);
	seq_w(s, GS101_RG_DPHY, DPHY_MC_DESKEW_CON0, 0);
	seq_w(s, GS101_RG_DPHY, DPHY_MC_TIME_CON(1),
	      TIME_CON1_ZERO(t->clk_zero) | t->clk_prepare);
	seq_w(s, GS101_RG_DPHY, DPHY_MC_TIME_CON(2),
	      TIME_CON2_THS_EXIT(t->hs_exit) | t->clk_trail);
	seq_w(s, GS101_RG_DPHY, DPHY_MC_TIME_CON(3), t->clk_post);
	for (l = 0; l < DPHY_LANES; l++) {
		seq_w(s, GS101_RG_DPHY, DPHY_MD_TIME_CON(l, 4), b_dphyctl);
		seq_w(s, GS101_RG_DPHY, DPHY_MD_TIME_CON(l, 0), con0);
		seq_w(s, GS101_RG_DPHY, DPHY_MD_TIME_CON(l, 1),
		      TIME_CON1_ZERO(t->hs_zero) | t->hs_prepare);
		seq_w(s, GS101_RG_DPHY, DPHY_MD_TIME_CON(l, 2),
		      TIME_CON2_THS_EXIT(t->hs_exit) | t->hs_trail);
		seq_w(s, GS101_RG_DPHY, DPHY_MD_TIME_CON(l, 3), TIME_CON3_TTA_GET(3));
	}
}

/* dsim_reg_set_clocks(…, 1): Bias, PLL, Escape-Takt, Timings, Lanes analog, PMS, PLL an */
static void seq_clocks(struct gs101_seq *s, u32 esc_div,
		       const struct gs101_dphy_timing *t, u32 b_dphyctl)
{
	unsigned int i, l;

	for (i = 0; i < ARRAY_SIZE(gs101_bias_con); i++)
		seq_w(s, GS101_RG_BIAS, DPHY_BIAS_CON(i), gs101_bias_con[i]);
	for (i = 0; i < ARRAY_SIZE(gs101_pll_con); i++)
		seq_w(s, GS101_RG_DPHY, DPHY_PLL_CON(i), gs101_pll_con[i]);
	seq_rmw(s, GS101_RG_DSIM, DSIM_CLK_CTRL,
		CLK_CTRL_ESCCLK_EN | CLK_CTRL_ESC_PRESCALER,
		CLK_CTRL_ESCCLK_EN | FIELD_PREP(CLK_CTRL_ESC_PRESCALER, esc_div));
	seq_dphy_timing(s, t, b_dphyctl);
	seq_w(s, GS101_RG_DPHY, DPHY_MC_GNR_CON0, 0);
	seq_w(s, GS101_RG_DPHY, DPHY_MC_GNR_CON1, GS101_T_PHY_READY);
	for (i = 0; i < ARRAY_SIZE(gs101_mc_ana_con); i++)
		seq_w(s, GS101_RG_DPHY, DPHY_MC_ANA_CON(i), gs101_mc_ana_con[i]);
	for (l = 0; l < DPHY_LANES; l++) {
		seq_w(s, GS101_RG_DPHY, DPHY_MD_GNR_CON0(l), 0);
		seq_w(s, GS101_RG_DPHY, DPHY_MD_GNR_CON1(l), GS101_T_PHY_READY);
	}
	for (l = 0; l < DPHY_LANES; l++)
		for (i = 0; i < ARRAY_SIZE(gs101_md_ana_con); i++)
			seq_w(s, GS101_RG_DPHY, DPHY_MD_ANA_CON(l, i), gs101_md_ana_con[i]);
	/* dsim_reg_set_pll_freq(), WCLK-Puffer, Lock-Zeit */
	seq_w(s, GS101_RG_DPHY, DPHY_PLL_CON(1), GS101_PLL_K);
	seq_rmw(s, GS101_RG_DPHY, DPHY_PLL_CON(0), PLL_CON0_PMS_P | PLL_CON0_PMS_S,
		FIELD_PREP(PLL_CON0_PMS_P, GS101_PLL_P) |
		FIELD_PREP(PLL_CON0_PMS_S, GS101_PLL_S));
	seq_rmw(s, GS101_RG_DPHY, DPHY_PLL_CON(2), PLL_CON2_PMS_M, GS101_PLL_M);
	seq_rmw(s, GS101_RG_DPHY, DPHY_PLL_CON(6), PLL_CON6_WCLK_BUF_SFT,
		FIELD_PREP(PLL_CON6_WCLK_BUF_SFT, GS101_WCLK_BUF_SFT));
	seq_w(s, GS101_RG_DPHY, DPHY_PLL_CON(7), GS101_PLL_LOCK_CNT);
	/* dsim_reg_enable_pll() */
	seq_w(s, GS101_RG_DSIM, DSIM_INTSRC, INTSRC_PLL_STABLE);
	seq_rmw(s, GS101_RG_DPHY, DPHY_PLL_CON(0), PLL_CON0_PLL_EN, PLL_CON0_PLL_EN);
	seq_poll(s, GS101_RG_DPHY, DPHY_PLL_STAT0, PLL_STAT0_LOCK, PLL_STAT0_LOCK);
}

/*
 * dsim_reg_set_lanes_dphy(): Takt- und Datenlanes an bzw. aus und auf
 * „bereit“ warten. Die CAL schreibt ~0; nur Bit 0 schaltet, Bit 1 meldet
 * die PHY (Dump: 0x3).
 */
static void seq_lanes(struct gs101_seq *s, bool on)
{
	u32 en = on ? GNR_CON0_PHY_ENABLE : 0;
	u32 ready = on ? GNR_CON0_PHY_READY : 0;
	unsigned int l;

	seq_w(s, GS101_RG_DPHY, DPHY_MC_GNR_CON0, en);
	for (l = 0; l < DPHY_LANES; l++)
		seq_w(s, GS101_RG_DPHY, DPHY_MD_GNR_CON0(l), en);
	seq_poll(s, GS101_RG_DPHY, DPHY_MC_GNR_CON0, GNR_CON0_PHY_READY, ready);
	for (l = 0; l < DPHY_LANES; l++)
		seq_poll(s, GS101_RG_DPHY, DPHY_MD_GNR_CON0(l), GNR_CON0_PHY_READY, ready);
}

/* dsim_reg_set_config() für Command-Mode mit DSC */
static void seq_config(struct gs101_seq *s)
{
	seq_rmw(s, GS101_RG_DSIM, DSIM_SFR_CTRL, SFR_CTRL_SHADOW_REG_READ_EN,
		SFR_CTRL_SHADOW_REG_READ_EN);
	seq_rmw(s, GS101_RG_DSIM, DSIM_CLK_CTRL, CLK_CTRL_NONCONT_CLOCK_LANE,
		CLK_CTRL_NONCONT_CLOCK_LANE);
	seq_rmw(s, GS101_RG_DSIM, DSIM_DESKEW_CTRL, DESKEW_CTRL_HW_EN, 0);
	seq_w(s, GS101_RG_DSIM, DSIM_TIMEOUT, 0x00ffffff);	/* BTA 0xFF, LP-RX 0xFFFF */
	seq_rmw(s, GS101_RG_DSIM, DSIM_ESCMODE, ESCMODE_CMD_LPDT, 0);
	seq_rmw(s, GS101_RG_DSIM, DSIM_ESCMODE, ESCMODE_STOP_STATE_CNT,
		FIELD_PREP(ESCMODE_STOP_STATE_CNT, 0xa));
	seq_w(s, GS101_RG_DSIM, DSIM_UNDERRUN_CTRL, GS101_DSIM_UNDERRUN);
	seq_w(s, GS101_RG_DSIM, DSIM_THRESHOLD, GS101_LINK_WIDTH);
	seq_w(s, GS101_RG_DSIM, DSIM_RESOL, (GS101_LINK_LINES << 16) | GS101_LINK_WIDTH);
	/* DSC: genau eine Zeile je Übertragung */
	seq_w(s, GS101_RG_DSIM, DSIM_NUM_OF_TRANSFER, GS101_LINK_LINES);
	seq_rmw(s, GS101_RG_DSIM, DSIM_CONFIG,
		DSIM_CFG_NUM_OF_DATA_LANE | DSIM_CFG_EOTP_EN |
		DSIM_CFG_PER_FRAME_READ_EN | DSIM_CFG_PIXEL_FORMAT | DSIM_CFG_VC_ID,
		FIELD_PREP(DSIM_CFG_NUM_OF_DATA_LANE, GS101_DSIM_LANES - 1) |
		DSIM_CFG_EOTP_EN |
		FIELD_PREP(DSIM_CFG_PIXEL_FORMAT, GS101_DSIM_PIXFMT_RGB24));
	/* CAL: „CPSR & VIDEO MODE can be set when shadow enable on“ */
	seq_rmw(s, GS101_RG_DSIM, DSIM_SFR_CTRL, SFR_CTRL_SHADOW_EN, SFR_CTRL_SHADOW_EN);
	seq_w(s, GS101_RG_DSIM, DSIM_CONFIG, GS101_DSIM_CONFIG);
	seq_w(s, GS101_RG_DSIM, DSIM_CPRS_CTRL,
	      CPRS_CTRL_MULTI_SLICE | FIELD_PREP(CPRS_CTRL_NUM_SLICE, 2));
	seq_w(s, GS101_RG_DSIM, DSIM_SLICE01, (GS101_SLICE_W << 16) | GS101_SLICE_W);
	seq_w(s, GS101_RG_DSIM, DSIM_SLICE23, GS101_DSIM_SLICE23);
	seq_rmw(s, GS101_RG_DSIM, DSIM_CMD_CONFIG, CMD_CONFIG_PKT_GO_EN, 0);
	seq_w(s, GS101_RG_DSIM, DSIM_CMD_TE_CTRL0, GS101_DSIM_TE_CTRL0);
	seq_w(s, GS101_RG_DSIM, DSIM_CMD_TE_CTRL1, GS101_DSIM_TE_CTRL1);
}

/*
 * dsim_reg_init() + dsim_reg_start(). Die PMU-Isolation schaltet der
 * Treiber vorher selbst aus (phy_power_on, gs101_dsim.c).
 */
int gs101_dsim_init_seq(bool sysreg, struct gs101_seq_op *ops, size_t max)
{
	u32 esc_div = gs101_dsim_esc_div(GS101_DSI_HS_MBPS, GS101_DSI_ESC_MHZ);
	struct gs101_seq s = { .ops = ops, .max = max };
	struct gs101_dphy_timing t;
	int b;

	if (!esc_div || gs101_dphy_timing(GS101_DSI_HS_MBPS, &t))
		return -EINVAL;
	b = gs101_dphy_b_dphyctl(GS101_DSI_HS_MBPS / 16 / esc_div);
	if (b < 0)
		return b;

	if (sysreg)	/* D-PHY-Reset kommt aus dem SYSREG */
		seq_rmw(&s, GS101_RG_SYSREG, SYSREG_DISP_MIPI_PHY_CON,
			MIPI_PHY_CON_SEL_RESET_DPHY0, 0);
	seq_rmw(&s, GS101_RG_DSIM, DSIM_CLK_CTRL, CLK_CTRL_CLOCK_SEL, 0);	/* OSC */
	seq_w(&s, GS101_RG_DSIM, DSIM_SWRST, SWRST_RESET);
	seq_poll(&s, GS101_RG_DSIM, DSIM_SWRST, SWRST_RESET, 0);
	seq_rmw(&s, GS101_RG_DSIM, DSIM_CONFIG, DSIM_CFG_LANES_EN, DSIM_CFG_LANES_EN);
	/* dsim_reg_set_esc_clk_on_lane(): (0x1F >> 1) | Taktlane = alle fünf */
	seq_rmw(&s, GS101_RG_DSIM, DSIM_CLK_CTRL, CLK_CTRL_LANE_ESCCLK_EN,
		CLK_CTRL_LANE_ESCCLK_EN);
	seq_rmw(&s, GS101_RG_DSIM, DSIM_CLK_CTRL, CLK_CTRL_WORDCLK_EN, CLK_CTRL_WORDCLK_EN);
	if (sysreg)
		seq_rmw(&s, GS101_RG_SYSREG, SYSREG_DISP_MIPI_PHY_CON,
			MIPI_PHY_CON_M_RESETN_M0, 0);
	seq_clocks(&s, esc_div, &t, b);
	seq_lanes(&s, true);
	if (sysreg)
		seq_rmw(&s, GS101_RG_SYSREG, SYSREG_DISP_MIPI_PHY_CON,
			MIPI_PHY_CON_M_RESETN_M0, MIPI_PHY_CON_M_RESETN_M0);
	seq_rmw(&s, GS101_RG_DSIM, DSIM_CLK_CTRL, CLK_CTRL_CLOCK_SEL, CLK_CTRL_CLOCK_SEL);
	seq_config(&s);
	/* dsim_reg_start(): HS-Takt anfordern (nicht-kontinuierlich: ohne Warten) */
	seq_rmw(&s, GS101_RG_DSIM, DSIM_CLK_CTRL, CLK_CTRL_TX_REQUEST_HSCLK,
		CLK_CTRL_TX_REQUEST_HSCLK);
	seq_w(&s, GS101_RG_DSIM, DSIM_INTMSK, GS101_DSIM_INTMSK);
	seq_w(&s, GS101_RG_DSIM, DSIM_INTSRC, ~0U);
	return seq_end(&s);
}

/*
 * dsim_reg_stop() im Command-Mode (kein Warten auf Video-Leerlauf). Die
 * PMU-Isolation schaltet der Treiber danach selbst ein (phy_power_off).
 */
int gs101_dsim_stop_seq(bool sysreg, struct gs101_seq_op *ops, size_t max)
{
	struct gs101_seq s = { .ops = ops, .max = max };

	seq_w(&s, GS101_RG_DSIM, DSIM_INTSRC, ~0U);
	seq_rmw(&s, GS101_RG_DSIM, DSIM_CLK_CTRL, CLK_CTRL_TX_REQUEST_HSCLK, 0);
	seq_poll(&s, GS101_RG_DSIM, DSIM_DPHY_STATUS, DPHY_STATUS_STOPSTATE_CLK,
		 DPHY_STATUS_STOPSTATE_CLK);
	seq_rmw(&s, GS101_RG_DSIM, DSIM_CLK_CTRL, CLK_CTRL_CLOCK_SEL, 0);	/* OSC */
	if (sysreg)
		seq_rmw(&s, GS101_RG_SYSREG, SYSREG_DISP_MIPI_PHY_CON,
			MIPI_PHY_CON_M_RESETN_M0, 0);
	seq_lanes(&s, false);
	seq_rmw(&s, GS101_RG_DSIM, DSIM_CLK_CTRL, CLK_CTRL_LANE_ESCCLK_EN, 0);
	seq_rmw(&s, GS101_RG_DSIM, DSIM_CLK_CTRL, CLK_CTRL_ESCCLK_EN, 0);
	/* dsim_reg_set_clocks(…, 0): Teiler 0xFF, PLL aus */
	seq_rmw(&s, GS101_RG_DSIM, DSIM_CLK_CTRL,
		CLK_CTRL_ESCCLK_EN | CLK_CTRL_ESC_PRESCALER,
		FIELD_PREP(CLK_CTRL_ESC_PRESCALER, 0xff));
	seq_rmw(&s, GS101_RG_DPHY, DPHY_PLL_CON(0), PLL_CON0_PLL_EN, 0);
	seq_poll(&s, GS101_RG_DPHY, DPHY_PLL_STAT0, PLL_STAT0_LOCK, 0);
	seq_w(&s, GS101_RG_DSIM, DSIM_SWRST, SWRST_RESET);
	seq_poll(&s, GS101_RG_DSIM, DSIM_SWRST, SWRST_RESET, 0);
	return seq_end(&s);
}
```

- [ ] **Schritt 6: Test laufen lassen – muss bestehen**

Ausführen: KUnit (K).
Erwartet: `gs101-drm-hw` 13/13 und `gs101-drm-dsim-seq` 8/8 bestanden, `Testing complete. Ran 21 tests: passed: 21`.
Scheitert ein Dump-Vergleich: Die Meldung nennt Bereich und Offset. Ursache im Ablauf suchen, **nicht** die Erwartung im Test ändern – sie ist der Bootloader-Dump.

- [ ] **Schritt 7: W=1-Build**

Ausführen: W=1-Build (W).
Erwartet: keine Warnungen, `exit=0`.

- [ ] **Schritt 8: Commit**

```bash
cd $R/linux && git add -A drivers/gpu/drm/gs101 && git commit -q -m "drm/gs101: DSIM/D-PHY-Init und -Stopp als Daten, KUnit gegen den Bootloader-Dump (Phase 5b)"
git log --oneline -1
```
Im Pixel6-Repo: `CLAUDE.md` Status 5b „Task 2 erledigt (KUnit 21/21)“, dann
```bash
cd $R && git add CLAUDE.md && git commit -q -m "Phase 5b: Abläufe DSIM/D-PHY mit KUnit (Kernel-Baum)" && git push -q
```

---

### Task 3: Treiber-Grundlage ohne Verhaltensänderung (Ressourcen, debugfs, DT), r19

Der DSIM holt D-PHY, Bias, PMU-Regmap, ggf. SYSREG und TE-pinctrl, baut die Abläufe im Probe und zeigt alle Register in debugfs. Schaltverhalten wie 5a. Auf dem Gerät wird die neue Registerausgabe gegen den Dump geprüft.

**Dateien:**
- Ändern: `linux/drivers/gpu/drm/gs101/gs101_dsim.c`
- Ändern: `linux/arch/arm64/boot/dts/exynos/google/gs101.dtsi` (Knoten `dsim0`, ggf. neuer Knoten `sysreg_disp`)
- Ändern: `linux/arch/arm64/boot/dts/exynos/google/gs101-oriole.dts` (`&dsim0`)
- Ändern: `pmaports/device/testing/linux-postmarketos-gs101/APKBUILD` (pkgrel 19), Patches 0006/0008

**Interfaces:**
- Verbraucht: `gs101_dsim_init_seq`, `gs101_dsim_stop_seq`, `GS101_SEQ_MAX_OPS`, Register-Makros (Task 2)
- Erzeugt (für Task 4/5) in `gs101_dsim.c`:
  - `enum gs101_dsim_state { GS101_DSIM_ADOPTED, GS101_DSIM_ON, GS101_DSIM_OFF, GS101_DSIM_ERROR }`
  - Felder `dphy`, `bias`, `regs_phys`, `dphy_phys`, `bias_phys`, `pmu`, `sysreg`, `pins`, `te_on`, `te_off`, `state`, `inits`, `stops`, `init_errors`, `init_ops[]`, `stop_ops[]`, `n_init`, `n_stop` in `struct gs101_dsim`
  - `static void gs101_dsim_phy_power(struct gs101_dsim *dsim, bool on)`
  - debugfs `gs101-drm/dsim` (erweitert) und `gs101-drm/dsim-regs` (neu)

- [ ] **Schritt 1: Includes und Struktur**

In `gs101_dsim.c` nach `#include <linux/iopoll.h>` ergänzen:
```c
#include <linux/mfd/syscon.h>
```
nach `#include <linux/of.h>`:
```c
#include <linux/pinctrl/consumer.h>
```
nach `#include <linux/platform_device.h>`:
```c
#include <linux/regmap.h>
```
nach `#include <linux/seq_file.h>`:
```c
#include <linux/soc/samsung/exynos-pmu.h>
#include <linux/soc/samsung/exynos-regs-pmu.h>
```
nach `#include "gs101_drm.h"`:
```c
#include "gs101_dsim_seq.h"
```
Den Dateikopf-Kommentar ersetzen durch:
```c
/*
 * DSIM0 – MIPI-DSI-Controller des gs101, DSI-Host für das Panel.
 * Befehle gehen wie bei Android im HS-Modus über die SFR-FIFOs
 * (DSIM_PAYLOAD/DSIM_PKTHDR); der DSIM verschachtelt sie selbst mit den
 * Bildübertragungen. Beim Boot wird der Bootloader-Zustand übernommen;
 * ab dem ersten Aus/An stoppt und initialisiert der Treiber DSIM und
 * D-PHY selbst (Phase 5b, Abläufe in gs101_dsim_seq.c). CMU_DISP hat
 * keinen Mainline-Treiber; die Takte bleiben, wie der Bootloader sie
 * gesetzt hat.
 *
 * Lokal für das Pixel 6, nicht für upstream.
 */
```
`struct gs101_dsim` ersetzen durch:
```c
enum gs101_dsim_state {
	GS101_DSIM_ADOPTED,	/* Bootloader-Zustand übernommen (Boot) */
	GS101_DSIM_ON,		/* selbst initialisiert */
	GS101_DSIM_OFF,		/* gestoppt: PLL aus, PHY isoliert */
	GS101_DSIM_ERROR,	/* Init gescheitert */
};

static const char * const gs101_dsim_state_name[] = {
	[GS101_DSIM_ADOPTED] = "übernommen",
	[GS101_DSIM_ON] = "an",
	[GS101_DSIM_OFF] = "aus",
	[GS101_DSIM_ERROR] = "fehler",
};

struct gs101_dsim {
	struct device *dev;
	void __iomem *regs;
	void __iomem *dphy;
	void __iomem *bias;
	phys_addr_t regs_phys;
	phys_addr_t dphy_phys;
	phys_addr_t bias_phys;
	struct regmap *pmu;		/* PHY-Isolation über SMC, optional */
	struct regmap *sysreg;		/* D-PHY-Reset (SYSREG_DISP), optional */
	struct pinctrl *pins;		/* TE-Pin, optional */
	struct pinctrl_state *te_on;
	struct pinctrl_state *te_off;
	struct mutex cmd_lock;		/* SFR-FIFOs, ESCMODE, Zustand, Abläufe */
	enum gs101_dsim_state state;
	unsigned int inits;
	unsigned int stops;
	unsigned int init_errors;
	struct gs101_seq_op init_ops[GS101_SEQ_MAX_OPS];
	struct gs101_seq_op stop_ops[GS101_SEQ_MAX_OPS];
	int n_init;
	int n_stop;
	struct mipi_dsi_host host;
	struct drm_panel *panel;
	struct drm_encoder encoder;
};
```

- [ ] **Schritt 2: PMU-Helfer, Abbilden, debugfs**

`gs101_dsim_show` vollständig ersetzen durch die folgenden Funktionen (gleiche Stelle):
```c
/*
 * PMU MIPI_DCPHY_M4M4 Bit 0 (Android phy-exynos-mipi.c, ISO_BYPASS):
 * 1 = PHY an, 0 = isoliert. Nur per regmap_update_bits – das läuft bei
 * gs101 als SMC-RMW in EL3 ohne non-secure Lesezugriff auf die PMU.
 */
static void gs101_dsim_phy_power(struct gs101_dsim *dsim, bool on)
{
	int ret;

	if (!dsim->pmu)
		return;
	ret = regmap_update_bits(dsim->pmu, GS101_PHY_CTRL_MIPI_DCPHY_M4M4,
				 MIPI_PHY_ISO_BYPASS, on ? MIPI_PHY_ISO_BYPASS : 0);
	if (ret)
		dev_warn(dsim->dev, "PMU: PHY %s fehlgeschlagen: %d\n",
			 on ? "einschalten" : "isolieren", ret);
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
		{ "DPHY_STATUS ", DSIM_DPHY_STATUS },
		{ "CLK_CTRL    ", DSIM_CLK_CTRL },
		{ "ESCMODE     ", DSIM_ESCMODE },
		{ "CONFIG      ", DSIM_CONFIG },
		{ "INTSRC      ", DSIM_INTSRC },
		{ "FIFOCTRL    ", DSIM_FIFOCTRL },
	};
	unsigned int i;

	guard(mutex)(&dsim->cmd_lock);
	seq_printf(s, "Zustand      %s\n", gs101_dsim_state_name[dsim->state]);
	seq_printf(s, "Inits        %u (Fehler %u)\n", dsim->inits, dsim->init_errors);
	seq_printf(s, "Stopps       %u\n", dsim->stops);
	seq_printf(s, "Abläufe      Init %d, Stopp %d Schritte\n", dsim->n_init, dsim->n_stop);
	seq_printf(s, "PMU/SYSREG/TE %s/%s/%s\n", dsim->pmu ? "ja" : "nein",
		   dsim->sysreg ? "ja" : "nein", dsim->pins ? "ja" : "nein");
	for (i = 0; i < ARRAY_SIZE(regs); i++)
		seq_printf(s, "%s 0x%08x\n", regs[i].name,
			   readl(dsim->regs + regs[i].reg));
	/* isolierte PHY nicht lesen (Spec 5b 4.8) */
	if (dsim->state == GS101_DSIM_OFF) {
		seq_puts(s, "D-PHY        isoliert, nicht gelesen\n");
	} else {
		seq_printf(s, "PLL_CON0     0x%08x\n", readl(dsim->dphy + DPHY_PLL_CON(0)));
		seq_printf(s, "PLL_STAT0    0x%08x\n", readl(dsim->dphy + DPHY_PLL_STAT0));
	}
	seq_printf(s, "Panel        %s\n", dsim->panel ? "angemeldet" : "-");
	return 0;
}

static void gs101_dsim_reg_line(struct seq_file *s, const char *blk,
				phys_addr_t base, u32 off, u32 val)
{
	seq_printf(s, "%-14s 0x%08llX +0x%04X = 0x%08X\n", blk,
		   (unsigned long long)base + off, off, val);
}

/*
 * Alle DSIM- und D-PHY-Register im Zeilenformat von scripts/dpu-regdump.py,
 * damit sie sich direkt mit docs/phase5/2026-10-13-regdump-2.txt
 * vergleichen lassen. FIFOs (PKTHDR, PAYLOAD, RXFIFO) werden wie dort
 * ausgelassen; RXFIFO zu lesen entnähme Daten.
 */
static int gs101_dsim_regs_show(struct seq_file *s, void *data)
{
	struct gs101_dsim *dsim = dev_get_drvdata(s->private);
	u32 off;

	guard(mutex)(&dsim->cmd_lock);
	for (off = 0; off <= DSIM_REGS_END; off += 4) {
		if (off == DSIM_PKTHDR || off == DSIM_PAYLOAD || off == DSIM_RXFIFO)
			continue;
		gs101_dsim_reg_line(s, "DSIM0", dsim->regs_phys, off,
				    readl(dsim->regs + off));
	}
	if (dsim->state == GS101_DSIM_OFF) {
		seq_puts(s, "# D-PHY isoliert (Zustand aus): nicht gelesen\n");
		return 0;
	}
	for (off = 0; off < DPHY_BIAS_SIZE; off += 4)
		gs101_dsim_reg_line(s, "DCPHY", dsim->bias_phys, off,
				    readl(dsim->bias + off));
	for (off = 0; off < DPHY_REGS_SIZE; off += 4)
		gs101_dsim_reg_line(s, "DCPHY", dsim->bias_phys, DPHY_BIAS_SIZE + off,
				    readl(dsim->dphy + off));
	return 0;
}

static int gs101_dsim_map(struct platform_device *pdev, const char *name,
			  void __iomem **base, phys_addr_t *phys)
{
	struct resource *res = platform_get_resource_byname(pdev, IORESOURCE_MEM, name);

	*base = devm_ioremap_resource(&pdev->dev, res);
	if (IS_ERR(*base))
		return PTR_ERR(*base);
	*phys = res->start;
	return 0;
}
```
Hinweis: Die Bias-Zeile nutzt `bias_phys` als Basis auch für die D-PHY-Register (Offset `0x100 + off`), weil der Dump den ganzen Block `DCPHY` ab `0x1C2E0000` zählt. `dphy_phys` wird für die Probe-Meldung gebraucht.

- [ ] **Schritt 3: Probe erweitern**

In `gs101_dsim_probe` den Block
```c
	dsim->regs = devm_platform_ioremap_resource_byname(pdev, "dsi");
	if (IS_ERR(dsim->regs))
		return PTR_ERR(dsim->regs);
```
ersetzen durch:
```c
	ret = gs101_dsim_map(pdev, "dsi", &dsim->regs, &dsim->regs_phys);
	if (!ret)
		ret = gs101_dsim_map(pdev, "dphy", &dsim->dphy, &dsim->dphy_phys);
	if (!ret)
		ret = gs101_dsim_map(pdev, "dphy-bias", &dsim->bias, &dsim->bias_phys);
	if (ret)
		return dev_err_probe(dev, ret, "Registerbereiche\n");

	dsim->pmu = exynos_get_pmu_regmap_by_phandle(dev->of_node, "samsung,pmu-syscon");
	if (IS_ERR(dsim->pmu)) {
		if (PTR_ERR(dsim->pmu) == -EPROBE_DEFER)
			return -EPROBE_DEFER;
		dev_warn(dev, "keine PMU (%pe): D-PHY wird bei Display aus nicht isoliert\n",
			 dsim->pmu);
		dsim->pmu = NULL;
	}
	dsim->sysreg = syscon_regmap_lookup_by_phandle_optional(dev->of_node,
								 "samsung,disp-sysreg");
	if (IS_ERR(dsim->sysreg))
		return dev_err_probe(dev, PTR_ERR(dsim->sysreg), "SYSREG_DISP\n");

	/* TE-Pin: Zustände heißen nicht „default“, also wählt der Kern beim Probe nichts */
	dsim->pins = devm_pinctrl_get(dev);
	if (!IS_ERR_OR_NULL(dsim->pins)) {
		dsim->te_on = pinctrl_lookup_state(dsim->pins, "hw_te_on");
		dsim->te_off = pinctrl_lookup_state(dsim->pins, "hw_te_off");
	}
	if (IS_ERR_OR_NULL(dsim->pins) || IS_ERR(dsim->te_on) || IS_ERR(dsim->te_off)) {
		dev_warn(dev, "kein TE-pinctrl: TE-Pin bleibt, wie der Bootloader ihn gesetzt hat\n");
		dsim->pins = NULL;
	}

	ret = gs101_dsim_init_seq(dsim->sysreg != NULL, dsim->init_ops,
				  ARRAY_SIZE(dsim->init_ops));
	if (ret < 0)
		return dev_err_probe(dev, ret, "Init-Ablauf\n");
	dsim->n_init = ret;
	ret = gs101_dsim_stop_seq(dsim->sysreg != NULL, dsim->stop_ops,
				  ARRAY_SIZE(dsim->stop_ops));
	if (ret < 0)
		return dev_err_probe(dev, ret, "Stopp-Ablauf\n");
	dsim->n_stop = ret;
```
Den Block ab `dev_info(dev, "DSIM0 Version 0x%08x übernommen (Command-Mode)\n", …)` bis einschließlich `debugfs_create_devm_seqfile(dev, "dsim", …);` ersetzen durch:
```c
	dsim->state = GS101_DSIM_ADOPTED;
	/* SMC-Weg prüfen: Die PHY ist an (Bootloader), Bit 0 bleibt 1 */
	gs101_dsim_phy_power(dsim, true);

	dev_info(dev, "DSIM0 Version 0x%08x übernommen (Command-Mode), D-PHY %pa, PMU %s, SYSREG %s, TE-pinctrl %s, Init %d/Stopp %d Schritte\n",
		 readl(dsim->regs + DSIM_VERSION), &dsim->dphy_phys,
		 dsim->pmu ? "ja" : "nein", dsim->sysreg ? "ja" : "nein",
		 dsim->pins ? "ja" : "nein", dsim->n_init, dsim->n_stop);
	debugfs_create_devm_seqfile(dev, "dsim", gs101_debugfs_root,
				    gs101_dsim_show);
	debugfs_create_devm_seqfile(dev, "dsim-regs", gs101_debugfs_root,
				    gs101_dsim_regs_show);
```

- [ ] **Schritt 4: DT – PMU am DSIM**

In `gs101.dtsi`, Knoten `dsim0: dsi@1c2c0000`, nach der Zeile `interrupts = <GIC_SPI 345 IRQ_TYPE_LEVEL_HIGH 0>;` einfügen:
```dts
			samsung,pmu-syscon = <&pmu_system_controller>;
```

- [ ] **Schritt 5: DT – TE-pinctrl am Board**

In `gs101-oriole.dts`, Block `&dsim0 {`, nach `status = "okay";` einfügen:
```dts
	/* TE vom Panel: EINT bei Display an, Eingang bei Display aus (Android hw_te_on/off) */
	pinctrl-names = "hw_te_on", "hw_te_off";
	pinctrl-0 = <&disp_te_pri_on>;
	pinctrl-1 = <&disp_te_pri_off>;
```

- [ ] **Schritt 6: DT – SYSREG_DISP (nur bei Task 1 Fall A)**

Nur wenn Task 1 „lesbar“ ergab. In `gs101.dtsi` direkt vor `dsim0: dsi@1c2c0000 {` einfügen:
```dts
		/* DISP_DPU_MIPI_PHY_CON (+0x8): D-PHY-Reset, Android disp_ss */
		sysreg_disp: syscon@1c221000 {
			compatible = "google,gs101-disp-sysreg", "syscon";
			reg = <0x1c221000 0x10>;
		};

```
und im Knoten `dsim0` nach `samsung,pmu-syscon = …;`:
```dts
			samsung,disp-sysreg = <&sysreg_disp>;
```
Bei Fall B diesen Schritt auslassen und im Ledger vermerken („ohne SYSREG, Task 1 Fall B“).

- [ ] **Schritt 7: KUnit und W=1-Build**

Ausführen: KUnit (K) und W=1-Build (W).
Erwartet: 21/21 bestanden; keine Warnungen, `exit=0`; DTB gebaut.

- [ ] **Schritt 8: Kernel-Commit und Paket r19**

```bash
cd $R/linux && git add -A && git commit -q -m "drm/gs101: DSIM holt D-PHY, Bias, PMU, SYSREG, TE-pinctrl; debugfs dsim-regs (Phase 5b, ohne Verhaltensänderung)"
```
Dann Paketschritt (PK) mit `<N>` = 19, Inhalt „gs101-drm DSIM-Ressourcen und dsim-regs (5b)“, inklusive G1–G3.

- [ ] **Schritt 9: Gerätetest mit r19**

Gerätetest-Ablauf G4–G8 mit r19. Dann:
```bash
ssh user@172.16.42.1 'journalctl -k -b --no-pager | grep -E "gs101-dsim|SMC failed|tensor_sec"'
```
Erwartet:
- Zeile `DSIM0 Version 0x02060000 übernommen (Command-Mode), D-PHY 0x000000001c2e0100, PMU ja, SYSREG <ja|nein>, TE-pinctrl ja, Init 116/Stopp 21 Schritte` (mit SYSREG: `Init 119/Stopp 22`) – SYSREG wie in Task 1.
- **keine** Zeile mit `SMC failed` oder `PMU: PHY … fehlgeschlagen`.

Registervergleich (Nutzer, root):
```
! ssh -t user@172.16.42.1 'sudo cat /sys/kernel/debug/gs101-drm/dsim-regs > /tmp/dsim-regs-r19.txt'
```
```bash
scp user@172.16.42.1:/tmp/dsim-regs-r19.txt $S/
DATEI=$S/dsim-regs-r19.txt   # dann Registervergleich (RV)
wc -l $S/dsim-regs-r19.txt
```
Erwartet: 581 Zeilen (69 DSIM + 64 Bias + 448 D-PHY). Abweichungen höchstens in Status-Registern: DSIM `+0x0008`–`+0x001C` (LINK_STATUS0–3, MIPI_STATUS, DPHY_STATUS), `+0x0050` (INTSRC), `+0x0068` (FIFOCTRL), `+0x011C` (FIFO_STATUS), D-PHY `+0x0140`/`+0x0144` (PLL_STAT). Weicht ein Konfigurationsregister ab (z. B. `+0x0020`, `+0x004C`, `+0x0100`–`+0x0740`): stoppen und dem Nutzer melden – dann stimmt die Annahme „Bootloader-Zustand = Dump“ nicht und der Test in Task 2 vergleicht gegen falsche Werte.

Regression (Nutzer): 3× Power-Taste aus/an, Bild jedes Mal korrekt, `cat /sys/kernel/debug/gs101-drm/dsim` (root) zeigt `Zustand übernommen`, `Inits 0`, `Stopps 0`.

- [ ] **Schritt 10: Doku und Commit**

Logbuch-Eintrag (G9) mit Probe-Zeile, Anzahl Zeilen, Abweichungsliste. `CLAUDE.md` Status 5b „Task 3: r19 RAM-getestet, dsim-regs = Dump“. Ergebnisdatei `$S/dsim-regs-r19.txt` nach `docs/phase5/2026-10-13-dsim-regs-r19.txt` kopieren.
```bash
cd $R && cp $S/dsim-regs-r19.txt docs/phase5/2026-10-13-dsim-regs-r19.txt
git add logbuch.md CLAUDE.md docs/phase5 patches/pmaports && git commit -q -m "Phase 5b: r19 – DSIM-Ressourcen, dsim-regs gleich Bootloader-Dump" && git push -q
```

---

### Task 4: Display aus/an mit eigenem Stopp und eigener Init, r20

**Dateien:**
- Ändern: `linux/drivers/gpu/drm/gs101/gs101_dsim.c`
- Ändern: `linux/drivers/gpu/drm/gs101/gs101_decon.c`, `gs101_drm.h`
- Ändern: `linux/drivers/gpu/drm/panel/panel-samsung-s6e3fc3.c`
- Ändern: `pmaports/…/APKBUILD` (pkgrel 20), Patches

**Interfaces:**
- Verbraucht: alles aus Task 3; `init_ops`/`stop_ops`, `gs101_dsim_phy_power`
- Erzeugt:
  - `void gs101_decon_quiesce(struct drm_crtc *crtc)` (gs101_drm.h)
  - `static int gs101_dsim_run(struct gs101_dsim *dsim, const struct gs101_seq_op *ops, int n, const char *what)` (cmd_lock gehalten)
  - Encoder-Helfer `gs101_dsim_encoder_enable/disable`
  - Modulparameter `dsim_keep`
  - Zustandsprüfung in `gs101_dsim_transfer`

- [ ] **Schritt 1: DECON – Ruhe vor dem DSIM-Stopp**

In `gs101_drm.h` vor `#endif` ergänzen:
```c
struct drm_crtc;

/* Trigger maskieren und ein laufendes Bild abwarten (vor dem DSIM-Stopp) */
void gs101_decon_quiesce(struct drm_crtc *crtc);
```
In `gs101_decon.c` nach `#include <linux/io.h>` ergänzen: `#include <linux/iopoll.h>`. Nach `gs101_decon_atomic_disable` einfügen:
```c
/*
 * Vor dem DSIM-Stopp (gs101_dsim.c, Encoder-disable): kein neues Bild
 * auslösen und ein laufendes zu Ende gehen lassen. Der CRTC selbst wird
 * erst nach dem Encoder abgeschaltet (drm_atomic_helper_commit_modeset_disables).
 */
void gs101_decon_quiesce(struct drm_crtc *crtc)
{
	struct gs101_decon *decon = to_decon(crtc);
	bool active;

	gs101_decon_set_trigger(decon, false);
	if (read_poll_timeout(READ_ONCE, active, !active, 1000,
			      GS101_FRAME_TIMEOUT_MS * 1000, false,
			      decon->frame_active))
		dev_warn(decon->dev, "Abschalten: Bild läuft nach %u ms noch (Bildzähler %u)\n",
			 GS101_FRAME_TIMEOUT_MS, readl(decon->main + DECON_FRAME_COUNT));
}
```
In `gs101_decon_atomic_disable` nach `gs101_decon_finish(decon);` ergänzen:
```c
	/* das letzte Bild ist fertig oder verworfen; nichts läuft mehr (Ledger 5a) */
	WRITE_ONCE(decon->frame_active, false);
```

- [ ] **Schritt 2: DSIM – Ausführen der Abläufe**

In `gs101_dsim.c` nach `#include <drm/drm_mipi_dsi.h>` ergänzen:
```c
#include <drm/drm_modeset_helper_vtables.h>
```
Nach dem Modulparameter `lp_cmds` einfügen:
```c
static bool dsim_keep;
module_param(dsim_keep, bool, 0644);
MODULE_PARM_DESC(dsim_keep, "DSIM bei Display aus nie stoppen (Verhalten 5a, Notschalter Spec 5b 4.8)");
```
Nach `host_to_dsim` einfügen:
```c
static inline struct gs101_dsim *encoder_to_dsim(struct drm_encoder *encoder)
{
	return container_of(encoder, struct gs101_dsim, encoder);
}

static void __iomem *gs101_dsim_base(struct gs101_dsim *dsim, u8 region)
{
	switch (region) {
	case GS101_RG_DSIM:
		return dsim->regs;
	case GS101_RG_DPHY:
		return dsim->dphy;
	case GS101_RG_BIAS:
		return dsim->bias;
	default:
		return NULL;
	}
}

/* Führt einen Ablauf aus gs101_dsim_seq.c aus; bricht beim ersten Fehler ab */
static int gs101_dsim_run(struct gs101_dsim *dsim, const struct gs101_seq_op *ops,
			  int n, const char *what)
{
	const struct gs101_seq_op *op = ops;
	void __iomem *base;
	int i, ret = 0;
	u32 v;

	lockdep_assert_held(&dsim->cmd_lock);
	for (i = 0; i < n && !ret; i++) {
		op = &ops[i];
		if (op->region == GS101_RG_SYSREG) {
			if (dsim->sysreg)
				ret = regmap_update_bits(dsim->sysreg, op->off,
							 op->mask, op->val);
			continue;
		}
		base = gs101_dsim_base(dsim, op->region);
		if (WARN_ON(!base))
			return -EINVAL;
		switch (op->kind) {
		case GS101_OP_WRITE:
			writel(op->val, base + op->off);
			break;
		case GS101_OP_RMW:
			writel((readl(base + op->off) & ~op->mask) |
			       (op->val & op->mask), base + op->off);
			break;
		case GS101_OP_POLL:
			ret = readl_poll_timeout(base + op->off, v,
						 (v & op->mask) == op->val, 10,
						 GS101_SEQ_POLL_US);
			break;
		}
	}
	if (ret)
		dev_err(dsim->dev, "%s: Schritt %d (Bereich %u +0x%03x Maske 0x%08x Wert 0x%08x) fehlgeschlagen: %d\n",
			what, i - 1, op->region, op->off, op->mask, op->val, ret);
	return ret;
}

static void gs101_dsim_te_pins(struct gs101_dsim *dsim, bool on)
{
	int ret;

	if (!dsim->pins)
		return;
	ret = pinctrl_select_state(dsim->pins, on ? dsim->te_on : dsim->te_off);
	if (ret)
		dev_warn(dsim->dev, "TE-Pin %s: %d\n", on ? "an" : "aus", ret);
}
```

- [ ] **Schritt 3: DSIM – Zustand in `transfer()`**

`gs101_dsim_transfer` vollständig ersetzen durch:
```c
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

	guard(mutex)(&dsim->cmd_lock);
	/* gestoppt bzw. Init gescheitert: sofort Fehler, kein Registerzugriff */
	if (dsim->state == GS101_DSIM_OFF)
		return -ENODEV;
	if (dsim->state == GS101_DSIM_ERROR)
		return -EIO;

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
	return ret;
}
```

- [ ] **Schritt 4: DSIM – Encoder an/aus**

Vor `gs101_dsim_bind` einfügen:
```c
static void gs101_dsim_log_stop(struct gs101_dsim *dsim, int ret)
{
	u32 pll = readl(dsim->dphy + DPHY_PLL_CON(0));
	u32 stat = readl(dsim->dphy + DPHY_PLL_STAT0);
	u32 mc = readl(dsim->dphy + DPHY_MC_GNR_CON0);

	/* Nachweis „PLL und Lanes aus“, gelesen vor der Isolation (Abnahme 4) */
	if (dsim->stops == 1 || ret)
		dev_info(dsim->dev, "Stopp (%d): PLL_CON0 0x%08x PLL_STAT0 0x%08x MC_GNR_CON0 0x%08x\n",
			 ret, pll, stat, mc);
	else
		dev_dbg(dsim->dev, "Stopp (%d): PLL_CON0 0x%08x PLL_STAT0 0x%08x MC_GNR_CON0 0x%08x\n",
			ret, pll, stat, mc);
}

/*
 * Encoder an: läuft nach Panel-prepare (nur Versorgung) und vor
 * Panel-enable (Reset + Befehle), wie Androids dsim_encoder_enable.
 */
static void gs101_dsim_encoder_enable(struct drm_encoder *encoder,
				      struct drm_atomic_commit *state)
{
	struct gs101_dsim *dsim = encoder_to_dsim(encoder);
	int ret;

	guard(mutex)(&dsim->cmd_lock);
	/* übernommen: Hardware läuft schon (Handover, wie Android skip_init) */
	if (dsim->state == GS101_DSIM_ADOPTED || dsim->state == GS101_DSIM_ON)
		return;
	gs101_dsim_phy_power(dsim, true);
	ret = gs101_dsim_run(dsim, dsim->init_ops, dsim->n_init, "Init");
	dsim->inits++;
	if (ret) {
		dsim->init_errors++;
		dsim->state = GS101_DSIM_ERROR;
		gs101_dsim_dump(dsim, "Init fehlgeschlagen");
		return;
	}
	gs101_dsim_te_pins(dsim, true);
	dsim->state = GS101_DSIM_ON;
	if (dsim->inits == 1)
		dev_info(dsim->dev, "erste eigene Init: PLL_STAT0 0x%08x DPHY_STATUS 0x%08x CLK_CTRL 0x%08x\n",
			 readl(dsim->dphy + DPHY_PLL_STAT0),
			 readl(dsim->regs + DSIM_DPHY_STATUS),
			 readl(dsim->regs + DSIM_CLK_CTRL));
}

/*
 * Encoder aus: läuft nach Panel-disable (Sleep-In) und vor
 * Panel-unprepare (Reset, VCI aus). Danach: PLL aus, PHY isoliert.
 */
static void gs101_dsim_encoder_disable(struct drm_encoder *encoder,
				       struct drm_atomic_commit *state)
{
	struct gs101_dsim *dsim = encoder_to_dsim(encoder);
	int ret;

	if (dsim_keep)
		return;
	gs101_decon_quiesce(drm_crtc_from_index(encoder->dev, 0));

	guard(mutex)(&dsim->cmd_lock);
	if (dsim->state == GS101_DSIM_OFF)
		return;
	ret = gs101_dsim_run(dsim, dsim->stop_ops, dsim->n_stop, "Stopp");
	dsim->stops++;
	gs101_dsim_log_stop(dsim, ret);
	gs101_dsim_phy_power(dsim, false);
	gs101_dsim_te_pins(dsim, false);
	/* auch nach einem Fehler: die nächste Init beginnt mit Software-Reset */
	dsim->state = GS101_DSIM_OFF;
}

static const struct drm_encoder_helper_funcs gs101_dsim_encoder_helpers = {
	.atomic_enable = gs101_dsim_encoder_enable,
	.atomic_disable = gs101_dsim_encoder_disable,
};
```
In `gs101_dsim_bind` nach `dsim->encoder.possible_crtcs = …;` einfügen:
```c
	drm_encoder_helper_add(&dsim->encoder, &gs101_dsim_encoder_helpers);
```

- [ ] **Schritt 5: Panel – Reset nach `enable`**

In `panel-samsung-s6e3fc3.c`, Funktion `s6e3fc3_prepare`, die Zeilen
```c
	ctx->powered = true;
	usleep_range(10000, 11000);
	s6e3fc3_reset(ctx);
	return 0;
```
ersetzen durch:
```c
	ctx->powered = true;
	/*
	 * Nur Versorgung. Den Reset macht enable, wenn der DSIM die Lanes auf
	 * LP-11 hält (Android s6e3fc3_enable → exynos_panel_reset). Ab 5b ist
	 * der DSIM hier noch gestoppt.
	 */
	usleep_range(10000, 11000);
	return 0;
```
In `s6e3fc3_enable` den Zweig
```c
	} else {
		ret = s6e3fc3_init(ctx);
	}
```
ersetzen durch:
```c
	} else {
		s6e3fc3_reset(ctx);
		ret = s6e3fc3_init(ctx);
	}
```

- [ ] **Schritt 6: KUnit und W=1-Build**

Ausführen: KUnit (K) und W=1-Build (W).
Erwartet: 21/21; keine Warnungen, `exit=0`.

- [ ] **Schritt 7: Kernel-Commit und Paket r20**

```bash
cd $R/linux && git add -A && git commit -q -m "drm/gs101: DSIM stoppt bei Display aus und initialisiert sich selbst (PLL aus, PHY isoliert); Panel-Reset in enable (Phase 5b)"
```
Paketschritt (PK) mit `<N>` = 20, Inhalt „gs101-drm DSIM-Stopp/-Init bei Aus/An (5b)“.

- [ ] **Schritt 8: Boot mit r20 und Notschalter zuerst (Abnahme 2, 9a)**

G4–G8 mit r20. Dann sofort, vor dem ersten Aus/An (Nutzer):
```
! ssh -t user@172.16.42.1 'echo 1 | sudo tee /sys/module/gs101_drm/parameters/dsim_keep; sudo cat /sys/kernel/debug/gs101-drm/dsim | head -3'
```
Erwartet: `Zustand übernommen`, `Inits 0`. Nutzer: 2× Power-Taste aus/an → Bild korrekt. Dann:
```
! ssh -t user@172.16.42.1 'sudo cat /sys/kernel/debug/gs101-drm/dsim | head -3; echo 0 | sudo tee /sys/module/gs101_drm/parameters/dsim_keep'
```
Erwartet: weiterhin `übernommen`, `Inits 0`, `Stopps 0` (Notschalter wirkt; 5a-Verhalten mit Panel-Reset in `enable` funktioniert).

- [ ] **Schritt 9: Erstes eigenes Aus (Abnahme 4)**

Nutzer: Power-Taste (aus). Dann:
```bash
ssh user@172.16.42.1 'journalctl -k -b --no-pager | grep -E "gs101-dsim|s6e3fc3" | tail -4'
```
Erwartet: `Stopp (0): PLL_CON0 0x00000202 PLL_STAT0 0x00000000 MC_GNR_CON0 0x00000000` und `s6e3fc3 …: aus: … Power-Mode 0x08`. Danach Nutzer:
```
! ssh -t user@172.16.42.1 'sudo cat /sys/kernel/debug/gs101-drm/dsim | head -3; sudo cat /sys/kernel/debug/gs101-drm/dsim-regs > /tmp/dsim-regs-r20-aus.txt'
```
Erwartet: `Zustand aus`, `Stopps 1`; die Datei endet mit `# D-PHY isoliert …`. Datei holen (`scp … $S/`); sie zeigt die DSIM-Reset-Werte – im Logbuch die Register notieren, die sich vom Dump unterscheiden (Registervergleich RV).

- [ ] **Schritt 10: Erstes eigenes An und Registervergleich (Abnahme 3)**

Nutzer: Power-Taste (an), entsperren. Bild muss fehlerfrei sein (Urteil des Nutzers). Dann:
```bash
ssh user@172.16.42.1 'journalctl -k -b --no-pager | grep -E "gs101-dsim|s6e3fc3|kein Bildende|DSI-Senden" | tail -5'
```
Erwartet: `erste eigene Init: PLL_STAT0 0x00000001 …`, `s6e3fc3 …: an: ID … (3), Power-Mode 0x9c` (oder `0x9d`) ohne Fehlerzeilen. Dann Nutzer:
```
! ssh -t user@172.16.42.1 'sudo cat /sys/kernel/debug/gs101-drm/dsim-regs > /tmp/dsim-regs-r20-an.txt'
```
```bash
scp user@172.16.42.1:/tmp/dsim-regs-r20-an.txt $S/ && DATEI=$S/dsim-regs-r20-an.txt   # Registervergleich (RV)
```
Erwartet: Abweichungen nur in den Status-Registern aus Task 3, Schritt 9, und in Registern, die die CAL nicht schreibt (Spec 5b Abschnitt 3: VIDEO_TIMER `+0x0090`, BIST `+0x0094`, `+0x00AC`, PLL_GUARD_TIMER `+0x0100`, VFP_DETAIL `+0x0108`, VT_HTIMING `+0x0110`/`+0x0114`, D-PHY-Bereich `+0x03E0`–`+0x07F4` außerhalb der Tabelle). Jede Abweichung ins Logbuch. Weicht ein Register aus der Tabelle in Spec Abschnitt 3 ab: stoppen, Ursache suchen (Ruling).

- [ ] **Schritt 11: Strom bei Display aus (Abnahme 4)**

Nutzer: Power-Taste (aus). Agent:
```bash
ssh user@172.16.42.1 'systemd-run --user --unit=strom-5b sh ~/stromkurz.sh'
```
Nutzer: Kabel innerhalb von 30 s ziehen, etwa 3 Minuten warten, einstecken, aufwecken, entsperren, „Developer“. Auswerten:
```bash
scp user@172.16.42.1:/tmp/stromkurz.log $S/strom-r20-aus.log
awk '$1 ~ /:/ && $4 == 0 { s += ($2 < 0 ? -$2 : $2); n++ } END { printf "%d Werte, Mittel %.0f mA\n", n, s / n / 1000 }' $S/strom-r20-aus.log
```
Erwartet: **Mittel ≤ 243 mA** (r18). Differenz zu 243 mA ins Logbuch.

- [ ] **Schritt 12: 20 Zyklen mit Helligkeitsschleife und Leseschleife (Abnahme 5, Review-Fokus 1 und 5)**

Nutzer startet beide Schleifen in eigenen Terminals:
```
! ssh -t user@172.16.42.1 'for i in $(seq 1 120); do echo $((RANDOM % 2044 + 4)) | sudo tee /sys/class/backlight/s6e3fc3/brightness >/dev/null; sleep 0.5; done; echo fertig'
```
```
! ssh -t user@172.16.42.1 'for i in $(seq 1 120); do sudo cat /sys/kernel/debug/gs101-drm/dsim-regs >/dev/null; sudo cat /sys/kernel/debug/gs101-drm/dsim >/dev/null; sleep 0.5; done; echo fertig'
```
Währenddessen und danach insgesamt 20× Power-Taste aus/an (jeweils warten, bis das Bild da ist). Dann:
```bash
ssh user@172.16.42.1 'journalctl -k -b --no-pager | grep -c "Stopp ("; journalctl -k -b --no-pager | grep -c "s6e3fc3.*: an:"; journalctl -k -b --no-pager | grep -E "fehlgeschlagen|DSI-Senden hängt|keine DSI-Antwort|kein Bildende|Bild läuft nach|TE-Pin" | tail -5'
```
Erwartet: Beide Schleifen enden mit `fertig`; ≥ 20 `an:`-Zeilen; keine Fehlerzeilen. `dsim` zeigt bei eingeschaltetem Display `Inits` = `Stopps` (jeder Stopp, auch der erste aus `übernommen`, wird von einer Init gefolgt) und `Fehler 0`. Nutzer: Bild nach jedem Einschalten korrekt, Helligkeit nach dem letzten Einschalten wie zuletzt eingestellt, Touch funktioniert.

- [ ] **Schritt 13: Abschalten durch Phosh-Leerlauf (Review-Fokus 2)**

```bash
ssh user@172.16.42.1 'DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus gsettings set org.gnome.desktop.session idle-delay 30'
```
Nutzer: Gerät 60 s nicht berühren → Bildschirm geht aus. Dann Power-Taste → Bild an. Prüfen wie in Schritt 12 (Zähler `Stopp (` um 1 gestiegen, keine Fehlerzeilen). Danach zurücksetzen:
```bash
ssh user@172.16.42.1 'DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus gsettings set org.gnome.desktop.session idle-delay 300'
```

- [ ] **Schritt 14: Leistung und Stillstand (Abnahme 6)**

```bash
ssh user@172.16.42.1 'a=$(cat /sys/bus/platform/devices/1c300000.display-controller/frame_count); sleep 10; b=$(cat /sys/bus/platform/devices/1c300000.display-controller/frame_count); echo "Stillstand: $((b - a)) Bilder"'
ssh user@172.16.42.1 'XDG_RUNTIME_DIR=/run/user/$(id -u) WAYLAND_DISPLAY=wayland-0 timeout 120 glmark2-es2-wayland --fullscreen 2>&1 | tail -3'
```
Erwartet: `Stillstand: 0 Bilder` (Gerät dabei nicht berühren); glmark2-Score ≥ 488, keine GPU-Fehler (`journalctl -k -b | grep -ci panfrost.*fault` = 0).

- [ ] **Schritt 15: Doku und Commit**

Logbuch (G9) mit allen Messwerten, Abweichungsliste der Register (an/aus), Strom. `cp $S/dsim-regs-r20-an.txt $S/dsim-regs-r20-aus.txt docs/phase5/` (Dateinamen mit Präfix `2026-10-13-`). `CLAUDE.md` Status 5b „Task 4: r20, eigenes Aus/An läuft, Display aus <X> mA“.
```bash
cd $R && git add logbuch.md CLAUDE.md docs/phase5 patches/pmaports && git commit -q -m "Phase 5b: r20 – eigenes DSIM-Aus/An, PLL aus bei Display aus" && git push -q
```

---

### Task 5: Rettung nach DSI-Hänger, Panel-Diagnose, kleine Panel-Punkte, r21

**Dateien:**
- Ändern: `linux/drivers/gpu/drm/gs101/gs101_dsim.c`, `gs101_decon.c`, `gs101_drm.h`
- Ändern: `linux/drivers/gpu/drm/panel/panel-samsung-s6e3fc3.c`
- Ändern: `pmaports/…/APKBUILD` (pkgrel 21), Patches

**Interfaces:**
- Verbraucht: Zustände, `cmd_lock`, Encoder aus Task 4
- Erzeugt: `unsigned int gs101_decon_frames(struct drm_crtc *crtc)`; debugfs `gs101-drm/recover`; Panel-debugfs `…/DSI-1/panel/status`

- [ ] **Schritt 1: DECON – Bildzähler für die Rettung**

In `gs101_drm.h` nach der Deklaration von `gs101_decon_quiesce` ergänzen:
```c
/* „Bildende“-Zähler (IRQ), für die Rettung im DSIM */
unsigned int gs101_decon_frames(struct drm_crtc *crtc);
```
In `gs101_decon.c` nach `gs101_decon_quiesce` einfügen:
```c
unsigned int gs101_decon_frames(struct drm_crtc *crtc)
{
	return READ_ONCE(to_decon(crtc)->frame_dones);
}
```

- [ ] **Schritt 2: DSIM – Rettung**

In `gs101_dsim.c` nach `#include <linux/seq_file.h>` ergänzen: `#include <linux/workqueue.h>`; nach `#include <drm/drm_bridge.h>`: `#include <drm/drm_atomic_helper.h>`. Nach den `#define GS101_DSIM_RX_TIMEOUT_US …` ergänzen:
```c
/* Rettung nach DSI-Hänger (Spec 5b 4.5) */
#define GS101_DSIM_RECOVER_GAP		(10 * HZ)
#define GS101_DSIM_RECOVER_STREAK	3
```
In `struct gs101_dsim` nach `unsigned int init_errors;` ergänzen:
```c
	struct work_struct recover_work;
	unsigned long next_recover;	/* jiffies: frühestens wieder retten */
	unsigned int recover_frames;	/* DECON-Bildende-Zähler bei der letzten Rettung */
	unsigned int recover_streak;	/* Rettungen ohne Bild dazwischen */
	unsigned int recoveries;
```
Vor `gs101_dsim_dump` einfügen:
```c
/*
 * DSI-Hänger: ein komplettes Aus/An wie Androids exynos_recovery. Immer im
 * Work-Item, nie im Commit selbst – der hält die Modeset-Locks, die
 * suspend/resume brauchen. Ist das Display aus, stellt resume genau diesen
 * Zustand wieder her (es geht also nicht an).
 */
static void gs101_dsim_recover_work(struct work_struct *work)
{
	struct gs101_dsim *dsim = container_of(work, struct gs101_dsim, recover_work);
	struct drm_device *drm = dsim->encoder.dev;
	struct drm_atomic_commit *state;
	int ret;

	/* beim Herunterfahren nicht wieder einschalten */
	if (!drm || system_state != SYSTEM_RUNNING)
		return;
	dev_warn(dsim->dev, "Rettung: Anzeige aus und wieder an\n");
	state = drm_atomic_helper_suspend(drm);
	if (IS_ERR(state)) {
		dev_err(dsim->dev, "Rettung: Ausschalten fehlgeschlagen: %pe\n", state);
		return;
	}
	ret = drm_atomic_helper_resume(drm, state);
	scoped_guard(mutex, &dsim->cmd_lock)
		dsim->recoveries++;
	dev_info(dsim->dev, "Rettung fertig (%d)\n", ret);
}

/* cmd_lock gehalten; @forced (debugfs) umgeht Abstand und Folgezähler */
static void gs101_dsim_request_recover(struct gs101_dsim *dsim, bool forced)
{
	struct drm_device *drm = dsim->encoder.dev;
	unsigned int frames;

	lockdep_assert_held(&dsim->cmd_lock);
	if (!drm)
		return;		/* noch nicht gebunden (Panel-Probe) */
	frames = gs101_decon_frames(drm_crtc_from_index(drm, 0));
	if (!forced) {
		if (time_before(jiffies, dsim->next_recover))
			return;
		if (frames != dsim->recover_frames)
			dsim->recover_streak = 0;
		if (dsim->recover_streak >= GS101_DSIM_RECOVER_STREAK) {
			dev_err_ratelimited(dsim->dev,
				"%u Rettungen ohne Bild dazwischen: keine weitere\n",
				dsim->recover_streak);
			return;
		}
	}
	dsim->recover_streak++;
	dsim->recover_frames = frames;
	dsim->next_recover = jiffies + GS101_DSIM_RECOVER_GAP;
	schedule_work(&dsim->recover_work);
}
```
Da `gs101_dsim_dump` danach steht und `gs101_dsim_send` die Rettung anfordert: In `gs101_dsim_send` den Fehlerzweig
```c
err:
	gs101_dsim_dump(dsim, "DSI-Senden hängt");
	return ret;
```
ersetzen durch:
```c
err:
	gs101_dsim_dump(dsim, "DSI-Senden hängt");
	gs101_dsim_request_recover(dsim, false);
	return ret;
```
debugfs `recover` – direkt nach `gs101_dsim_request_recover` (also ebenfalls vor `gs101_dsim_dump`) einfügen:
```c
static ssize_t gs101_dsim_recover_write(struct file *file, const char __user *ubuf,
					size_t len, loff_t *ppos)
{
	struct gs101_dsim *dsim = file->private_data;
	bool go;
	int ret;

	ret = kstrtobool_from_user(ubuf, len, &go);
	if (ret)
		return ret;
	if (go) {
		guard(mutex)(&dsim->cmd_lock);
		gs101_dsim_request_recover(dsim, true);
	}
	return len;
}

static const struct file_operations gs101_dsim_recover_fops = {
	.owner = THIS_MODULE,
	.open = simple_open,
	.write = gs101_dsim_recover_write,
	.llseek = noop_llseek,
};
```
In `gs101_dsim_show` nach der Zeile `Stopps` ergänzen:
```c
	seq_printf(s, "Rettungen    %u (in Folge %u)\n", dsim->recoveries, dsim->recover_streak);
```
Im Probe nach `platform_set_drvdata(pdev, dsim);` ergänzen:
```c
	INIT_WORK(&dsim->recover_work, gs101_dsim_recover_work);
	dsim->next_recover = jiffies;
```
und nach `debugfs_create_devm_seqfile(dev, "dsim-regs", …);`:
```c
	debugfs_create_file("recover", 0200, gs101_debugfs_root, dsim,
			    &gs101_dsim_recover_fops);
```
Reihenfolge in der Datei danach: … `gs101_dsim_map`, `gs101_dsim_recover_work`, `gs101_dsim_request_recover`, `gs101_dsim_recover_write` + `gs101_dsim_recover_fops`, `gs101_dsim_dump`, `gs101_dsim_wait_fifo`, `gs101_dsim_send` … – `request_recover` steht so vor seinen Aufrufern `send` und `recover_write`.

- [ ] **Schritt 3: Panel – Status in debugfs, Helligkeit 0, `powered`-Prüfung, Probe-Reihenfolge**

In `panel-samsung-s6e3fc3.c` nach `#include <linux/backlight.h>` ergänzen: `#include <linux/debugfs.h>`; nach `#include <linux/regulator/consumer.h>`: `#include <linux/seq_file.h>`.

In `struct s6e3fc3` die Zeile `bool on;		/* initialisiert: Befehle erlaubt */` ersetzen durch `bool on;		/* Panel zeigt Bild: Befehle wie Helligkeit erlaubt */` und nach `int bl_sent;` ergänzen:
```c
	u8 id[3];		/* zuletzt gelesene Panel-ID */
	u8 power_mode;		/* zuletzt gelesener Power-Mode */
	const char *state_when;	/* wann gelesen („Übernahme“, „an“, „aus“) */
```
In `s6e3fc3_log_state` vor `dev_info(…)` ergänzen:
```c
	memcpy(ctx->id, id, sizeof(ctx->id));
	ctx->power_mode = mode;
	ctx->state_when = when;
```
In `s6e3fc3_disable` die Zeile `s6e3fc3_log_state(ctx, "aus");` ersetzen durch:
```c
	scoped_guard(mutex, &ctx->lock)
		s6e3fc3_log_state(ctx, "aus");
```
In `s6e3fc3_enable` direkt nach `mutex_lock(&ctx->lock);` einfügen:
```c
	if (!ctx->powered) {
		mutex_unlock(&ctx->lock);
		dev_err(&ctx->dsi->dev, "Einschalten ohne Versorgung (prepare fehlte)\n");
		return -EINVAL;
	}
```
In `s6e3fc3_bl_update_status` die Zeilen
```c
	int level = backlight_get_brightness(bl);
	int ret;

	if (level > 0 && level < S6E3FC3_BL_MIN)
		level = S6E3FC3_BL_MIN;
```
ersetzen durch:
```c
	/* Werte < 4 als 4 (Spec 5a 4.3) – auch 0: das Panel kennt kein „aus“ per 0x51 */
	int level = max(backlight_get_brightness(bl), S6E3FC3_BL_MIN);
	int ret;
```
Vor `s6e3fc3_get_modes` einfügen:
```c
static int s6e3fc3_status_show(struct seq_file *s, void *data)
{
	struct s6e3fc3 *ctx = s->private;

	guard(mutex)(&ctx->lock);
	seq_printf(s, "Zustand     %s\n", ctx->adopted ? "übernommen" :
		   ctx->on ? "an" : ctx->powered ? "versorgt" : "aus");
	seq_printf(s, "ID          %02x %02x %02x\n", ctx->id[0], ctx->id[1], ctx->id[2]);
	seq_printf(s, "Power-Mode  0x%02x (%s)\n", ctx->power_mode,
		   ctx->state_when ?: "-");
	seq_printf(s, "Helligkeit  %d gesendet, %d eingestellt\n", ctx->bl_sent,
		   ctx->bl->props.brightness);
	return 0;
}
DEFINE_SHOW_ATTRIBUTE(s6e3fc3_status);

/* liegt unter /sys/kernel/debug/dri/<n>/DSI-1/panel/ (Panel-Bridge) */
static void s6e3fc3_debugfs_init(struct drm_panel *panel, struct dentry *root)
{
	debugfs_create_file("status", 0444, root, to_s6e3fc3(panel),
			    &s6e3fc3_status_fops);
}
```
In `s6e3fc3_panel_funcs` nach `.get_modes = s6e3fc3_get_modes,` ergänzen: `.debugfs_init = s6e3fc3_debugfs_init,`.

Probe-Reihenfolge: In `s6e3fc3_probe` den Block von `/*\n\t * Übernahme: Referenzen jetzt nehmen` bis einschließlich `ctx->powered = true;` ersetzen durch:
```c
	/* logisch 0 = nicht im Reset = Pin high, wie vom Bootloader gesetzt */
	ctx->reset = devm_gpiod_get(dev, "reset", GPIOD_OUT_LOW);
	if (IS_ERR(ctx->reset))
		return dev_err_probe(dev, PTR_ERR(ctx->reset), "reset-gpios fehlt\n");

	/*
	 * Übernahme: Referenzen jetzt nehmen – bevor gs101-drm simpledrm
	 * verdrängt, das als letzter Nutzer sonst VCI abschalten würde. Erst
	 * nach dem Holen der Reset-GPIO: Ein Defer danach ließe VCI sonst kurz
	 * fallen.
	 */
	ret = regulator_enable(ctx->vddi);
	if (ret)
		return ret;
	ret = regulator_enable(ctx->vci);
	if (ret)
		goto err_vddi;
	ctx->powered = true;
```

- [ ] **Schritt 4: KUnit und W=1-Build**

Ausführen: KUnit (K) und W=1-Build (W).
Erwartet: 21/21; keine Warnungen, `exit=0`. Typische Fehlerquelle: Funktionsreihenfolge (siehe Ende von Schritt 2).

- [ ] **Schritt 5: Kernel-Commit und Paket r21**

```bash
cd $R/linux && git add -A && git commit -q -m "drm/gs101: Rettung nach DSI-Hänger (suspend/resume, debugfs recover); drm/panel: s6e3fc3 Status-debugfs, Helligkeit 0 → 4, Probe-Reihenfolge (Phase 5b)"
```
Paketschritt (PK) mit `<N>` = 21, Inhalt „gs101-drm Rettung, Panel-Diagnose (5b)“.

- [ ] **Schritt 6: Boot mit r21, Panel-Status**

G4–G8 mit r21. Nutzer:
```
! ssh -t user@172.16.42.1 'sudo sh -c "cat /sys/kernel/debug/dri/*/DSI-1/panel/status; head -6 /sys/kernel/debug/gs101-drm/dsim"'
```
Erwartet: `Zustand übernommen`, ID wie im Journal (`Übernahme: ID …`), `Power-Mode 0x9c (Übernahme)` oder `0x9d`, `Rettungen 0`.

- [ ] **Schritt 7: Helligkeit 0**

```
! ssh -t user@172.16.42.1 'echo 0 | sudo tee /sys/class/backlight/s6e3fc3/brightness; sudo sh -c "grep Helligkeit /sys/kernel/debug/dri/*/DSI-1/panel/status"; echo 1023 | sudo tee /sys/class/backlight/s6e3fc3/brightness'
```
Erwartet: `Helligkeit  4 gesendet, 0 eingestellt`; Bild sehr dunkel, aber sichtbar (Nutzer); danach wieder normal.

- [ ] **Schritt 8: Ein Aus/An mit Panel-Status**

Nutzer: Power-Taste aus, Status lesen (wie Schritt 6) → `Zustand aus`, `Power-Mode 0x08 (aus)`; Power-Taste an → `Zustand an`, `Power-Mode 0x9c (an)` bzw. `0x9d`.

- [ ] **Schritt 9: Rettung bei Display an (Abnahme 7)**

```
! ssh -t user@172.16.42.1 'echo 1 | sudo tee /sys/kernel/debug/gs101-drm/recover; sleep 3; sudo head -4 /sys/kernel/debug/gs101-drm/dsim'
```
Erwartet: Bildschirm geht kurz aus und wieder an, Bild korrekt (Nutzer). Journal:
```bash
ssh user@172.16.42.1 'journalctl -k -b --no-pager | grep -E "Rettung|Stopp \(|erste eigene" | tail -4'
```
zeigt `Rettung: Anzeige aus und wieder an` und `Rettung fertig (0)`; `dsim` zeigt `Rettungen 1`.

- [ ] **Schritt 10: Rettung mehrfach (Abstand und Folgezähler gelten nur ohne Zwang)**

Dreimal im Abstand von 15 s `echo 1 > …/recover` wie in Schritt 9 → jedes Mal Bild zurück, `Rettungen 4`. (Zwang umgeht die Sperre; das automatische Auslösen durch DSI-Hänger ist absichtlich nicht künstlich provozierbar.)

- [ ] **Schritt 11: Rettung bei Display aus (Review-Fokus 4)**

Nutzer: Power-Taste (aus). Dann:
```
! ssh -t user@172.16.42.1 'echo 1 | sudo tee /sys/kernel/debug/gs101-drm/recover; sleep 5; sudo head -2 /sys/kernel/debug/gs101-drm/dsim'
```
Erwartet: Bildschirm **bleibt aus** (Nutzer schaut hin), `Zustand aus`. Journal zeigt `Rettung fertig (0)` ohne neues `an:` des Panels. Danach Power-Taste → Bild an, korrekt.

- [ ] **Schritt 12: Kurze Regression**

5× Aus/An per Power-Taste, dann Fehlerprüfung wie Task 4, Schritt 12 (letzter Befehl). Erwartet: keine Fehlerzeilen.

- [ ] **Schritt 13: Doku und Commit**

Logbuch (G9). `CLAUDE.md` Status 5b „Task 5: r21, Rettung + Panel-Status“.
```bash
cd $R && git add logbuch.md CLAUDE.md patches/pmaports && git commit -q -m "Phase 5b: r21 – Rettung nach DSI-Hänger, Panel-Status" && git push -q
```

---

### Task 6: Abnahme, Flashen, Abschluss-Doku

**Dateien:**
- Ändern: `logbuch.md`, `CLAUDE.md`, `docs/roadmap.md`, `.claude/skills/oriole-ui/SKILL.md`, `patches/pmaports/`, Ledger `docs/phase5/2026-10-13-phase5b-ledger.md`

- [ ] **Schritt 1: Stabilität (Abnahme 8)**

r21 per RAM-Boot (falls nicht mehr aktiv: G7–G8). Vorher und nachher:
```bash
ssh user@172.16.42.1 'grep -E "CmaTotal|CmaFree" /proc/meminfo; journalctl -k -b --no-pager | grep -c -E "kein Bildende|DSI-Senden hängt|keine DSI-Antwort|DECON-Fehler|fehlgeschlagen|Bild läuft nach|Rettung:"'
```
Nutzer: etwa 15 Minuten normal benutzen (Apps, App-Übersicht, Tastatur, mehrfach aus/an, Phosh-Leerlauf). Die Dauer bestimmt der Nutzer; eine Verkürzung wird im Ledger als Ruling vermerkt.
Erwartet: Fehlerzähler nachher = Zähler vorher (die Zwangsrettungen aus Task 5 zählen nur, wenn derselbe Boot läuft – dann Differenz 0); `CmaFree` ohne stetigen Abfall.

- [ ] **Schritt 2: Notbremse (Abnahme 9b)**

Wie in 5a: Nutzer
```
! ssh -t user@172.16.42.1 'printf "blacklist gs101_drm\nblacklist panel_samsung_s6e3fc3\n" | sudo tee /etc/modprobe.d/gs101-drm-aus.conf && sudo systemctl reboot --reboot-argument=bootloader'
```
Dann `fastboot stage $S/r21/vendor_boot.img && fastboot boot $S/r21/boot.img`. Prüfen:
```bash
ssh user@172.16.42.1 'lsmod | grep -c gs101_drm; ls /sys/class/drm/ | grep -c Unknown-1'
```
Erwartet: `0` und `1`; Phosh läuft auf simpledrm. Danach Nutzer: `! ssh -t user@172.16.42.1 'sudo rm /etc/modprobe.d/gs101-drm-aus.conf'`.

- [ ] **Schritt 3: Neustart und Ausschalten aus Display aus (Review-Fokus 3)**

- (a) r21 per RAM-Boot (G7–G8). Display aus per Power-Taste, warten, bis `Stopp (` im Journal steht. Nutzer: `! ssh -t user@172.16.42.1 sudo reboot`. Erwartet: Google-Logo erscheint, pmOS (r18 geflasht) startet mit Bild.
- (b) r21 per RAM-Boot. Display aus. Nutzer: `! ssh -t user@172.16.42.1 sudo poweroff`. Erwartet: Gerät ist aus; Einschalten per Power-Taste bootet mit Logo und Bild.
- (c) r21 per RAM-Boot. Display an. Nutzer: `sudo reboot` per SSH. Erwartet: wie (a).

- [ ] **Schritt 4: Abnahme-Tabelle und Flash-Freigabe**

Dem Nutzer eine Tabelle der Abnahmekriterien 0–9 (Spec 5b, Abschnitt 5) mit Messwert, Erwartung und ✅/❌ zeigen.
- **Nur wenn alle ✅:** Freigabe einholen („r21 dauerhaft flashen?“).
- Mit Freigabe: Nutzer bootet in den Bootloader (`sudo systemctl reboot --reboot-argument=bootloader`), dann:
  ```bash
  fastboot getvar current-slot   # muss a sein
  fastboot flash boot_a $S/r21/boot.img && fastboot flash vendor_boot_a $S/r21/vendor_boot.img && fastboot reboot
  ```
- Nach dem Start: `ssh user@172.16.42.1 'uname -v'` → `#22-postmarketOS`; Phosh läuft auf `DSI-1`; einmal Aus/An.
- Wurden nach r21 noch Fixes nötig, gilt die zuletzt abgenommene pkgrel statt 21.

- [ ] **Schritt 5: Dokumentation**

- `CLAUDE.md`:
  - Status: Phase 5b ✅ mit Messwerten (Display aus <X> mA statt 243), „Kernel r21 geflasht“, nächster Schritt Phase 5c
  - Fakten Kernel: `7.3-r21`, Patches 0006–0008 enthalten 5b
  - Fakten Anzeige: DSIM-Zustände (`übernommen`/`an`/`aus`/`fehler`), Notschalter `gs101_drm.dsim_keep=1` (Datei `/etc/modprobe.d/gs101-drm.conf` mit `options gs101_drm dsim_keep=1`), debugfs `dsim`, `dsim-regs`, `recover`, Panel-Status `/sys/kernel/debug/dri/*/DSI-1/panel/status`, SYSREG-Ergebnis aus Task 1
- `.claude/skills/oriole-ui/SKILL.md`, Abschnitt „Anzeige (gs101-drm)“ ergänzen:
  - „Bild schwarz nach Aus/An“: zuerst `sudo cat /sys/kernel/debug/gs101-drm/dsim` (Zustand `fehler`? Journal `Init: Schritt …`), Panel-Status; Notschalter `dsim_keep=1` zur Laufzeit (`echo 1 | sudo tee /sys/module/gs101_drm/parameters/dsim_keep`), dann aus/an
  - Rettung von Hand: `echo 1 | sudo tee /sys/kernel/debug/gs101-drm/recover`
  - Registervergleich: `dsim-regs` + awk-Befehl (RV)
- `docs/roadmap.md`: Zeile 5b ✅ mit Datum und Ergebnis; „Stand“ oben aktualisieren.
- Logbuch-Eintrag zur Abnahme.
- Patches exportieren und alles committen:
  ```bash
  cd $R && find patches/pmaports -name "*.patch" -delete && git -C pmaports format-patch -q origin/main..HEAD -o "$PWD/patches/pmaports/"
  git add -A CLAUDE.md docs .claude/skills/oriole-ui logbuch.md patches/pmaports && git commit -q -m "Phase 5b abgeschlossen: DSIM/D-PHY selbst initialisiert, r21 geflasht" && git push -q
  ```
