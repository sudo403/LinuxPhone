# Phase C.1: PCIe-Link zum WLAN-Chip – Umsetzungsplan

> **Für ausführende Agenten:** PFLICHT-UNTERSKILL: superpowers:subagent-driven-development (empfohlen) oder superpowers:executing-plans, Task für Task. Schritte sind Checkboxen (`- [ ]`). Geräteschritte (RAM-Boot, Flashen, Messungen, Power-Taste, Kabel) führt der Koordinator zusammen mit dem Nutzer aus, nicht ein Subagent.

**Ziel:** Ein eigener Treiber `pcie-gs101` baut beim Laden den PCIe-Link vom Controller PCIe1 (HSI2) zum WLAN-Chip BCM4389 auf (x1 Gen2, INTx, ohne ASPM); Linux zählt `14e4:4441` auf; Entladen/Laden bzw. unbind/bind schaltet Link und Chip sauber aus und wieder an.

**Architektur:** DesignWare-Glue `pcie-gs101-drv.c` über dem Mainline-DW-Host-Kern: `host_init` = Strom an (Regler, WL_REG_ON, PHY-Isolation per PMU-SMC, Takte, OSCCLK-Gating aus) + PHY/Controller-Init; `start_link` = RC-Einstellungen, LTSSM, bis zu 10 Versuche; `post_init` = IRQ-Freigaben; `deinit`/`.shutdown` = Link aus. Die PHY-Abläufe sind Daten (`pcie-gs101-cal.c`), **erzeugt** von `scripts/gen-pcie-gs101-cal.py` aus Googles CAL; Ausführer und reine Helfer in `pcie-gs101-seq.c`, KUnit in `pcie-gs101-seq-test.c`. DT: Knoten `pcie_1` in `gs101.dtsi`, Board-Teil (Regler `wlan_en`, LDO17M/LDO19M, Pins) in `gs101-pixel-common.dtsi`.

**Technik:** Linux 7.3-rc6 (`tensor-master` `e8f42849` + lokale Patches 0001–0010, Baum `linux/` auf `863bdadd3`), DW-PCIe-Host, KUnit (arm64/QEMU), pmbootstrap 3.12.0.

**Spec:** `docs/superpowers/specs/2026-10-14-pixel6-c1-pcie-link-design.md` (Abschnitt 7 = Ergänzungen aus dem Planen, maßgeblich bei Widersprüchen zu 3–6)

**Maßgeblicher Code: `docs/wlan/2026-10-14-c1-spike.patch`** (sha256 `b6cc190ffe176e74885a16d2424e21d745465d9ff3711e8213797f058ada782a`). Der Koordinator hat ihn vor dem Plan auf dem Baurechner gebaut und geprüft: KUnit 6/6, Gegenprobe (0x82C = 0x4E statt 0x4F lässt genau `gs101_pcie_test_phy_config_poison` scheitern), W=1 ohne Warnung (`CONFIG_PCIE_GS101=m`), `gs101-oriole.dtb` mit W=1 ohne Warnung, checkpatch ohne Befund. Grundlage: Kernel-Baum r29 (`863bdadd3`), `git apply --check` passt. Die Tasks wenden ihn teilweise an (`git apply --include=…`); weicht ein Task davon ab, ist das ein Ruling und kommt ins Ledger.

## Globale Vorgaben

**Projektregeln:**
- **Rechner:** Alles auf dem Baurechner (`R=~/Projekte/Pixel6`, Kernel-Baum `$R/linux`, pmaports `$R/pmaports` Zweig `local/x1-akku`). Das Handy hängt hier am USB (Schnittstelle per Skill `oriole-ssh` prüfen, nie `nmcli device connect`).
- **Handy:** Kurzform `ph` (siehe „Befehle“). sudo führt der Koordinator selbst aus: `ph "echo <PIN> | sudo -S -p '' <befehl>"`. Die PIN fragt er beim Nutzer nach und speichert sie **nirgends** (keine Datei, kein Gedächtnis, kein Logbuch). Power-Taste, Urteile über das Bild, Kabel ziehen/stecken: Nutzer.
- Privat: **nichts upstream**, im pmaports-Klon nie `git push`. Kernel-Änderungen als `local:`-Patches; danach `patches/pmaports/` neu exportieren (G10).
- Schreibende Gerätebefehle (`fastboot flash/erase`) nur nach ausdrücklicher Freigabe. RAM-Boot (`fastboot stage`/`boot`) schreibt nicht.
- Jeder Geräteversuch ins `logbuch.md`; nach jedem Task „Status“ in `CLAUDE.md` aktualisieren, Pixel6-Repo committen und pushen.
- **Bauen:** tmux-Sitzung `pixel6-build`, Fenster 0, Bereich 0 = Befehle, Bereich 1 = `pmbootstrap log`. Immer `pmbootstrap build --lax`; pmbootstrap außerhalb der Claude-Sandbox. Dem Nutzer vorher sagen, dass der Fortschritt im Log-Bereich zu sehen ist.
- **`/dev/mem` auf dem Handy:** nie PMU (`0x1746xxxx`), SysMMU DPU, nicht vorhandene CMU-Adressen, **nie S2MPU-HSI2-STATUS (0x14480068, hängt)**. PCIe-Register nur über debugfs `pcie-gs101/regs` (liest nur im Zustand „an“).
- **Stolperfalle Module:** Nach `apk add` des neuen Kernels startet ein Neustart den geflashten r29 mit den Modulen des neuen Pakets → kein Bild (Google-Logo), SSH geht. Abhilfe: erneut RAM-booten.

**Treiber-Konstanten (Spec 3.3/3.4, alle im Patch):**
- x1, `max-link-speed = <2>`, INTx über `interrupt-map` auf SPI 509, kein MSI (leeres `msi_init`), Root-Port meldet keine ASPM-Unterstützung (`PCI_EXP_LNKCAP_ASPMS` gelöscht)
- WL_REG_ON = `regulator-fixed` `wlan_en` an gpp14-2, `startup-delay-us = <200000>`; Regler `vdd18` (LDO19M), `vdd085` (LDO17M)
- PMU `samsung,pmu-syscon = <&pmu_system_controller 0x3ec4>`, Bit 0 = 1 durchgeschaltet; CMU_HSI2 `0x14400800` Bit 28 = OSCCLK-Auto-Gating (aus während des Aufbaus)
- Zeiten: Lock-Prüfungen ≤ 10 ms, L0 ≤ 48 ms je Versuch, PERST#-Freigabe + 20 ms, PME_TO_Ack/L2_IDLE ≤ 20 ms; höchstens 10 Versuche (`GS101_PCIE_MAX_TRIES`)
- Modul `pcie-gs101` (Blacklist-Name `pcie_gs101`), Treibername `gs101-pcie`, Gerät `14520000.pcie`, debugfs `/sys/kernel/debug/pcie-gs101/{status,regs}`
- Sprache: deutsche Kommentare und Meldungen; Dateikopf endet mit `Lokal für das Pixel 6, nicht für upstream.`

**Abnahme-Grenzwerte:** KUnit 6/6; W=1 und dtb ohne Warnung; Link oben mit LTSSM L0, `5.0 GT/s PCIe` x1 (2,5 GT/s nur mit Ruling); Chip-ID `0x4389`; 10 + 10 Aus/An ohne Fehler; glmark2 onscreen ≥ 488.

## Review-Fokus

Eingaben und Fehlerfälle, die die Spec impliziert, die aber kein Unit-Test abdeckt. Jeder Punkt hat einen Prüfschritt.

1. **UFS-Last während Link-Aus/An** (gleiche Domäne HSI2, gemeinsames OSCCLK-Gating-Bit): Lesen vom Rootfs läuft ohne Fehler weiter. → Task 3, Schritt 9.
2. **debugfs lesen, während unbind/bind läuft:** kein Hänger; nach dem unbind ist `pcie-gs101/` weg (devm), im kurzen Fenster davor meldet `regs` „aus: nicht gelesen“. → Task 3, Schritt 9.
3. **IRQ-Leitung ruhig:** kein „nobody cared“/„Disabling IRQ“, Zähler für `gs101-pcie` in `/proc/interrupts` nahe 0. → Task 3, Schritt 7; Task 4, Schritt 4.
4. **Laden beim Start** (Modul-Autoload, Regler aus ACPM ggf. später → `-EPROBE_DEFER`): Link kommt trotzdem, Zustand nach einem Defer sauber. → Task 3, Schritt 11.
5. **Neustart/Ausschalten mit Link an und direkt nach `modprobe -r`:** Bootloader und nächster Start kommen hoch, Link danach wieder oben. → Task 4, Schritt 7.

---

## Dateistruktur

| Datei | Verantwortung | Task |
|---|---|---|
| `linux/drivers/pci/controller/dwc/pcie-gs101-seq.{h,c}` (neu) | Schrittformat, Ausführer `gs101_pcie_seq_run()`, `gs101_pcie_ltssm_name/up()`, `gs101_pcie_next_step()` | 1 |
| `…/pcie-gs101-cal.c` (neu, erzeugt) | `gs101_pcie_phy_config`, `gs101_pcie_phy_pwrdn`, `gs101_pcie_phy_pwrdn_clear` | 1 |
| `…/pcie-gs101-seq-test.c` (neu) | KUnit (6 Fälle) | 1 |
| `…/pcie-gs101-drv.c` (neu) | Glue: Probe/Remove/Shutdown, Link-An/-Aus, IRQ, debugfs | 1 |
| `…/Kconfig`, `…/Makefile`, `…/.kunitconfig` | `PCIE_GS101`, `PCIE_GS101_KUNIT_TEST`, Modul `pcie-gs101` | 1 |
| `linux/arch/arm64/boot/dts/exynos/google/gs101.dtsi` | Knoten `pcie_1` | 2 |
| `…/gs101-pixel-common.dtsi` | `wlan_en`, Labels `vdd085_pcie1`/`vdd18_pcie1`, `&pcie_1`, Pins `cfg_wlanen`/`wlan_host_wake`/`wlan_dev_wake` | 2 |
| `scripts/gen-pcie-gs101-cal.py` (neu, Pixel6-Repo) | Generator für `pcie-gs101-cal.c` | 1 |
| `scripts/pci-check.py` (neu, Pixel6-Repo) | PCI-Liste über sysfs, Chip-ID über BAR0 | 3 |
| `scripts/export-gs101-display.sh` | zusätzlich `0011-pci-gs101.patch`; Betreff 0008 um PCIe ergänzt | 2 |
| `pmaports/device/testing/linux-postmarketos-gs101/{APKBUILD,config-postmarketos-gs101.aarch64,0008-*,0011-*}` | pkgrel 30, Quelle 0011, `CONFIG_PCIE_GS101=m` | 2 |
| `docs/wlan/2026-10-14-c1-ledger.md` (neu), `logbuch.md`, `CLAUDE.md`, `docs/roadmap.md`, `patches/pmaports/` | Doku | alle |

`linux/`, `linux-out/`, `linux-kunit-pcie/`, `quellen/`, `stock/` sind im Pixel6-Repo ignoriert; `linux/` hat ein eigenes Git (Tag `gs101-basis`).

## Befehle, die mehrfach vorkommen

Kurzformen (in jeder Shell zuerst setzen):
```bash
R=~/Projekte/Pixel6
SP=$R/docs/wlan/2026-10-14-c1-spike.patch
CAL=$R/quellen/soc/gs/drivers/pci/controller/dwc-whi/pcie-exynos-gs101-rc-cal.c
ph() { ssh -o BatchMode=yes user@172.16.42.1 "$@"; }
S=<Scratchpad dieser Sitzung>
```

**GEN – Generator-Gleichstand** (erzeugte Tabelle = Datei im Baum):
```bash
python3 -I $R/scripts/gen-pcie-gs101-cal.py $CAL | diff - $R/linux/drivers/pci/controller/dwc/pcie-gs101-cal.c && echo GLEICH
```
Erwartet: `GLEICH`. Fehlt `$CAL`: `git clone --depth 1 -b android-gs-raviole-6.1-android16 https://android.googlesource.com/kernel/google-modules/soc/gs $R/quellen/soc/gs`.

**K – KUnit** (arm64/QEMU, eigenes Build-Verzeichnis):
```bash
cd $R/linux && ./tools/testing/kunit/kunit.py run --arch=arm64 --make_options LLVM=1 --build_dir=../linux-kunit-pcie --kunitconfig=drivers/pci/controller/dwc --jobs=24 > $S/kunit.log 2>&1; echo exit=$?; grep -E "\[(PASSED|FAILED)\]|Expected|Testing complete" $S/kunit.log
```
Erwartet: `exit=0`, `Testing complete. Ran 6 tests: passed: 6`. Scheitert QEMU mit `Failed to initialize io_uring`: derselbe Befehl mit `--arch=um` ohne `--make_options LLVM=1`. Kein Task gilt mit rotem oder nicht gelaufenem KUnit als fertig.

**W – W=1-Build** mit Gerätekonfiguration:
```bash
cd $R/linux && ./scripts/config --file ../linux-out/.config -m PCIE_GS101 && make ARCH=arm64 LLVM=1 O=../linux-out olddefconfig >/dev/null && make ARCH=arm64 LLVM=1 O=../linux-out -j24 modules_prepare >/dev/null 2>&1 && make ARCH=arm64 LLVM=1 O=../linux-out -j24 W=1 drivers/pci/controller/dwc/ > $S/w1.log 2>&1; echo exit=$?; grep -E "warning|error" $S/w1.log
```
Erwartet: `exit=0`, keine Zeile.

**DT – dtb mit W=1:**
```bash
cd $R/linux && make ARCH=arm64 LLVM=1 O=../linux-out W=1 exynos/google/gs101-oriole.dtb > $S/dtb.log 2>&1; echo exit=$?; grep -iE "warning|error" $S/dtb.log
```
Erwartet: `exit=0`, keine Zeile.

**FZ – Fehlerzeilen** (Handy):
```bash
ph 'journalctl -k -b --no-pager | grep -iE "gs101-pcie|14520000|pcieport|0000:0[01]|nobody cared|Disabling IRQ|WARNING|Oops|SError|Internal error" | tail -30'
```

**ST – Zustand** (Handy):
```bash
ph "echo <PIN> | sudo -S -p '' sh -c 'cat /sys/kernel/debug/pcie-gs101/status; grep gs101-pcie /proc/interrupts'; python3 ~/pci-check.py; for r in /sys/class/regulator/regulator.*; do n=\$(cat \$r/name); case \$n in vdd085_pcie1|vdd18_pcie1|wlan-en) echo \"\$n \$(cat \$r/state 2>/dev/null) users=\$(cat \$r/num_users)\";; esac; done"
```

## Paket, Gerät, Rückweg

`P=$R/pmaports/device/testing/linux-postmarketos-gs101`. Neues pkgrel: **30** (Kernel meldet dann `#31-postmarketOS`).

- **G1 Kernel-Commit + Export:**
  ```bash
  cd $R/linux && git add -A <Pfade> && git commit -q -m "<Kernel-Commit-Text>" && git log --oneline -1 && $R/scripts/export-gs101-display.sh
  ```
- **G2 pkgrel, Quelle, Config, Prüfsummen** (nur beim ersten Mal Quelle/Config einfügen):
  ```bash
  cd $R/pmaports && sed -i 's/^pkgrel=29$/pkgrel=30/' $P/APKBUILD \
   && sed -i 's/^\t0010-clk-gs101-cmu-dpu-pm.patch$/\t0010-clk-gs101-cmu-dpu-pm.patch\n\t0011-pci-gs101.patch/' $P/APKBUILD \
   && sed -i 's/^# CONFIG_PCI_EXYNOS is not set$/# CONFIG_PCI_EXYNOS is not set\nCONFIG_PCIE_GS101=m/' $P/config-postmarketos-gs101.aarch64 \
   && grep -nE "^pkgrel|0011|PCIE_GS101" $P/APKBUILD $P/config-postmarketos-gs101.aarch64 && pmbootstrap checksum linux-postmarketos-gs101
  ```
  Erwartet: `pkgrel=30`, eine `0011`-Zeile, eine `CONFIG_PCIE_GS101=m`-Zeile; `checksum` ohne Fehler (außerhalb der Sandbox).
- **G3 Bauen (tmux):**
  ```bash
  tmux send-keys -t pixel6-build:0.0 "cd ~/Projekte/Pixel6/pmaports && pmbootstrap build --lax linux-postmarketos-gs101" Enter
  for i in $(seq 1 120); do tmux capture-pane -p -t pixel6-build:0.0 | tail -3 | grep -q "DONE!" && break; sleep 5; done; ls -la ~/.local/var/pmbootstrap/packages/edge/aarch64/linux-postmarketos-gs101-7.3-r30.apk
  ```
  Bricht der Build ab: `pmbootstrap log` lesen, im Baum beheben, `git commit --amend`, ab G1.
- **G4 pmaports-Commit:**
  ```bash
  cd $R/pmaports && git add -A device/testing/linux-postmarketos-gs101 && git commit -q -m "local: linux-postmarketos-gs101: <Inhalt>, pkgrel 30" && git log --oneline -1
  ```
- **G5 Paket aufs Handy:**
  ```bash
  A=~/.local/var/pmbootstrap/packages/edge/aarch64/linux-postmarketos-gs101-7.3-r30.apk
  scp -q -l 48000 $A user@172.16.42.1:/tmp/ && ph "echo <PIN> | sudo -S -p '' apk add --no-network --allow-untrusted /tmp/$(basename $A)"
  ```
  Hängt apk an „Unable to lock database“: `ph 'pkill gnome-software'`, dann `ph "echo <PIN> | sudo -S -p '' pkill -f '[a]pk-polkit-server'"`. Hängt das USB-Netz (`transmit queue timed out`): Kabel neu stecken (Nutzer), Skill `oriole-ssh`.
- **G6 Images holen:**
  ```bash
  mkdir -p $S/r30 && scp -q user@172.16.42.1:/boot/boot.img user@172.16.42.1:/boot/vendor_boot.img $S/r30/
  ph 'sha256sum /boot/boot.img /boot/vendor_boot.img'; sha256sum $S/r30/*.img
  ```
  Prüfsummen müssen übereinstimmen.
- **G7 RAM-Boot:** `ph "echo <PIN> | sudo -S -p '' systemctl reboot --reboot-argument=bootloader"`; dann `fastboot devices` (`SERIENNUMMER`), `fastboot stage $S/r30/vendor_boot.img && fastboot boot $S/r30/boot.img`.
- **G8 Verbinden:** Nutzer entsperrt und wählt USB-Modus „Developer“ (Skill `oriole-ssh`). `ph 'uname -v'` → `#31-postmarketOS`.
- **G9 Logbuch:** Eintrag `## 2026-10-14 HH:MM – C.1: <Schritt>` mit Befehl, Ergebnis, Stand („r30 RAM-gebootet, geflasht ist r29“).
- **G10 Patches exportieren + Repo:**
  ```bash
  cd $R && find patches/pmaports -name "*.patch" -delete && git -C pmaports format-patch -q origin/main..HEAD -o "$PWD/patches/pmaports/" && ls patches/pmaports | wc -l
  git add -A docs scripts patches logbuch.md CLAUDE.md && git commit -q -m "<Text>" && git push -q
  ```
  Commit-Nachrichten enden mit den Attributionszeilen aus der Sitzung.

---

### Task 0: Stand prüfen

**Files:** keine Änderungen.

- [ ] **Schritt 1: Bäume und Gerät**
  ```bash
  git -C $R/linux log --oneline -1; git -C $R/linux status --short | wc -l
  git -C $R/pmaports branch --show-current; git -C $R/pmaports log --oneline -1; grep ^pkgrel $R/pmaports/device/testing/linux-postmarketos-gs101/APKBUILD
  ph 'uname -v'
  ```
  Erwartet: `863bdadd3 …`, `0`; `local/x1-akku`, `d4a3d53ef1 …`, `pkgrel=29`; `#30-postmarketOS`.
- [ ] **Schritt 2: Spike-Patch**
  ```bash
  sha256sum $SP; git -C $R/linux apply --check $SP && echo PASST; test -f $CAL && echo CAL-DA
  ```
  Erwartet: `b6cc190f…`, `PASST`, `CAL-DA`.
- [ ] **Schritt 3: Ledger anlegen** – `docs/wlan/2026-10-14-c1-ledger.md` mit Kopf (Spec, Plan, Spike-sha256) und `Task 0: complete (…)`.

### Task 1: Treiber, PHY-Abläufe, KUnit (Kernel-Commit 1)

**Files:**
- Create: `linux/drivers/pci/controller/dwc/pcie-gs101-{drv,seq,cal,seq-test}.c`, `pcie-gs101-seq.h`, `.kunitconfig`
- Modify: `linux/drivers/pci/controller/dwc/Kconfig`, `Makefile`
- Create (Repo): `scripts/gen-pcie-gs101-cal.py` (liegt schon vor, mit dem Plan committet)

**Interfaces:**
- Produces: Modul `pcie-gs101` mit `compatible = "google,gs101-pcie"`; erwartet im DT `reg-names = "elbi", "phy", "pcs", "dbi", "config", "cmu"`, `samsung,pmu-syscon` (1 Argument), Versorgungen `vdd18`, `vdd085`, `vpcie`, `reset-gpios`, einen IRQ, Takte (alle per `devm_clk_bulk_get_all`).

- [ ] **Schritt 1: Treiberdateien anwenden**
  ```bash
  git -C $R/linux apply --include='drivers/pci/controller/dwc/*' $SP && git -C $R/linux status --short
  ```
  Erwartet: `M …/dwc/Kconfig`, `M …/dwc/Makefile`, `?? …/dwc/.kunitconfig` und die fünf neuen `pcie-gs101*`-Dateien.
- [ ] **Schritt 2: GEN** – Erwartet `GLEICH`.
- [ ] **Schritt 3: K** – Erwartet 6/6.
- [ ] **Schritt 4: Gegenprobe**
  ```bash
  sed -i 's/GS101_PCIE_W(GS101_PCIE_RG_PHY, 0x82C, 0x4F)/GS101_PCIE_W(GS101_PCIE_RG_PHY, 0x82C, 0x4E)/' $R/linux/drivers/pci/controller/dwc/pcie-gs101-cal.c
  ```
  Dann K. Erwartet: `exit=1`, genau `[FAILED] gs101_pcie_test_phy_config_poison`, übrige 5 PASSED. Zurück:
  ```bash
  python3 -I $R/scripts/gen-pcie-gs101-cal.py $CAL > $R/linux/drivers/pci/controller/dwc/pcie-gs101-cal.c && touch $R/linux/drivers/pci/controller/dwc/pcie-gs101-cal.c
  ```
  Dann GEN (`GLEICH`) und K (6/6).
- [ ] **Schritt 5: W** – Erwartet `exit=0`, keine Zeile.
- [ ] **Schritt 6: checkpatch**
  ```bash
  cd $R/linux && ./scripts/checkpatch.pl --no-tree --terse -f drivers/pci/controller/dwc/pcie-gs101-{drv,seq,seq-test}.c drivers/pci/controller/dwc/pcie-gs101-seq.h | grep -v "^total" | grep -vE "LONG_LINE"
  ```
  Erwartet: keine Zeile.
- [ ] **Schritt 7: Spec-Abgleich** (Reviewer mit frischem Kontext, nur lesend): `pcie-gs101-drv.c` gegen Spec 3.2–3.5 und 7. Prüfpunkte: Reihenfolge Link-An (Regler → Isolation → Takte → OSCCLK aus → PERST# → IRQ-Freigaben 0 → pwrdn_clear → phy_config → Lock-Prüfungen → Soft-Power-Reset → Device-Type → Non-Sticky → EQ aus → PERST# frei + 20 ms → ELBI-Einstellungen); Link-Aus (Freigaben 0 → `synchronize_irq` → „aus“ → PME_Turn_Off nur bei RCVRY_LOCK…L1_IDLE → PERST# → LTSSM aus → Soft-Power-Reset → pwrdn → OSCCLK an → Takte → Isolation → vpcie → vdd085 → vdd18); `regs` liest nur bei „an“; IRQ erst nach `core_up`. Befunde → Ruling im Ledger, sonst weiter.
- [ ] **Schritt 8: Kernel-Commit**
  ```bash
  cd $R/linux && git add -A drivers/pci/controller/dwc && git commit -q -m "PCI: gs101: PCIe-Kanal 1 (WLAN) – DesignWare-Glue, PHY-Abläufe aus der Android-CAL (erzeugt), KUnit (Phase C.1)" && git log --oneline -1
  ```
- [ ] **Schritt 9: Ledger** – `Task 1: complete (Kernel <hash>, KUnit 6/6, Gegenprobe, W=1, checkpatch)`.

### Task 2: Gerätebaum, Export, Paket r30

**Files:**
- Modify: `linux/arch/arm64/boot/dts/exynos/google/gs101.dtsi`, `gs101-pixel-common.dtsi`
- Modify: `scripts/export-gs101-display.sh`
- Modify: `pmaports/device/testing/linux-postmarketos-gs101/{APKBUILD,config-postmarketos-gs101.aarch64,0008-dts-gs101-display.patch}`; Create: `…/0011-pci-gs101.patch`

**Interfaces:**
- Consumes: Treiber aus Task 1 (`google,gs101-pcie`, Namen siehe dort).
- Produces: Paket `linux-postmarketos-gs101-7.3-r30.apk` mit `pcie-gs101.ko` und `pcie@14520000` (`status = "okay"`) im `gs101-oriole.dtb`.

- [ ] **Schritt 1: DT anwenden**
  ```bash
  git -C $R/linux apply --include='arch/arm64/boot/dts/*' $SP && git -C $R/linux status --short
  ```
  Erwartet: `M …/gs101.dtsi`, `M …/gs101-pixel-common.dtsi`.
- [ ] **Schritt 2: DT** – Erwartet `exit=0`, keine Zeile. Dann Knoten prüfen:
  ```bash
  $R/linux-out/scripts/dtc/dtc -I dtb -O dts $R/linux-out/arch/arm64/boot/dts/exynos/google/gs101-oriole.dtb 2>/dev/null | awk '/pcie@14520000 \{/,/^\t\t\};/' | grep -E "status|supply|reg-names|max-link|num-lanes"
  ```
  Erwartet: `status = "okay"`, drei `-supply`-Zeilen, `reg-names = "elbi", "phy", "pcs", "dbi", "config", "cmu"`, `max-link-speed = <0x02>`, `num-lanes = <0x01>`.
- [ ] **Schritt 3: Export-Skript erweitern** – in `scripts/export-gs101-display.sh`:
  - Kopfkommentar: `als pmaports-Patches 0006–0011` und Zusatz `0011 Spec C.1, Abschnitt 7`.
  - Betreff 0008 ändern in `"arm64: dts: gs101: Anzeigekette, Panel, Energiedomänen und PCIe-Kanal 1 (WLAN)"`.
  - Neue letzte Zeilen:
    ```sh
    out 0011-pci-gs101.patch "PCI: gs101: PCIe-Kanal 1 (WLAN), DesignWare-Glue (Phase C.1)" \
    	drivers/pci/controller/dwc
    ```
- [ ] **Schritt 4: Kernel-Commit 2 + Export (G1)** mit Pfad `arch/arm64/boot/dts` und Text `arm64: dts: gs101: PCIe-Kanal 1 zum WLAN-Chip – pcie_1, WL_REG_ON als Regler, LDO17M/LDO19M, Pins (Phase C.1)`. Erwartet: Ausgabe nennt `0006`–`0011`; `0011-pci-gs101.patch` neu (~1310 Zeilen `+`), `0008` gewachsen; `git -C $R/pmaports status --short` zeigt nur 0008 (M) und 0011 (??) im Kernelordner.
- [ ] **Schritt 5: G2** – Erwartet wie dort beschrieben.
- [ ] **Schritt 6: G3** (Nutzer Bescheid geben: Fortschritt im Log-Bereich der tmux-Sitzung). Erwartet: APK vorhanden.
- [ ] **Schritt 7: Paketinhalt prüfen**
  ```bash
  A=~/.local/var/pmbootstrap/packages/edge/aarch64/linux-postmarketos-gs101-7.3-r30.apk
  tar -tzf $A 2>/dev/null | grep -E "pcie-gs101.ko|gs101-oriole.dtb"
  tar -xzf $A -O boot/dtbs/exynos/google/gs101-oriole.dtb 2>/dev/null | $R/linux-out/scripts/dtc/dtc -I dtb -O dts 2>/dev/null | grep -c "pcie@14520000"
  ```
  Erwartet: `…/kernel/drivers/pci/controller/dwc/pcie-gs101.ko*` und das dtb; Zählung `1`.
- [ ] **Schritt 8: G4** mit Inhalt `PCIe-Kanal 1 zum WLAN-Chip (Treiber pcie-gs101, DT, CONFIG_PCIE_GS101=m)`.
- [ ] **Schritt 9: G10** – Erwartet `44` Patches; Repo-Commit `C.1: Plan, Spike, Generator, pci-check, Export 0011, Patches 44, Ledger` (Spec-Abschnitt 7 mit).
- [ ] **Schritt 10: Ledger** – `Task 2: complete (Kernel <hash>, pmaports <hash>, pkgrel 30, APK sha256 …)`.

### Task 3: r30 auf dem Gerät – Link, MMIO, Aus/An (Abnahme 1–3, Review-Fokus 1–4)

**Files:** `logbuch.md`, Ledger; aufs Handy: `scripts/pci-check.py` → `~/pci-check.py`.

- [ ] **Schritt 1: Ankündigung (G9)** – Vorhaben: r30 RAM-booten, `pcie_gs101` zunächst gesperrt, dann von Hand laden. Risiko: Hänger beim ersten PCIe-Zugriff → Power-Taste lang; geflasht ist r29 (dann Stolperfalle Module: kein Bild, SSH geht). Die Sperre verhindert eine Hänger-Schleife beim nächsten RAM-Boot.
- [ ] **Schritt 2: Sperre und Hilfsskript vorab**
  ```bash
  scp -q $R/scripts/pci-check.py user@172.16.42.1:pci-check.py
  ph "echo <PIN> | sudo -S -p '' sh -c 'echo blacklist pcie_gs101 > /etc/modprobe.d/pcie-gs101-aus.conf; cat /etc/modprobe.d/pcie-gs101-aus.conf'"
  ```
- [ ] **Schritt 3: G5, G6, G7, G8.**
- [ ] **Schritt 4: Ausgangslage** – ST. Erwartet: `status` fehlt (Modul nicht geladen), `keine PCI-Geräte`, `vdd085_pcie1 disabled`, `vdd18_pcie1 disabled`, `wlan-en` fehlt oder `disabled`. Dazu Bild normal (Nutzer).
- [ ] **Schritt 5: Laden von Hand**
  ```bash
  ph "echo <PIN> | sudo -S -p '' modprobe pcie_gs101; sleep 2"; FZ
  ```
  Erwartet: `gs101-pcie 14520000.pcie: Link oben: Gen2 nach 1 Versuch(en), PLL 1 CDR 1 OC 1` (mehr Versuche/Gen1 → notieren, Ruling), Aufzählung `0000:00:00.0 [144d:eced]` und `0000:01:00.0 [14e4:4441]`. Zulässig: `Invalid eDMA IRQs found`. Kein Hänger.
  **Hängt es:** Power-Taste lang (Nutzer) → r29 startet; FZ des vorigen Boots (`journalctl -k -b -1`); Ruling nach Spec 5 (Rückfallebenen 1–4), Neubau r31, ab Task 3 Schritt 3.
- [ ] **Schritt 6: Abnahme 1 + 2**
  ```bash
  ph 'python3 ~/pci-check.py'; ph "echo <PIN> | sudo -S -p '' python3 ~/pci-check.py --chipid 0000:01:00.0"
  ```
  Erwartet: Bridge `0x144d:0xeced` Klasse `0x060400`; Chip `0x14e4:0x4441` Klasse `0x028000`, `Link 5.0 GT/s PCIe x1`, BAR0/BAR2 zugewiesen (im Bereich `0x60000000`–`0x60feffff`); `Chip 0x4389`, Revision notieren.
- [ ] **Schritt 7: Zustand (Review-Fokus 3)** – ST. Erwartet: `Zustand an`, `LTSSM 0x11 L0`, `Link-Aufbauten 1`, Regler `enabled`, `wlan-en enabled`; `gs101-pcie` in `/proc/interrupts` mit Zähler ≤ 2; FZ ohne `nobody cared`. Dazu `ph "echo <PIN> | sudo -S -p '' cat /sys/kernel/debug/pcie-gs101/regs" > $S/regs-r30-an.txt` → `ELBI +0x02C8` endet auf `11`, `ELBI +0x0054 = 0x00000001`.
- [ ] **Schritt 8: ASPM aus** – `ph 'journalctl -k -b --no-pager | grep -i aspm | tail -3'`. Erwartet: keine Zeile `ASPM: default states …` für `0000:01:00.0`. Erscheint sie: Ruling (Spec 7.4 greift nicht).
- [ ] **Schritt 9: 10× unbind/bind unter Last (Abnahme 3, Review-Fokus 1 + 2)**
  ```bash
  ph "echo <PIN> | sudo -S -p '' sh -c 'D=/sys/bus/platform/drivers/gs101-pcie
  ( while :; do cat /sys/kernel/debug/pcie-gs101/regs /sys/kernel/debug/pcie-gs101/status >/dev/null 2>&1; done ) & L=\$!
  ( while :; do echo 3 > /proc/sys/vm/drop_caches; dd if=/dev/loop0p2 of=/dev/null bs=1M count=128 skip=\$((RANDOM % 2000)) 2>/dev/null || echo UFS-FEHLER; done ) & U=\$!
  for i in 1 2 3 4 5 6 7 8 9 10; do echo 14520000.pcie > \$D/unbind; sleep 1; head -1 /sys/kernel/debug/pcie-gs101/regs 2>/dev/null; echo 14520000.pcie > \$D/bind; sleep 1; echo \"\$i: \$(ls /sys/bus/pci/devices | wc -l) Geräte\"; done
  kill \$L \$U'"
  ```
  Erwartet: zehnmal `n: 2 Geräte`, kein `UFS-FEHLER`, kein Hänger. Danach ST: `Link-Aufbauten 1` (neues Gerät nach bind zählt neu – debugfs entsteht neu), FZ: zehn `Link oben`-Zeilen, keine Fehler.
- [ ] **Schritt 10: 10× Entladen/Laden (Abnahme 3)**
  ```bash
  ph "echo <PIN> | sudo -S -p '' sh -c 'for i in 1 2 3 4 5 6 7 8 9 10; do modprobe -r pcie_gs101; sleep 1; a=\$(ls /sys/bus/pci/devices | wc -l); modprobe pcie_gs101; sleep 1; echo \"\$i: aus \$a, an \$(ls /sys/bus/pci/devices | wc -l)\"; done'"
  ```
  Erwartet: zehnmal `n: aus 0, an 2`; nach dem letzten `modprobe -r` (einmal zusätzlich ausführen und ST): Regler `disabled`, dann wieder `modprobe`. FZ ohne Fehler.
- [ ] **Schritt 11: Laden beim Start (Review-Fokus 4)** – Sperre entfernen, erneut RAM-booten:
  ```bash
  ph "echo <PIN> | sudo -S -p '' rm /etc/modprobe.d/pcie-gs101-aus.conf"
  ```
  G7, G8, dann ST und `ph 'journalctl -k -b --no-pager | grep -iE "gs101-pcie|defer" | head'`. Erwartet: Link oben ohne Zutun; ein `-EPROBE_DEFER` davor ist zulässig, danach genau ein erfolgreicher Aufbau.
- [ ] **Schritt 12: Logbuch (G9), Ledger** – `Task 3: complete (r30 RAM, Link Gen2 x1 nach n Versuchen, Chip 0x4389 Rev r, 10+10 Aus/An, UFS ok, IRQ ruhig, Autoload ok)`; Repo-Commit + Push.

### Task 4: Strom, Rückschritte, Nutzung, Review, Flashen, Neustarts, Abschluss (Abnahme 4–9, Review-Fokus 5)

**Files:** `logbuch.md`, Ledger, `docs/roadmap.md`, `CLAUDE.md`, Spec-Status; Strom-Logs nach `docs/wlan/`.

- [ ] **Schritt 1: Strom (Abnahme 5)** – je 10 min, Display aus, Akkubetrieb. (a) Chip an: `ph 'nohup ~/stromlog5d.sh >/dev/null 2>&1 &'`, dann Nutzer: **erst Kabel ziehen, dann Power-Taste**; nach 10 min Kabel stecken, `scp user@172.16.42.1:/tmp/stromlog5d.log $R/docs/wlan/2026-10-14-strom-r30-chip-an.log`. (b) Chip aus: `ph "echo <PIN> | sudo -S -p '' modprobe -r pcie_gs101"`, ST (Regler `disabled`), dann wie (a) nach `…-chip-aus.log`, danach `modprobe pcie_gs101`. Auswertung je Datei:
  ```bash
  awk '$4 == 0 && $5 == "Off" { v[n++] = -$2 / 1000 } END { asort(v); s = 0; for (i = 1; i <= n; i++) s += v[i]; printf "%d Werte, Mittel %.1f mA, Median %.1f mA\n", n, s / n, (n % 2 ? v[(n + 1) / 2] : (v[n / 2] + v[n / 2 + 1]) / 2) }' <log>
  ```
  Erwartet: je ≥ 30 gültige Werte; Differenz notieren (keine Grenze – Entscheidungsgrundlage für Aus/An zur Laufzeit). Vorzeichen von `current_now` vorher an einer Zeile prüfen (Entladen = negativ).
- [ ] **Schritt 2: Rückschritte (Abnahme 6)**
  ```bash
  ph "dd if=/dev/urandom of=\$HOME/ufs-test.bin bs=1M count=1024 2>/dev/null; sha256sum \$HOME/ufs-test.bin; sync"
  ph "echo <PIN> | sudo -S -p '' sh -c 'echo 3 > /proc/sys/vm/drop_caches'; sha256sum \$HOME/ufs-test.bin; rm \$HOME/ufs-test.bin"
  ```
  Erwartet: zweimal dieselbe Prüfsumme. Dann 5× Display aus/an per Power-Taste (Nutzer: Bild jedes Mal normal), `ph "echo <PIN> | sudo -S -p '' head -4 /sys/kernel/debug/gs101-drm/decon"` (Fehler 0); glmark2 bei eingeschaltetem Display in offener SSH-Sitzung (`ph 'XDG_RUNTIME_DIR=/run/user/$(id -u) WAYLAND_DISPLAY=wayland-0 timeout 120 glmark2-es2-wayland --fullscreen 2>&1 | tail -3'`) → Score ≥ 488; Kernel-Fehlerliste mit r29 vergleichen: `ph 'journalctl -k -b -p err --no-pager | sed "s/^.*pixel6 //" | sort -u'` – neu sind höchstens die erwarteten Zeilen aus Spec 7.10.
- [ ] **Schritt 3: Nutzung (Abnahme 8)** – Nutzer verwendet das Handy ≥ 30 min normal (Display an/aus, Apps). Danach ST + FZ: `Link-Abbrüche 0`, `CPL-Timeouts 0`, keine neuen Fehler.
- [ ] **Schritt 4: IRQ-Bilanz (Review-Fokus 3)** – `grep gs101-pcie /proc/interrupts` (Zähler weiter nahe 0) und FZ ohne `nobody cared`.
- [ ] **Schritt 5: Abschluss-Review** (frischer Kontext, nur lesend): Kernel-Diff `git -C $R/linux diff 863bdadd3 HEAD`, Spec, Ledger, Logbuch-Einträge C.1. Befunde: Fixes im Baum → Kernel-Commit „Review C.1 …“, pkgrel 31, G1–G8 erneut, Task 3 Schritte 5–10 im Kurzlauf (je 3×) wiederholen.
- [ ] **Schritt 6: Flashen nach Freigabe** – Nutzer fragen; nur bei ausdrücklichem „ja, flash r30“ (bzw. r31):
  ```bash
  ph "echo <PIN> | sudo -S -p '' systemctl reboot --reboot-argument=bootloader"
  fastboot devices && fastboot getvar current-slot 2>&1 | head -1
  fastboot flash boot_a $S/r30/boot.img && fastboot flash vendor_boot_a $S/r30/vendor_boot.img && fastboot reboot
  ```
  Erwartet: Slot `a`; nach G8 `uname -v` = `#31-postmarketOS`, ST: Link oben.
- [ ] **Schritt 7: Neustarts (Abnahme 4, Review-Fokus 5)** – mit Link an: 5× `ph "echo <PIN> | sudo -S -p '' reboot"` → nach jedem Start G8 und ST (Link oben, `Link-Aufbauten 1`). Dann `reboot --reboot-argument=bootloader` per systemctl → Nutzer sieht Fastboot-Bild → `fastboot reboot`. Dann `poweroff` → Handy aus (Nutzer, Kabel kurz ziehen), Power-Taste → startet, Link oben. Zuletzt nach `modprobe -r pcie_gs101` ein `reboot` → startet, Link oben.
- [ ] **Schritt 8: Notschalter (Abnahme 7)**
  ```bash
  ph "echo <PIN> | sudo -S -p '' sh -c 'echo blacklist pcie_gs101 > /etc/modprobe.d/pcie-gs101-aus.conf; reboot'"
  ```
  Nach G8: ST → `keine PCI-Geräte`, Regler `disabled`, kein `pcie-gs101`-debugfs. Dann Sperre löschen, `reboot`, ST → Link oben.
- [ ] **Schritt 9: Abschluss-Doku** – Ledger „Final“; Logbuch; `docs/roadmap.md` Zeile C: „C.1 PCIe-Link ✅ erledigt 2026-10-14 (r30/r31, Gen2 x1, Chip 0x4389), weiter C.2 WLAN-Treiber“; `CLAUDE.md`: Status-Zeile und unter „Fakten“ (Kernel-Stand, Patch 0011, debugfs `pcie-gs101`, Notschalter `blacklist pcie_gs101`, Hilfsskript `pci-check.py`, S2MPU-HSI2-STATUS nie lesen); Spec-Status „umgesetzt“; G10 mit Repo-Commit `C.1 abgeschlossen: …` und Push.
