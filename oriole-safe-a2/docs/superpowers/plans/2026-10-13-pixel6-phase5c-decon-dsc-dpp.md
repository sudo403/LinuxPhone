# Phase 5c: DECON, DSC und DPP selbst initialisieren – Umsetzungsplan

> **Für ausführende Agenten:** PFLICHT-UNTERSKILL: superpowers:subagent-driven-development (empfohlen) oder superpowers:executing-plans, Task für Task. Schritte sind Checkboxen (`- [ ]`). Geräteschritte (RAM-Boot, Flashen, Messungen, Power-Taste) führt der Koordinator zusammen mit dem Nutzer aus, nicht ein Subagent.

**Ziel:** `gs101-drm` stoppt bei „Display aus“ den DECON0 und setzt DECON0, DSC0/1 und DPU_DMA/DPP L0 per Software-Reset zurück. Bei „Display an“ baut er alles selbst wieder auf. Beim Boot bleibt die Übernahme des Bootloader-Zustands.

**Architektur:** Der Ablauf-Ausführer aus 5b wird zu `gs101_seq.{h,c}` (gemeinsam für DSIM, DECON, DPP, eigener KUnit-Test). Die DECON- und DPP-Abläufe entstehen als reine Daten in `gs101_decon_seq.c` nach Android `cal_9845/decon_reg.c` und `dpp_reg.c`. KUnit spielt sie gegen ein Registermodell mit den **gemessenen** Reset-Werten ab und vergleicht jedes Konfigurationsregister mit dem Bootloader-Dump. Ein Vergiftungslauf prüft dabei, dass die Init an keinem Reset-Wert hängt. Die Abläufe laufen so: `gs101_decon.c` stoppt und setzt im CRTC-`atomic_disable` zurück und initialisiert im CRTC-`atomic_enable`; gestartet wird bei jedem Commit im `atomic_flush`. `gs101_dpp.c` setzt in `atomic_disable` zurück (über `drm_atomic_helper_disable_planes_on_crtc`) und initialisiert beim nächsten `atomic_update`.

**Technik:** Linux 7.3-rc6 (`tensor-master` `e8f42849` + lokale Patches 0001–0008), DRM-Atomic, KUnit (arm64/QEMU), pmbootstrap 3.12.0.

**Spec:** `docs/superpowers/specs/2026-10-13-pixel6-phase5c-decon-dsc-dpp-design.md`

**Maßgeblicher Code: `docs/phase5/2026-10-13-phase5c-spike.patch`.** Den Patch hat der Koordinator vor dem Plan auf dem Baurechner gebaut und geprüft: KUnit 35/35, W=1 ohne Warnungen, Gegenprobe des Vergiftungslaufs (ein RMW statt Schreiben bei `OF_TH_TYPE` lässt genau `gs101_test_decon_poison` scheitern). Grundlage ist der Kernel-Baum r22 (Baurechner `52c66d317`, Laptop `b564dca3b`, Inhalt gleich). Die Tasks wenden ihn dateiweise an (`git apply --include=…`); nur das `Makefile` wird von Hand geändert. Abschreiben ist nicht nötig, in 5b gab es dabei einen Zeilenversatz. Weicht ein Task vom Patch ab, ist das ein Ruling und kommt ins Ledger.

## Globale Vorgaben

**Projektregeln:**
- **Rechner:** Code im Kernel-Baum des Laptops x1 (`R=~/Projekte/pixel6`, `$R/linux`). **Gebaut wird immer auf dem Baurechner** (Nutzerwunsch, 24 Kerne): KUnit, W=1, Kernel-Commit, Paketbau, pmaports-Commit (`RA=~/Projekte/Pixel6`, Zweig `local/x1-akku`). Zugang per Schlüssel, Kurzform `ar` (Funktion, siehe „Befehle“). Auf dem Baurechner ist die Login-Shell **zsh**: `${PIPESTATUS[…]}` gibt es dort nicht, deshalb `; echo exit=$?`.
- **Handy** am Laptop, Kurzform `ph` (Funktion). sudo führt der Koordinator selbst aus: `ph "echo <PIN> | sudo -S -p '' <befehl>"`. Die PIN fragt er beim Nutzer nach und speichert sie nirgends, weder in Dateien noch im Gedächtnis noch im Logbuch. Die Power-Taste, Urteile über das Bild und Kabel ziehen/stecken übernimmt der Nutzer.
- Privat: **nichts upstream**, im pmaports-Klon nie `git push`. Kernel-Änderungen kommen als `local:`-Patches in pmaports; danach `patches/pmaports/` neu exportieren (auf dem Laptop, siehe SR).
- Schreibende Gerätebefehle (`fastboot flash/erase`) nur nach ausdrücklicher Freigabe. RAM-Boot (`fastboot stage`/`boot`) schreibt nicht.
- Jeder Geräteversuch kommt ins `logbuch.md`. Nach jedem Task den Abschnitt „Status“ in `CLAUDE.md` aktualisieren und das Pixel6-Repo pushen (vom Laptop).
- **Bauen:** auf dem Baurechner in der tmux-Sitzung `pixel6-build`, Fenster 0, Bereich 0 = Befehle, Bereich 1 = `pmbootstrap log`. Immer `pmbootstrap build --lax`. Kernelbau ≈ 1–7 min; dem Nutzer vorher sagen, dass der Fortschritt im Log-Bereich zu sehen ist.
- **`/dev/mem` auf dem Handy:** niemals PMU (`0x1746xxxx`), SysMMU DPU (`0x1C10_0000`…) oder CMU_DISP (`0x1C20_0000`). In 5c ist kein `/dev/mem` nötig; Register liest debugfs.
- **Stolperfalle Module:** Ein Neustart nach einem RAM-Boot startet den geflashten r22 – mit den Modulen des RAM-gebooteten Pakets auf dem Rootfs. Dann gibt es kein Bild (Google-Logo bleibt), SSH geht aber. Abhilfe: erneut RAM-booten.

**Treiber-Konstanten (Spec 5c, Abschnitt 3; alle im Patch):**
- Bootloader statt CAL: SRAM_EN_OF_PRI_0 **0x1111**, PRI_1 **0**; Urgent/DTA **aus** (6 Register 0); WIN5 FUNC_CON_0 **0x102** (Kopieren), FUNC_CON_1 **0**; DSC PPS16_19 **0x020001B4**; DSC_CONTROL_0 **0xE**; RDMA_IRQ **0**, DPP_COM_IRQ_MASK/CON **0**; RECOVERY **0x001339E0**, DEADLOCK **0x03D487A1**
- TRIG_CON-Ruhewert **0x3070**; INT_EN **0x3011**, INT_EN_EXTRA **0x11**
- Zeiten: Warteschritt ≤ 2 ms; DECON-Stopp ≤ 25 ms (`GS101_OP_POLL_FRAME`); Start wartet ≤ 2 ms auf RUN_STATUS
- Modulparameter neu: `gs101_drm.decon_keep` (bool, 0644, Standard 0); `dsim_keep` und `lp_cmds` bleiben
- Sprache: deutsche Kommentare und Meldungen; Dateikopf endet mit `Lokal für das Pixel 6, nicht für upstream.`

**Abnahme-Grenzwerte:** Display aus ≤ 237 mA im Akkubetrieb; glmark2 onscreen ≥ 488; KUnit 35/35.

## Review-Fokus

Eingaben und Fehlerfälle, die die Spec impliziert, die aber kein Unit-Test abdeckt. Jeder Punkt hat einen Prüfschritt.

1. **Abschalten durch Phosh-Leerlauf** statt Power-Taste: derselbe Stopp mit Reset, Wiederanschalten durch Taste. → Task 3, Schritt 13.
2. **debugfs lesen, während das Display schaltet** (`decon-regs`, `dpp-regs`, `dsim`): kein Hänger, keine Bildfehler. → Task 3, Schritt 12.
3. **`decon_keep` zur Laufzeit umschalten**, auch wenn DECON/DPP schon zurückgesetzt sind: Das nächste An muss trotzdem selbst initialisieren (es gibt nichts zu übernehmen). → Task 3, Schritt 14.
4. **EXTRA-IRQ** (INT_EN Bit 4 neu an): Die Meldung `DECON-Fehler INT_PEND_EXTRA` darf nicht dauernd kommen. → Task 3, Schritte 6 und 12.
5. **Rettung während glmark2** (phoc committet dauernd) jetzt mit vollem DECON/DPP-Reset. → Task 4, Schritt 2.
6. **Neustart und Ausschalten aus Display aus** (alles zurückgesetzt): Der Bootloader bringt das Bild. Die Reset-Messung hat das schon einmal gezeigt. → Task 4, Schritt 5.

---

## Dateistruktur

| Datei | Verantwortung | Task |
|---|---|---|
| `linux/drivers/gpu/drm/gs101/gs101_seq.{h,c}` (neu) | Schrittformat, Bau-Helfer, Ausführer `gs101_seq_run()` | 1 |
| `…/gs101_seq_test.c` (neu) | KUnit Ausführer (Speicher statt MMIO), „STOPSTATE bleibt 0“ | 1 |
| `…/gs101_dsim_seq.{h,c}` | Format nach `gs101_seq.h` ausgelagert | 1 |
| `…/gs101_dsim_seq_test.c` | DSIM-Modell mit gemessenen Reset-Werten | 1 |
| `…/gs101_dsim.c` | nutzt `gs101_seq_run()`; `phy_isolated`; `recover` nach Host-Anmeldung + devm-Aufräumen | 1 |
| `…/gs101_regs.h` | DECON-, DSC-, Fenster-, DMA-, DPP-Register | 2 |
| `…/gs101_hw.{h,c}`, `gs101_hw_test.c` | `enum gs101_decon_state`, `gs101_decon_stop_state()` + Test | 2 |
| `…/gs101_decon_seq.{h,c}` (neu) | DECON-Init/IRQ/Start/Stopp/Reset, DPP-Init/Commit/Stopp | 2 |
| `…/gs101_decon_seq_test.c` (neu) | KUnit-Modell, Dump-Vergleich, Vergiftung, Reihenfolge | 2 |
| `…/Makefile` | neue Objekte (von Hand) | 1, 2 |
| `…/gs101_drm.h`, `gs101_drm_drv.c` | `gs101_map()`, `gs101_dump_ranges()`, `gs101_dpp_ready()` | 3 |
| `…/gs101_decon.c` | Zustände, Stopp/Reset/Init/Start, `decon_keep`, debugfs `decon`/`decon-regs` | 3 |
| `…/gs101_dpp.c` | Init nach Reset, Commit-Ablauf, `atomic_disable`, debugfs `dpp`/`dpp-regs` | 3 |
| `pmaports/device/testing/linux-postmarketos-gs101/{APKBUILD,0006-*.patch}` | pkgrel 23/24 | 1, 3 |
| `logbuch.md`, `CLAUDE.md`, `docs/roadmap.md`, `.claude/skills/oriole-ui/SKILL.md`, `patches/pmaports/`, Ledger | Doku | alle |

DT, Panel-Treiber und Gerätepaket bleiben unverändert. `linux/`, `linux-out/`, `linux-kunit/` sind im Pixel6-Repo ignoriert; `linux/` hat ein eigenes Git (Tag `gs101-basis`).

## Befehle, die mehrfach vorkommen

Kurzformen (in jeder Shell zuerst setzen):
```bash
R=~/Projekte/pixel6
SP=$R/docs/phase5/2026-10-13-phase5c-spike.patch
ar() { ssh -i ~/.ssh/baurechner user@192.0.2.1 "$@"; }	# Funktionen statt Variablen:
ph() { ssh -i ~/.ssh/pixel6 user@172.16.42.1 "$@"; }		# die Agenten-Shell ist zsh (keine Wortaufteilung)
S=<Scratchpad dieser Sitzung>
```

**Anwenden (AP)** – Dateien aus dem Spike-Patch in den Laptop-Baum übernehmen, z. B.:
```bash
git -C $R/linux apply --include='drivers/gpu/drm/gs101/gs101_seq_test.c' $SP
```
Erwartet: kein Fehler. Danach `git -C $R/linux status --short` prüfen.

**Abgleich (SY)** – Laptop-Baum → Baurechner (nur der Treiberordner):
```bash
rsync -a -e "ssh -i $HOME/.ssh/arbeit" $R/linux/drivers/gpu/drm/gs101/ user@192.0.2.1:Projekte/Pixel6/linux/drivers/gpu/drm/gs101/
ar 'cd ~/Projekte/Pixel6/linux && git status --short'
```

**KUnit (K)** – auf dem Baurechner:
```bash
ar 'cd ~/Projekte/Pixel6/linux && ./tools/testing/kunit/kunit.py run --arch=arm64 --make_options LLVM=1 --build_dir=../linux-kunit --kunitconfig=drivers/gpu/drm/gs101 --jobs=24 > /tmp/kunit.log 2>&1; echo exit=$?; grep -E "FAILED|error:|Testing complete" /tmp/kunit.log'
```
Scheitert QEMU mit `Failed to initialize io_uring`: denselben Befehl mit `--arch=um` und ohne `--make_options LLVM=1`. Geht auch das nicht: Logbuch-Eintrag, Nutzer fragen. Kein Task gilt mit rotem oder nicht gelaufenem KUnit als fertig.

**W=1-Build (W)** – auf dem Baurechner:
```bash
ar 'cd ~/Projekte/Pixel6/linux && make ARCH=arm64 LLVM=1 O=../linux-out olddefconfig >/dev/null && make ARCH=arm64 LLVM=1 O=../linux-out -j24 modules_prepare >/dev/null && make ARCH=arm64 LLVM=1 O=../linux-out -j24 W=1 drivers/gpu/drm/gs101/ > /tmp/w1.log 2>&1; echo exit=$?; grep -E "warning|error" /tmp/w1.log'
```
Erwartet: `exit=0`, keine `warning`/`error`-Zeile.

**Gleichstand (GL)** – beide Kernel-Bäume inhaltsgleich:
```bash
git -C $R/linux diff gs101-basis HEAD | sha256sum; ar 'git -C ~/Projekte/Pixel6/linux diff gs101-basis HEAD | sha256sum'
```
Erwartet: zwei gleiche Prüfsummen.

**Registervergleich (RV)** – debugfs-Ausgabe `$DATEI` gegen eine Vorlage `$VOR` (Standard: Bootloader-Dump), nur abweichende Register:
```bash
VOR=${VOR:-$R/docs/phase5/2026-10-13-regdump-2.txt}
awk 'NR == FNR { if ($1 ~ /^(DECON0|DECON_WIN|DECON0_WINCON|DECON_SUB|DPU_DMA_L0|DPP_L0)$/) d[$2] = $NF; next }
     ($2 in d) && d[$2] != $NF { printf "%-14s %s %s  Vorlage %s  jetzt %s\n", $1, $2, $3, d[$2], $NF }' "$VOR" "$DATEI"
```

**Erlaubte Abweichungen vom Bootloader-Dump (EA)**, im Zustand `übernommen` wie nach eigener Init (Spec 5c 4.8):
- Status/Zähler: DECON0 `+0x0004` (FRAME_COUNT), `+0x0038` (HW_TE_CNT), `+0x0070`/`+0x0074` (INT_PEND), `+0x0100`–`+0x012C` (RSC_STATUS), `+0x02B0` (OF_LEVEL), Schatten `+0x0800`–`+0x0B4C`; DPU_DMA_L0 `+0x0004` (anhängige Bits), `+0x0300`–`+0x0320` (Debug), Schatten `+0x0400`–`+0x047C`; DPP_L0 Schatten `+0x0100`–`+0x01FC`
- GLOBAL_CON `+0x0020`: nur Bit 5 (IDLE), also 0x133 statt 0x113
- TRIG_CON `+0x0030`: 0x3070 statt 0x3061 (Hook-Dauerübertragung; wir maskieren nach jedem Bild)
- INT_EN `+0x0060`: 0x3011 statt 0x3000
- RDMA_ENABLE `+0x0000`: Bit 2 (OP_STATUS)
- formatabhängig (phoc nutzt XRGB8888, gepolstert): RDMA_IN_CTRL_0 `+0x0008` 0xFF400400, RDMA_SRC_SIZE `+0x0010` 0x09600440, RDMA_BASEADDR_Y8 `+0x0040` (CMA-Adresse), DPP_COM_IO_CON `+0x0038` 0x0
Jede andere Abweichung: stoppen, Ursache suchen (Ruling).

## Paket, Gerät, Rückweg

`<N>` = pkgrel des Kernelpakets. `P=$RA/pmaports/device/testing/linux-postmarketos-gs101` auf dem Baurechner.

- **G1 Kernel-Commit + Export (Baurechner):**
  ```bash
  ar 'cd ~/Projekte/Pixel6/linux && git add -A && git commit -q -m "<Kernel-Commit-Text>" && git log --oneline -1 && ~/Projekte/Pixel6/scripts/export-gs101-display.sh'
  ```
  Erwartet: Commit-Zeile; `0006-…` wird neu geschrieben (0007/0008 unverändert).
- **G2 pkgrel + Prüfsummen (Baurechner):**
  ```bash
  ar 'cd ~/Projekte/Pixel6/pmaports && sed -i "s/^pkgrel=<N-1>$/pkgrel=<N>/" device/testing/linux-postmarketos-gs101/APKBUILD && grep ^pkgrel device/testing/linux-postmarketos-gs101/APKBUILD && pmbootstrap checksum linux-postmarketos-gs101'
  ```
- **G3 Bauen (Baurechner, tmux):**
  ```bash
  ar 'tmux send-keys -t pixel6-build:0.0 "cd ~/Projekte/Pixel6/pmaports && pmbootstrap build --lax linux-postmarketos-gs101" Enter'
  ```
  Fertig, wenn `ar 'ls ~/.local/var/pmbootstrap/packages/edge/aarch64/linux-postmarketos-gs101-7.3-r<N>.apk'` die Datei zeigt und `ar 'tmux capture-pane -p -t pixel6-build:0.0 | tail -3'` `DONE!` zeigt (Kernelbau mit wenigen geänderten Dateien ≈ 70 s). Warten z. B. mit `ar 'for i in $(seq 1 90); do tmux capture-pane -p -t pixel6-build:0.0 | tail -3 | grep -q "DONE!" && break; sleep 5; done; ls -la <apk>'`. Bricht der Build ab: `pmbootstrap log` lesen, im Laptop-Baum beheben, SY, ab G1 wiederholen (Kernel-Commit dann mit `--amend`).
- **G4 pmaports-Commit (Baurechner):**
  ```bash
  ar 'cd ~/Projekte/Pixel6/pmaports && git add -A device/testing/linux-postmarketos-gs101 && git commit -q -m "local: linux-postmarketos-gs101: <Inhalt>, pkgrel <N>" && git log --oneline -1'
  ```
- **G5 Paket aufs Handy:**
  ```bash
  mkdir -p $S/r<N> && scp -q -i ~/.ssh/baurechner user@192.0.2.1:.local/var/pmbootstrap/packages/edge/aarch64/linux-postmarketos-gs101-7.3-r<N>.apk $S/r<N>/
  scp -q -i ~/.ssh/pixel6 $S/r<N>/linux-postmarketos-gs101-7.3-r<N>.apk user@172.16.42.1:/tmp/
  ph "echo <PIN> | sudo -S -p '' apk add --no-network --allow-untrusted /tmp/linux-postmarketos-gs101-7.3-r<N>.apk"
  ```
  Hängt apk an „Unable to lock database“: `ph 'pkill gnome-software'`, dann `ph "echo <PIN> | sudo -S -p '' pkill -f '[a]pk-polkit-server'"`.
- **G6 Images holen:**
  ```bash
  scp -q -i ~/.ssh/pixel6 user@172.16.42.1:/boot/boot.img user@172.16.42.1:/boot/vendor_boot.img $S/r<N>/
  ph 'sha256sum /boot/boot.img /boot/vendor_boot.img'; sha256sum $S/r<N>/*.img
  ```
  Prüfsummen müssen übereinstimmen; bei USB-Aussetzern einzeln mit `timeout 120 scp …` wiederholen.
- **G7 RAM-Boot:** `ph "echo <PIN> | sudo -S -p '' systemctl reboot --reboot-argument=bootloader"`; dann `fastboot devices` (`SERIENNUMMER`), `fastboot stage $S/r<N>/vendor_boot.img && fastboot boot $S/r<N>/boot.img`.
- **G8 Verbinden:** Nutzer entsperrt und wählt USB-Modus „Developer“ (Skill `oriole-ssh`). `ph 'uname -v'` → `#<N+1>-postmarketOS`.
- **G9 Logbuch:** Eintrag `## 2026-10-13 HH:MM – Phase 5c: <Task>` mit Befehl, Ergebnis und Stand („r<N> RAM-gebootet, geflasht ist r22“).
- **SR Rückweg auf den Laptop** (nach G4, vor dem Repo-Commit):
  ```bash
  ar 'git -C ~/Projekte/Pixel6/pmaports format-patch -1 HEAD --stdout' > $S/pm-r<N>.patch
  git -C $R/pmaports am -q $S/pm-r<N>.patch && git -C $R/pmaports log --oneline -1
  git -C $R/linux add -A && git -C $R/linux commit -q -m "<Kernel-Commit-Text>"
  ```
  Dann GL. Danach Patches exportieren:
  ```bash
  cd $R && find patches/pmaports -name "*.patch" -delete && git -C pmaports format-patch -q origin/main..HEAD -o "$PWD/patches/pmaports/" && ls patches/pmaports | wc -l
  ```

**debugfs lesen (DB)** – Zustand und Register:
```bash
ph "echo <PIN> | sudo -S -p '' sh -c 'head -4 /sys/kernel/debug/gs101-drm/decon; head -3 /sys/kernel/debug/gs101-drm/dpp; head -1 /sys/kernel/debug/gs101-drm/dsim'"
ph "echo <PIN> | sudo -S -p '' sh -c 'cat /sys/kernel/debug/gs101-drm/decon-regs /sys/kernel/debug/gs101-drm/dpp-regs'" > $S/<name>.txt
```

**Fehlerzeilen (FZ):**
```bash
ph 'journalctl -k -b --no-pager | grep -E "fehlgeschlagen|DSI-Senden hängt|keine DSI-Antwort|kein Bildende|Bild läuft nach|DECON-Fehler|Ebene nicht eingerichtet|kein RUN_STATUS|WARNING|Oops" | grep -v bootconfig | tail -8'
```

---

### Task 0: Stand prüfen

Kein Code, keine Gerätebefehle. Spec 5b/5c-Vorarbeit liegt im Repo.

- [x] **Schritt 1: Repo und Bäume**

```bash
git -C $R pull --ff-only && git -C $R log --oneline -1
git -C $R/linux status --short | wc -l; git -C $R/linux log --oneline -1
ar 'cd ~/Projekte/Pixel6/linux && git status --short | wc -l && git log --oneline -1'
git -C $R/pmaports branch --show-current; ls $R/patches/pmaports | wc -l
ar 'git -C ~/Projekte/Pixel6/pmaports branch --show-current; grep ^pkgrel ~/Projekte/Pixel6/pmaports/device/testing/linux-postmarketos-gs101/APKBUILD; tmux ls | grep pixel6-build'
```
Erwartet: Repo-Commit = dieser Plan oder neuer; beide Kernel-Bäume sauber (0), Laptop `b564dca3b`, Baurechner `52c66d317`; pmaports Laptop `local/5b`, 36 Patches; Baurechner `local/x1-akku`, `pkgrel=22`, tmux-Sitzung vorhanden. Dann GL (gleiche Prüfsummen).

- [ ] **Schritt 2: Spike-Patch passt auf den Laptop-Baum**

```bash
git -C $R/linux apply --check $SP && echo passt
```
Erwartet: `passt`.

- [ ] **Schritt 3: Gerät**

`ph 'uname -v; cat /sys/class/power_supply/max170xx_battery/capacity'` → `#23-postmarketOS` (r22 geflasht), Akku ≥ 30 %. PIN beim Nutzer erfragen.

- [ ] **Schritt 4: Ledger anlegen**

`docs/phase5/2026-10-13-phase5c-ledger.md` mit Kopf wie das Ledger 5b (`# SDD ledger — plan: …`, `Spec: …`). Setup-Rulings: Arbeitsteilung (Code Laptop, Bauen Baurechner, Nutzerwunsch 2026-10-13); Code aus dem Spike-Patch; kein Worktree, Arbeit auf `main`. Commit + Push.

---

### Task 1: Gemeinsamer Ausführer, 5b-Reste, r23

Herauslösen ohne Verhaltensänderung am Bild, plus die drei 5b-Reste (Spec 5c 4.9).

**Dateien:**
- Erstellen: `gs101_seq.h`, `gs101_seq.c`, `gs101_seq_test.c`
- Ändern: `gs101_dsim_seq.h`, `gs101_dsim_seq.c`, `gs101_dsim_seq_test.c`, `gs101_dsim.c`, `Makefile`

**Interfaces (erzeugt, für Task 2/3):**
- `enum gs101_seq_region { GS101_RG_DSIM, GS101_RG_DPHY, GS101_RG_BIAS, GS101_RG_SYSREG, GS101_RG_DECON, GS101_RG_WIN, GS101_RG_SUB, GS101_RG_WINCON, GS101_RG_DMA, GS101_RG_DPP, GS101_RG_COUNT }`
- `enum gs101_seq_kind { GS101_OP_WRITE, GS101_OP_RMW, GS101_OP_POLL, GS101_OP_POLL_FRAME }`
- `struct gs101_seq_op { u8 region; u8 kind; u16 off; u32 mask; u32 val; }`, `GS101_SEQ_POLL_US 2000`, `GS101_SEQ_FRAME_US 25000`, `GS101_SEQ_MAX_OPS 160`
- `struct gs101_seq_ctx { struct device *dev; void __iomem *base[GS101_RG_COUNT]; struct regmap *sysreg; }`
- `struct gs101_seq_buf { struct gs101_seq_op ops[GS101_SEQ_MAX_OPS]; int n; }`, `int gs101_seq_fill(struct gs101_seq_buf *b, int n)`
- `int gs101_seq_run(const struct gs101_seq_ctx *ctx, const struct gs101_seq_op *ops, int n, const char *what, bool best_effort)` – erster Fehler; `-EINVAL` (fehlender Bereich, unbekannte Art, SYSREG nicht per RMW) bricht immer ab; Meldungen ratelimitiert
- Bau-Helfer `struct gs101_seq`, `seq_op/seq_w/seq_rmw/seq_poll/seq_poll_frame/seq_end` (static inline)

- [ ] **Schritt 1: Tests zuerst**

AP mit `--include='drivers/gpu/drm/gs101/gs101_seq_test.c' --include='drivers/gpu/drm/gs101/gs101_dsim_seq_test.c'`. Makefile, Testzeile:
```bash
sed -i 's/^gs101-drm-$(CONFIG_DRM_GS101_KUNIT_TEST) += gs101_hw_test.o gs101_dsim_seq_test.o$/gs101-drm-$(CONFIG_DRM_GS101_KUNIT_TEST) += gs101_hw_test.o gs101_seq_test.o gs101_dsim_seq_test.o/' $R/linux/drivers/gpu/drm/gs101/Makefile
```
Inhalt der Tests:
- `gs101_seq_test.c`: Schreiben/RMW/Warten auf Speicherpuffern; Zeitlimit mit und ohne „best effort“; Programmierfehler; SYSREG ohne Regmap; DSIM-Stopp bei hängendem Link (STOPSTATE nie) → `-ETIMEDOUT`, HS-Takt/PLL/Lanes trotzdem aus.
- `gs101_dsim_seq_test.c`: SWRST setzt die gemessenen Reset-Werte aus `dsim-regs-r20-aus.txt` statt 0. Nach dem Stopp erwartet der Test `CLK_CTRL` 0x000200FF und `CONFIG` 0x04807D00.

- [ ] **Schritt 2: Test laufen lassen – muss scheitern**

SY, K. Erwartet: Build-Fehler, weil `gs101_seq.h` fehlt (`fatal error: 'gs101_seq.h' file not found` o. ä.).

- [ ] **Schritt 3: Umsetzung**

AP mit `--include='drivers/gpu/drm/gs101/gs101_seq.h' --include='drivers/gpu/drm/gs101/gs101_seq.c' --include='drivers/gpu/drm/gs101/gs101_dsim_seq.h' --include='drivers/gpu/drm/gs101/gs101_dsim_seq.c' --include='drivers/gpu/drm/gs101/gs101_dsim.c'`. Makefile, Objektzeile:
```bash
sed -i 's/^gs101-drm-y := gs101_drm_drv.o gs101_decon.o gs101_dpp.o gs101_dsim.o gs101_dsim_seq.o gs101_hw.o$/gs101-drm-y := gs101_drm_drv.o gs101_decon.o gs101_dpp.o gs101_dsim.o gs101_seq.o gs101_dsim_seq.o gs101_hw.o/' $R/linux/drivers/gpu/drm/gs101/Makefile
```
Was sich in `gs101_dsim.c` ändert (Review-Punkte):
- `gs101_dsim_base()` entfällt; `gs101_dsim_run()` ist nur noch `lockdep_assert_held` + `gs101_seq_run(&dsim->seq, …)`. `dsim->seq` wird im Probe nach dem SYSREG-Lookup gefüllt.
- `gs101_dsim_phy_power()` liefert `int` (`-ENODEV` ohne PMU). `phy_isolated` wird nur gesetzt, wenn „isolieren“ gelang. `dsim`, `dsim-regs` lesen die D-PHY nur bei `!phy_isolated`. Scheitert „einschalten“, wird die Init nicht ausgeführt: Zustand `fehler`.
- `recover` entsteht erst nach `mipi_dsi_host_register()`. Eine devm-Aktion (`gs101_dsim_cleanup`, vor der Host-Anmeldung registriert) entfernt die Datei und ruft `cancel_work_sync()`.

- [ ] **Schritt 4: Test laufen lassen – muss bestehen**

SY, K. Erwartet: `Ran 26 tests: passed: 26` (gs101-drm-hw 13, gs101-drm-seq 5, gs101-drm-dsim-seq 8).

- [ ] **Schritt 5: W=1-Build**

W. Erwartet: `exit=0`, keine Warnungen.

- [ ] **Schritt 6: Gegenprobe zum Spike**

```bash
for f in gs101_seq.h gs101_seq.c gs101_seq_test.c gs101_dsim.c gs101_dsim_seq.c gs101_dsim_seq.h gs101_dsim_seq_test.c; do git -C $R/linux diff --quiet HEAD -- drivers/gpu/drm/gs101/$f && echo "$f unverändert?"; done; git -C $R/linux diff --stat
```
Erwartet: keine „unverändert?“-Zeile; 8 Dateien geändert bzw. neu (inkl. Makefile).

- [ ] **Schritt 7: Paket r23**

G1 mit Kernel-Commit-Text „drm/gs101: gemeinsamer Ablauf-Ausführer gs101_seq, D-PHY-Lesen an tatsächliche Isolation gekoppelt, recover nach Host-Anmeldung (Phase 5c)“; G2 mit `<N>` = 23; G3; G4 Inhalt „gs101-drm gemeinsamer Ausführer, 5b-Reste (5c)“; SR.

- [ ] **Schritt 8: Gerätetest r23**

G5–G8 mit r23. Dann:
```bash
ph 'journalctl -k -b --no-pager | grep -E "gs101-(dsim|decon|dpp)" | head -5'
```
Erwartet: Probe-Zeilen wie r22 (`DSIM0 … übernommen …, Init 119/Stopp 22 Schritte`, DECON und DPP übernommen).
Nutzer: Power-Taste aus. Dann:
```bash
ph "echo <PIN> | sudo -S -p '' sh -c 'head -1 /sys/kernel/debug/gs101-drm/dsim; grep -E \"D-PHY|PLL_\" /sys/kernel/debug/gs101-drm/dsim; tail -1 /sys/kernel/debug/gs101-drm/dsim-regs'"
```
Erwartet: `Zustand aus`, `D-PHY        isoliert, nicht gelesen`, letzte Zeile `# D-PHY isoliert: nicht gelesen`. Nutzer: Power-Taste an → Bild korrekt. Dann `dsim` erneut: `PLL_CON0 0x00001202`, `PLL_STAT0 0x00000001`.
Rettung: `ph "echo <PIN> | sudo -S -p '' sh -c 'echo 1 > /sys/kernel/debug/gs101-drm/recover'"` → Bild kurz aus und wieder an (Nutzer); Journal `Rettung fertig (0)`.
3× Aus/An per Power-Taste, dann FZ: keine Fehlerzeilen.

- [ ] **Schritt 9: Doku und Commit**

G9. `CLAUDE.md` Status: Phase 5c „Task 1: r23, gemeinsamer Ausführer, 5b-Reste“.
```bash
cd $R && git add logbuch.md CLAUDE.md patches/pmaports && git commit -q -m "Phase 5c: r23 – gemeinsamer Ablauf-Ausführer, 5b-Reste" && git push -q
```

---

### Task 2: DECON/DPP-Abläufe als Daten, KUnit gegen Dump und Reset-Messung

Rein, ohne Gerät, ohne Paket.

**Dateien:**
- Ändern: `gs101_regs.h`, `gs101_hw.h`, `gs101_hw.c`, `gs101_hw_test.c`, `Makefile`
- Erstellen: `gs101_decon_seq.h`, `gs101_decon_seq.c`, `gs101_decon_seq_test.c`

**Interfaces (erzeugt, für Task 3):**
- `enum gs101_decon_state { GS101_DECON_ADOPTED, GS101_DECON_ON, GS101_DECON_OFF, GS101_DECON_OFF_NORESET, GS101_DECON_ERROR }`
- `enum gs101_decon_state gs101_decon_stop_state(int perframe, int instant, int reset)`: beide Stopps gescheitert → `OFF_NORESET`; sonst Reset gescheitert → `ERROR`, sonst `OFF`. Nicht gelaufene Abläufe: `instant` 0, `reset` `-ECANCELED`.
- `struct gs101_dpp_frame { u32 addr, width, height, src_w, src_h, dma_fmt; bool alpha; }`, `GS101_DPP_COMMIT_OPS 16`
- Bau-Funktionen (Rückgabe: Anzahl Schritte oder `-E2BIG`/`-EINVAL`): `gs101_decon_init_seq`, `gs101_decon_irq_seq`, `gs101_decon_start_seq`, `gs101_decon_stop_seq(bool instant, …)`, `gs101_decon_reset_seq`, `gs101_dpp_init_seq`, `gs101_dpp_commit_seq(const struct gs101_dpp_frame *f, …)`, `gs101_dpp_stop_seq`
- Register-Makros in `gs101_regs.h` (Block „Phase 5c“)

- [ ] **Schritt 1: Tests zuerst**

AP mit `--include='drivers/gpu/drm/gs101/gs101_decon_seq_test.c' --include='drivers/gpu/drm/gs101/gs101_hw_test.c'`. Makefile, Testzeile:
```bash
sed -i 's/ gs101_seq_test.o gs101_dsim_seq_test.o$/ gs101_seq_test.o gs101_dsim_seq_test.o gs101_decon_seq_test.o/' $R/linux/drivers/gpu/drm/gs101/Makefile
```
Inhalt der Tests:
- `gs101_decon_seq_test.c`:
  - **Modell:** Start im Bootloader-Dump. Die Resets setzen genau die gemessenen Register (Reset-Messung A→B, B→C1, C2→D). GLOBAL_CON wird nach SRESET 0x20, SHD_REG_UP_REQ löscht sich selbst und setzt bzw. löscht RUN_STATUS.
  - **Fälle:** Reset-Werte nach Aus; zwei Aus/An-Zyklen gleich dem Dump (mit EA-Ausnahmen GLOBAL_CON-IDLE, TRIG_CON 0x3070, INT_EN 0x3011, RDMA_ENABLE-OP_STATUS, RDMA_IRQ-Status); Vergiftungslauf; Stopp-Hänger (RUN_STATUS bleibt 1); Reihenfolge; Bereichstrennung DECON/DPP; Commit für gepolsterten XRGB-Puffer; Überlauf.
- `gs101_hw_test.c`: `gs101_test_decon_stop_state` (vier Fälle).

- [ ] **Schritt 2: Test laufen lassen – muss scheitern**

SY, K. Erwartet: Build-Fehler (`gs101_decon_seq.h` fehlt bzw. `gs101_decon_stop_state` unbekannt).

- [ ] **Schritt 3: Umsetzung**

AP mit `--include='drivers/gpu/drm/gs101/gs101_regs.h' --include='drivers/gpu/drm/gs101/gs101_hw.h' --include='drivers/gpu/drm/gs101/gs101_hw.c' --include='drivers/gpu/drm/gs101/gs101_decon_seq.h' --include='drivers/gpu/drm/gs101/gs101_decon_seq.c'`. Makefile, Objektzeile:
```bash
sed -i 's/ gs101_seq.o gs101_dsim_seq.o gs101_hw.o$/ gs101_seq.o gs101_dsim_seq.o gs101_decon_seq.o gs101_hw.o/' $R/linux/drivers/gpu/drm/gs101/Makefile
```
Review-Punkte in `gs101_decon_seq.c`:
- **Schreibregel:** Register, die ein Reset löscht, werden ganz geschrieben (nicht per RMW). Ausnahme ist GLOBAL_CON.
- **Bootloader-Konstanten:** Jede hat einen Kommentar mit dem CAL-Wert.
- **DSC-Reset:** wird richtig gesetzt (die CAL schreibt dort 0).
- **Init startet nicht:** Sie setzt `DECON_EN` nie.
- **Start:** RMW EN|EN_F, dann SHD = `gs101_shd_up_req()`, dann Warten auf RUN_STATUS.

- [ ] **Schritt 4: Test laufen lassen – muss bestehen**

SY, K. Erwartet: `Ran 35 tests: passed: 35` (hw 14, seq 5, dsim-seq 8, decon-seq 8).

- [ ] **Schritt 5: Gegenprobe Vergiftung (Pflicht, danach zurück)**

Im Laptop-Baum in `gs101_decon_seq.c` die Zeile `seq_w(&s, GS101_RG_DECON, DECON_OF_TH_TYPE, OF_TH_TYPE_1H);` vorübergehend durch `seq_rmw(&s, GS101_RG_DECON, DECON_OF_TH_TYPE, 0x7, OF_TH_TYPE_1H);` ersetzen. SY, K. Erwartet: genau `gs101_test_decon_poison` scheitert (`Bereich 4 +0x029c`), 34/35. Dann zurück (`git -C $R/linux diff` zeigt die Zeile nicht mehr), SY, K → 35/35.

- [ ] **Schritt 6: W=1-Build**

W. Erwartet: `exit=0`, keine Warnungen.

- [ ] **Schritt 7: Kernel-Commit (ohne Paket)**

```bash
ar 'cd ~/Projekte/Pixel6/linux && git add -A && git commit -q -m "drm/gs101: DECON/DSC/DPP-Init, -Stopp und -Reset als Daten, KUnit gegen Bootloader-Dump und Reset-Messung (Phase 5c)" && git log --oneline -1'
git -C $R/linux add -A && git -C $R/linux commit -q -m "drm/gs101: DECON/DSC/DPP-Init, -Stopp und -Reset als Daten, KUnit gegen Bootloader-Dump und Reset-Messung (Phase 5c)"
```
Dann GL. Ledger-Eintrag; kein Logbuch (kein Geräteversuch).

---

### Task 3: Eigenes Aus/An für DECON, DSC, DPP, r24

**Dateien:**
- Ändern: `gs101_drm.h`, `gs101_drm_drv.c`, `gs101_decon.c`, `gs101_dpp.c`

**Interfaces (erzeugt):**
- `void __iomem *gs101_map(struct platform_device *pdev, const char *name, phys_addr_t *phys)`
- `struct gs101_reg_range { u32 from, to; }`, `void gs101_dump_ranges(struct seq_file *s, const char *blk, void __iomem *base, phys_addr_t phys, const struct gs101_reg_range *r, size_t n)`
- `bool gs101_dpp_ready(struct drm_plane *plane)` – DPP nicht im Reset-Zustand
- debugfs `gs101-drm/decon` (erweitert), `decon-regs`, `dpp` (erweitert), `dpp-regs`; Modulparameter `decon_keep`

- [ ] **Schritt 1: Umsetzung**

AP mit `--include='drivers/gpu/drm/gs101/gs101_drm.h' --include='drivers/gpu/drm/gs101/gs101_drm_drv.c' --include='drivers/gpu/drm/gs101/gs101_decon.c' --include='drivers/gpu/drm/gs101/gs101_dpp.c'`. Danach muss `git -C $R/linux diff gs101-basis -- drivers/gpu/drm/gs101` dem Spike-Patch inhaltlich entsprechen:
```bash
git -C $R/linux diff b564dca3b -- drivers/gpu/drm/gs101 > $S/ist.patch; diff <(grep '^[+-]' $SP | grep -v '^+++\|^---') <(grep '^[+-]' $S/ist.patch | grep -v '^+++\|^---') && echo gleich
```
(`b564dca3b` = Laptop-Stand r22 vor Task 1.) Erwartet: `gleich`. Eine Abweichung kommt als Ruling ins Ledger, zum Beispiel ein Fix, der in Task 1/2 nötig wurde.

Review-Punkte:
- **CRTC-`atomic_disable`** nach dem bisherigen Teil. Ohne `decon_keep` läuft es so:
  1. Stopp per-frame, scheitert er: sofort
  2. Reset, nur nach gelungenem Stopp
  3. `gs101_decon_stop_state()`
  4. Log beim ersten Stopp bzw. bei Fehlern
  5. zuletzt `drm_atomic_helper_disable_planes_on_crtc(old, false)`
- **CRTC-`atomic_enable`:** Bei `aus-ohne-reset`/`fehler` zuerst zurücksetzen. Init läuft, außer der Zustand ist `übernommen`/`an`. Die IRQ-Folge läuft immer.
- **`atomic_flush`:**
  - Flip-Ereignis vormerken.
  - Ist der DPP nicht bereit: Warnung, Ereignis sofort, kein Start.
  - Sonst Start (Fehler → Zähler + Warnung), dann Trigger entmaskieren und den Wächter stellen.
- **DPP-`atomic_update`:** Im Zustand `aus` zuerst die Init, dann der Commit-Ablauf. Auch im Zustand `übernommen` schreibt der Commit jetzt `DPP_COM_IMG_SIZE`, `BASEADDR_C8` und `DPP_COM_IO_CON` (XRGB → 0).
- **DPP-`atomic_disable`:** Stopp „best effort“, danach Zustand `aus` auch bei Fehler.

- [ ] **Schritt 2: KUnit und W=1**

SY, K → 35/35; W → `exit=0`, keine Warnungen.

- [ ] **Schritt 3: Paket r24**

G1 mit Kernel-Commit-Text „drm/gs101: DECON, DSC und DPP stoppen und zurücksetzen bei Display aus, eigene Init bei Display an, Start je Commit, decon_keep, debugfs decon-regs/dpp-regs (Phase 5c)“; G2 mit `<N>` = 24; G3; G4 Inhalt „gs101-drm DECON/DSC/DPP-Reset und -Init bei Aus/An (5c)“; SR.

- [ ] **Schritt 4: Boot r24, Notschalter vor dem ersten Aus (Abnahme 2, 9a)**

G5–G8 mit r24. Sofort danach, vor dem ersten Aus:
```bash
ph "echo <PIN> | sudo -S -p '' sh -c 'echo 1 > /sys/module/gs101_drm/parameters/decon_keep'"
ph 'journalctl -k -b --no-pager | grep -E "gs101-(decon|dpp)" | head -3'
```
Erwartet: `DECON0 Version 0x06010000 übernommen (…), Abläufe Init <n>/Stopp <n>/Reset <n> Schritte`, DPP übernommen. DB: `Zustand übernommen` (DECON und DPP).

- [ ] **Schritt 5: Register im Zustand „übernommen“ (Abnahme 2)**

DB mit `<name>` = `r24-uebernommen`; `DATEI=$S/r24-uebernommen.txt` RV. Erwartet: nur Abweichungen aus EA.

- [ ] **Schritt 6: Zwei Zyklen mit Notschalter (Abnahme 9a, Review-Fokus 4)**

Nutzer: 2× Power-Taste aus/an, Bild jeweils korrekt. DB: DECON und DPP weiter `übernommen`, `Inits 0`, `Stopps 0`; DSIM `an` (eigene Init wie 5b). FZ: keine Fehlerzeilen; `ph 'journalctl -k -b --no-pager | grep -c "DECON-Fehler"'` → 0 (sonst Zeilen ansehen, Ruling).

- [ ] **Schritt 7: Erstes eigenes Aus (Abnahme 3)**

```bash
ph "echo <PIN> | sudo -S -p '' sh -c 'echo 0 > /sys/module/gs101_drm/parameters/decon_keep'"
```
Nutzer: Power-Taste aus. Dann:
```bash
ph 'journalctl -k -b --no-pager | grep -E "gs101-(decon|dpp).*Stopp" | tail -2'
```
Erwartet: `Stopp (0): Zustand aus, GLOBAL_CON 0x00000020 TRIG_CON 0x00003070 DATA_PATH 0x00000000 WINCON5 0x00000000 DSC0 CONTROL_1 0x00000020` und `Stopp (0): RDMA_IN_CTRL_0 0x00400000 BASEADDR_Y8 0x00000000 DPP_IO_CON 0x00000000`. DB: DECON `aus`, `Stopps 1 (sofort 0, Resets 1)`; DPP `aus`. DB mit `<name>` = `r24-aus`; RV mit `VOR=$R/docs/phase5/2026-10-13-reset-probe/reset-probe-D-dpp-reset.txt DATEI=$S/r24-aus.txt`. Erwartet: nur Status-/Zählerregister weichen ab (FRAME_COUNT, HW_TE_CNT, RSC_STATUS, OF_LEVEL, Debug, Schatten). Jede andere Abweichung ins Logbuch, bei Konfigurationsregistern: Ruling.

- [ ] **Schritt 8: Erstes eigenes An (Abnahme 4)**

Nutzer: Power-Taste an, entsperren. **Bild fehlerfrei, Farben normal** (Urteil des Nutzers). Dann:
```bash
ph 'journalctl -k -b --no-pager | grep -E "gs101-decon.*eigene Init|s6e3fc3.*an:" | tail -2'
```
Erwartet: `eigene Init (0): Zustand an, GLOBAL_CON 0x00000120 …` (Command-Mode, DECON_EN noch 0; Bit 5 IDLE ist Status und kann fehlen → 0x00000100) und `an: ID 3a 80 40 …`. DB: DECON `an`, `Inits 1 (Fehler 0)`, `Starts ohne RUN 0`; DPP `an`, `Inits 1`. DB mit `<name>` = `r24-an`; RV gegen den Bootloader-Dump. Erwartet: nur EA.
**Bei schwarzem oder kaputtem Bild:**
1. Logbuch-Eintrag; DB und FZ sichern.
2. Notschalter setzen und neu starten: `decon_keep=1`, dann G7 erneut. Ein Aus/An reicht nicht: Der Zustand ist schon zurückgesetzt.
3. Mit dem RV-Ergebnis die Ursache suchen.

- [ ] **Schritt 9: Ablaufzähler**

Nutzer: noch 2× Aus/An. DB: `Inits` = `Stopps` = 3 bzw. 3/3, `Fehler 0`, DPP `Inits 3`, `Stopps 3`. Bildzähler: `ph 'cat /sys/bus/platform/devices/1c300000.display-controller/frame_count'` ist nach dem letzten An klein (der Reset löscht ihn, Spec 4.7).

- [ ] **Schritt 10: Strom bei Display aus (Abnahme 3)**

Nutzer: Power-Taste aus. Agent:
```bash
ph 'systemd-run --user --unit=strom-5c sh ~/stromkurz.sh'
```
Nutzer: Kabel innerhalb von 30 s ziehen, **etwa 3 Minuten** warten (Dauer, nicht Uhrzeit), einstecken, aufwecken, entsperren, „Developer“. Auswerten:
```bash
scp -q -i ~/.ssh/pixel6 user@172.16.42.1:/tmp/stromkurz.log $S/strom-r24-aus.log
awk '$1 ~ /:/ && $4 == 0 { s += ($2 < 0 ? -$2 : $2); n++ } END { printf "%d Werte, Mittel %.0f mA\n", n, s / n / 1000 }' $S/strom-r24-aus.log
```
Erwartet: **Mittel ≤ 237 mA** (r20/r21). Differenz ins Logbuch. Weniger als 10 Werte: Messung wiederholen.

- [ ] **Schritt 11: Leistung und Stillstand (Abnahme 6)**

```bash
ph 'a=$(cat /sys/bus/platform/devices/1c300000.display-controller/frame_count); sleep 10; b=$(cat /sys/bus/platform/devices/1c300000.display-controller/frame_count); echo "Stillstand: $((b - a)) Bilder"'
ph 'XDG_RUNTIME_DIR=/run/user/$(id -u) WAYLAND_DISPLAY=wayland-0 timeout 120 glmark2-es2-wayland --fullscreen 2>&1 | tail -3'
```
Erwartet: Stillstand 0–2 Bilder (Gerät nicht berühren; 2 = phoc-Commits wie in 5b); glmark2 ≥ 488; `ph 'journalctl -k -b --no-pager | grep -ci "panfrost.*fault"'` = 0.

- [ ] **Schritt 12: 20 Zyklen mit Helligkeits- und Leseschleife (Abnahme 5, Review-Fokus 2 und 4)**

Agent startet beide Schleifen als root-Units (überleben SSH-Abbrüche):
```bash
ph "echo <PIN> | sudo -S -p '' systemd-run --unit=hell-5c sh -c 'for i in \$(seq 1 240); do echo \$((\$(od -An -N2 -tu2 /dev/urandom) % 2044 + 4)) > /sys/class/backlight/s6e3fc3/brightness; sleep 0.5; done'"
ph "echo <PIN> | sudo -S -p '' systemd-run --unit=lesen-5c sh -c 'for i in \$(seq 1 240); do cat /sys/kernel/debug/gs101-drm/decon-regs /sys/kernel/debug/gs101-drm/dpp-regs /sys/kernel/debug/gs101-drm/dsim > /dev/null; sleep 0.5; done'"
```
Nutzer: währenddessen 20× Power-Taste aus/an (jeweils warten, bis das Bild da ist). Danach:
```bash
ph "echo <PIN> | sudo -S -p '' systemctl is-active hell-5c lesen-5c"
ph 'journalctl -k -b --no-pager | grep -c "s6e3fc3.*: an:"; journalctl -k -b --no-pager | grep -c "DECON-Fehler"'
```
FZ, DB. Erwartet:
- Beide Units sind fertig (`inactive`).
- `an:` mindestens 20 mal neu, keine Fehlerzeilen.
- DECON: `Inits` = `Stopps`, `Fehler 0`, `sofort 0`, `Starts ohne RUN 0`.
- DPP: `Inits` = `Stopps`.
- `DECON-Fehler` 0.
- Urteil des Nutzers: Bild jedes Mal korrekt, Helligkeit bleibt erhalten, Touch geht.

- [ ] **Schritt 13: Phosh-Leerlauf (Review-Fokus 1)**

```bash
ph 'DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus gsettings set org.gnome.desktop.session idle-delay 30'
```
Nutzer: Gerät 60 s nicht berühren → aus; Power-Taste → Bild korrekt. DB: Stopps und Inits je +1. Zurück:
```bash
ph 'DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus gsettings set org.gnome.desktop.session idle-delay 300'
```

- [ ] **Schritt 14: Notschalter bei schon zurückgesetztem DECON (Review-Fokus 3)**

Nutzer: Power-Taste aus (DB: `aus`). Dann `decon_keep` auf 1 (wie Schritt 4). Nutzer: Power-Taste an → Bild korrekt; DB: DECON `an`, `Inits` +1 (die Init lief trotz Notschalter). Nutzer: aus/an → DB: Zustand bleibt `an`, `Stopps` unverändert (kein Reset). `decon_keep` zurück auf 0, ein Aus/An → `Stopps` +1.

- [ ] **Schritt 15: Doku und Commit**

G9 mit allen Messwerten:
- RV-Ergebnisse (übernommen/aus/an)
- Strom
- Zyklen
- glmark2

Die Registerdateien ins Repo: `cp $S/r24-uebernommen.txt $S/r24-aus.txt $S/r24-an.txt` nach `docs/phase5/` mit Präfix `2026-10-13-decon-dpp-regs-`. `CLAUDE.md` Status: „Task 3: r24, eigenes DECON/DSC/DPP-Aus/An, Display aus <X> mA“.
```bash
cd $R && git add logbuch.md CLAUDE.md docs/phase5 patches/pmaports && git commit -q -m "Phase 5c: r24 – DECON/DSC/DPP selbst zurückgesetzt und initialisiert" && git push -q
```

---

### Task 4: Rettung, Abnahme, Flashen, Abschluss

**Dateien:**
- Ändern: `logbuch.md`, `CLAUDE.md`, `docs/roadmap.md`, `.claude/skills/oriole-ui/SKILL.md`, `patches/pmaports/`, Ledger `docs/phase5/2026-10-13-phase5c-ledger.md`

- [ ] **Schritt 1: Rettung bei Display an (Abnahme 7)**

r24 aktiv (sonst G7–G8). `ph "echo <PIN> | sudo -S -p '' sh -c 'echo 1 > /sys/kernel/debug/gs101-drm/recover'"`; nach 3 s DB. Erwartet: Bild kurz aus, dann korrekt (Nutzer); Journal `Rettung fertig (0)`; DECON `Stopps` und `Inits` je +1, `Resets` +1.

- [ ] **Schritt 2: Rettung während glmark2 (Review-Fokus 5)**

glmark2 wie Task 3 Schritt 11 in einer **offenen** SSH-Sitzung (Bash-Werkzeug mit `run_in_background`, Ausgabe in eine Datei), währenddessen über eine zweite Sitzung 3× `recover` im Abstand von 15 s. Nicht per `nohup … &` aus einer sich schließenden Sitzung starten: Dann hängt glmark2 schon ohne Rettung mit `FPS: 0` (Gegenprobe 2026-10-13). Erwartet: 3× `Rettung fertig (0)`, kein `WARNING`/`Oops` (FZ), glmark2 läuft durch (`tail -3 /tmp/glmark.log`), phoc lebt, Bild jedes Mal korrekt.

- [ ] **Schritt 3: Rettung bei Display aus**

Nutzer: Power-Taste aus. `recover` wie Schritt 1. Erwartet: `Rettung übersprungen: Anzeige aus …`, Display bleibt aus, DECON bleibt `aus`.

- [ ] **Schritt 4: Stabilität (Abnahme 8)**

Vorher und nachher:
```bash
ph 'grep -E "CmaTotal|CmaFree" /proc/meminfo; journalctl -k -b --no-pager | grep -c -E "kein Bildende|DSI-Senden hängt|keine DSI-Antwort|DECON-Fehler|fehlgeschlagen|Bild läuft nach|Ebene nicht eingerichtet|kein RUN_STATUS"'
```
Nutzer: etwa 15 Minuten normal benutzen (Apps, Übersicht, Tastatur, mehrfach aus/an, Leerlauf). Die Dauer bestimmt der Nutzer; eine Verkürzung kommt als Ruling ins Ledger. Erwartet: Fehlerzähler unverändert; `CmaFree` ohne stetigen Abfall.

- [ ] **Schritt 5: Neustart und Ausschalten aus Display aus (Abnahme 8, Review-Fokus 6)**

Achtung Stolperfalle: Das Rootfs trägt r24-Module, geflasht ist r22. Geprüft wird daher, ob der **Bootloader** das Bild bringt; einen pmOS-Boot mit Bild gibt es erst nach dem Flashen.
- (a) Display aus (DB `aus`). `ph "echo <PIN> | sudo -S -p '' systemctl reboot --reboot-argument=bootloader"` → Fastboot-Bildschirm sichtbar (Nutzer). Dann G7–G8 (RAM-Boot r24).
- (b) Display aus. `ph "echo <PIN> | sudo -S -p '' systemd-run --on-active=30 systemctl poweroff"`, Kabel ziehen → Gerät aus. Power + Leiser → Fastboot-Bildschirm sichtbar. Dann G7–G8.
- (c) Display an. `reboot bootloader` wie (a) → Fastboot sichtbar. Dann G7–G8.

- [ ] **Schritt 6: Notbremse (Abnahme 9b)**

```bash
ph "echo <PIN> | sudo -S -p '' sh -c 'printf \"blacklist gs101_drm\nblacklist panel_samsung_s6e3fc3\n\" > /etc/modprobe.d/gs101-drm-aus.conf && systemctl reboot --reboot-argument=bootloader'"
```
G7 (RAM-Boot r24), G8. `ph 'lsmod | grep -c gs101_drm; ls /sys/class/drm/ | grep -c Unknown-1'` → `0` und `1`; Phosh läuft auf simpledrm. Danach `ph "echo <PIN> | sudo -S -p '' rm /etc/modprobe.d/gs101-drm-aus.conf"`, G7–G8.

- [ ] **Schritt 7: 5b-Reste (Abnahme 10)**

Code-Review der Punkte Spec 4.9 im Abschluss-Review (Schritt 10); Gerät: Task 1 Schritt 8 belegt „isoliert, nicht gelesen“.

- [ ] **Schritt 8: Abnahme-Tabelle und Flash-Freigabe**

Tabelle der Abnahmekriterien 0–10 (Spec 5c Abschnitt 5) mit Messwert, Erwartung, ✅/❌ an den Nutzer.
- **Nur wenn alle ✅:** Freigabe einholen („r24 dauerhaft flashen?“).
- Mit Freigabe:
  ```bash
  ph "echo <PIN> | sudo -S -p '' systemctl reboot --reboot-argument=bootloader"
  fastboot getvar current-slot   # muss a sein
  fastboot flash boot_a $S/r24/boot.img && fastboot flash vendor_boot_a $S/r24/vendor_boot.img && fastboot reboot
  ```
- Danach: `ph 'uname -v'` → `#25-postmarketOS`; `ls /sys/class/drm` zeigt `DSI-1`; DB `übernommen`; einmal Aus/An mit korrektem Bild.
- Wurden nach r24 Fixes nötig, gilt die zuletzt abgenommene pkgrel.

- [ ] **Schritt 9: Dokumentation**

- `CLAUDE.md`:
  - **Status:** Phase 5c ✅ mit Messwerten (Display aus <X> mA, glmark2), „Kernel r24 geflasht“; nächste Phase 5d.
  - **Fakten Kernel:** `7.3-r24`, 0006 enthält 5c.
  - **Fakten Anzeige:**
    - DECON-Zustände (`übernommen`/`an`/`aus`/`aus-ohne-reset`/`fehler`), DPP-Zustände
    - Notschalter `gs101_drm.decon_keep=1` (zur Laufzeit unter `/sys/module/gs101_drm/parameters/decon_keep`, dauerhaft mit `options gs101_drm decon_keep=1` in `/etc/modprobe.d/gs101-drm.conf`)
    - debugfs `decon`, `decon-regs`, `dpp`, `dpp-regs`
    - Reset-Befunde (TRIG_CON und Security-Register überleben; DSC_CONTROL_0 nur vom Bootloader)
    - `frame_count` beginnt nach jedem Aus bei 0
- **`.claude/skills/oriole-ui/SKILL.md`**, Abschnitt Anzeige:
  - **„Bild schwarz nach Aus/An“:** DB, dann FZ. Hilft das nicht: `decon_keep=1` + Neustart per RAM-Boot. Ein Aus/An allein reicht nicht.
  - **Registervergleich:** RV mit EA.
- `docs/roadmap.md`: Zeile 5c ✅ mit Datum und Ergebnis, „Stand“ oben.
- Ledger 5c vervollständigen.
- 5d-Kandidaten (Spec 5c 3.4) in `docs/roadmap.md` bei 5d als Hinweis.
- Spike aufräumen: `ar 'git -C ~/Projekte/Pixel6/linux worktree remove --force ~/gs101-5c-spike; rm -rf ~/gs101-5c-kunit ~/gs101-5c-out ~/gs101-5c-*.log ~/gs101-5c-spike.patch'`
```bash
cd $R && git add -A CLAUDE.md docs .claude/skills/oriole-ui logbuch.md patches/pmaports && git commit -q -m "Phase 5c abgeschlossen: DECON/DSC/DPP selbst initialisiert, r24 geflasht" && git push -q
```

- [ ] **Schritt 10: Abschluss-Review**

Frischer Reviewer (opus) über `git -C $R/linux diff <Stand vor Task 1>..HEAD -- drivers/gpu/drm/gs101`. Er kennt Spec, Plan und Ledger; Schwerpunkte:
- Sperren und Reihenfolge in `atomic_disable`/`enable`/`flush`
- Zustandsübergänge
- DPP-Bereitschaft vor dem Start
- Rettung über den vollen Reset
- devm-Lebensdauer
- Lesepfade bei Isolation

Funde: Critical/Important beheben (eigene pkgrel, Gerätetest wie Task 3 Schritte 7–12 in kurz), Minor ins Ledger.
