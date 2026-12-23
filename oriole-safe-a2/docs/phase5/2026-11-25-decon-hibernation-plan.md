# DECON-Hibernation und DSIM-ULPS bei stehendem Bild wie Android – Portierungsplan

Stand 2026-11-25. Erarbeitet nur aus dem Quelltext: kein Gerätezugriff, nichts gebaut, kein Code geändert. Anlass: Der DSIM
ist seit heute ein idle-ip (Commit `061784994` „drm/gs101: DSIM als idle-ip wie Androids exynos_drm_dsim“). Bei
eingeschaltetem Display ist er damit dauernd „beschäftigt“, und der Systemleerlauf SICD ist bei Display an nie erlaubt
(`docs/suspend/2026-11-24-cpd-sicd-leerlauf-plan.md`, 1.4 und 2.4). Bezug: Bestandsaufnahme
`docs/suspend/2026-11-21-android-kernel-bestandsaufnahme.md:253` („Anzeige … DECON-Hibernation … groß“), Spec 5b
(`docs/superpowers/specs/2026-10-13-pixel6-phase5b-dsim-dphy-design.md:16`), Spec 5d.2 (`…-phase5d2-anzeige-stromlos-design.md:14`)
und Registertabelle 5c (`docs/phase5/2026-10-13-phase5c-registertabelle.md:353`).

Kennzeichnung: **[B]** = aus dem Quelltext belegt (Datei:Zeile), **[V]** = Vermutung oder Schluss, am Gerät zu prüfen.

Pfade: `A/` = `quellen/display/samsung/`, `CAL/` = `A/cal_9845/`, `P/` = `A/panel/`, `D/` = `quellen/devices-gs101/dts/`,
`PHY` = `quellen/soc/gs/drivers/phy/samsung/phy-exynos-mipi-dsim.c`, `K/` = `linux-k4/` (Zweig `haupt-r193`, Spitze
`df75d5e80`), `G/` = `K/drivers/gpu/drm/gs101/`, `DRM/` = `K/drivers/gpu/drm/`.

## Stand der Umsetzung (2026-11-25 14:00)

- **Schritt 1 erledigt** (Kernel `f1544adcb`): `gs101_dsim_ulps_enter_seq()`/`gs101_dsim_ulps_exit_seq()` nach `cal_9845` (Samsung-DDI), Init in `seq_init()`/`seq_start()` geteilt (Folge unverändert), neue Operation `GS101_OP_DELAY`. KUnit 42/42, Gegenprobe (100 → 10 µs) rot.
- **Schritt 2 programmiert** (Kernel `ba00b5143`): debugfs `gs101-drm/ulps-probe` (`echo <ms>`), Ergebnis in `gs101-drm/dsim`; Testskript `scripts/ulps-probe.sh [n_kurz] [n_lang]`.
- Beides im Kernelpaket **r268** (Patch 0154, auf r267). RAM-Abnahme offen; die Sichtprüfung „Bild bleibt stehen, Touch zeichnet danach“ braucht den Nutzer, CMD_LOCK und Befehlsergebnisse liest das Skript selbst.
- **Schritt 3 vorbereitet (DSIM-Teil)** auf dem Vorarbeitszweig `vorarbeit-hiber` (Worktree `linux-wt-hiber`, auf `e15bef6fa`). Er wird erst nach der Abnahme von Schritt 2 übernommen, also wenn CMD_LOCK nach dem Austritt 0 ist und Befehle gehen.
  - Inhalt:
    - Zustand `ulps`.
    - Runtime-Rückrufe wie `dsim_runtime_suspend/_resume`: ULPS-Eintritt nur aus „an“/„übernommen“, Austritt nur aus `ulps`, idle-ip ruhend/beschäftigt, `cmd_lock` im Rückruf.
    - Autosuspend 20 ms.
    - Transfer holt die Referenz vor `cmd_lock` und gibt sie mit Autosuspend ab.
    - Encoder-enable holt die Domäne ohne `cmd_lock`.
    - Zähler in debugfs `dsim` (Zeile „Runtime-PM“).
  - Bewusste Abweichung: Bei Display aus (`aus`/`fehler`) lehnt der Transfer ab, bevor er die Domäne weckt. Android weckt erst und lehnt dann ab.
  - Verhalten ohne Auslöser:
    - Bei Display an hält der DSIM seine Referenz, die Rückrufe laufen nur bei Display aus und tun dann nichts.
    - Einzige Änderung: Die Domäne geht bei Display aus bis zu 20 ms später aus, nämlich dann, wenn der letzte Panelbefehl jünger als 20 ms ist.
  - **Gerätelink DSIM→DECON und DECON-Takte in Runtime-Rückrufen auf Schritt 4 verschoben.** Begründung: Im Systemschlaf hält die Referenz aus `device_prepare` den DECON aktiv. Mit Takten nur in den Rückrufen blieben die cmu_dpu-Gates über deep eingeschaltet, und der Resume schriebe sie nicht neu. Bis r269 schaltet `gs101_pd_off` sie ausdrücklich ab und `gs101_pd_on` wieder an. Ein Mischweg (Takte in `gs101_pd_on/off` **und** in den Rückrufen) öffnete ein Fenster: DECON aktiv über den Link, aber Takte aus, und die debugfs-Lesewege prüfen nur „aktiv“. Beides gehört zum DECON-Hibernationszustand in Schritt 4 und wird dort gemeinsam gelöst.
- **Schritt 4 programmiert (16:15, Agent, nur gebaut)** auf `vorarbeit-hiber`, Durchsicht läuft:
  - Commits:
    - `fafeb73c6`: Zustände und Entscheidungen als reine Funktionen, KUnit.
    - `a96a2801d`: Gerätelink DSIM→DECON. Die cmu_dpu-Gates von DECON und DPP liegen nur noch in den Runtime-Rückrufen, sodass „aktiv“ ⇔ „Gates an“ gilt. Im Systemschlaf laufen `pm_runtime_force_suspend/_resume` in suspend_late/resume_early.
    - `3d0b7904a`: Self-Refresh-Zweige in DECON und DSIM.
    - `ac2ddac31`: `gs101_hiber.c` mit Schalter `gs101_drm.hibernation` (Vorgabe 0), debugfs `hibernation` und eigenem `atomic_commit` mit Stall-Regel.
  - KUnit 45/45 mit Gegenprobe, W=1 sauber.
  - **Auch mit Schalter 0 ändert sich etwas (aus `a96a2801d`):** Bei Display aus gehen die Gates erst mit dem Runtime-Suspend aus. Im Systemschlaf gehen sie in suspend_late aus statt im DRM-Suspend.
  - Vor jedem Gerätetest:
    - Regressionslauf mit Schalter 0: 20 × Display aus/an, glmark2, `recover`, 20 × s2idle, 5 × deep, Kaltstart, Gate-Zähler `clk_enable_count` = 0 nach Display aus und über deep.
    - Danach die Abnahme von Schritt 4 mit `hibernation=1` und `pd_keep=1`.
  - Befehle in der Hibernation wecken wie bei Android nur den DSIM. Die Stelle ist im Transfer mit „HIBERNATION-BEFEHLSWEG“ markiert, falls CMD_LOCK einen Austritt mit Bild verlangt.
- **Unabhängige Durchsicht (16:40)** von `e15bef6fa..ac2ddac31`: kein Hänger, keine Verklemmung, Referenz- und IRQ-Bilanz stimmen. Eingearbeitet in `26219905a`:
  - Im Systemschlaf schalten DECON und DPP die Gates nur noch ab, wenn sie gestoppt und zurückgesetzt sind. Nach einem gescheiterten Stopp oder bei „übernommen“ mit simpledrm bleiben sie an wie bis r269.
  - Ein Self-Refresh-Austritt mit DSIM im Zustand „fehler“ führt jetzt zur vollen Init.
  - Ein Kommentar hält die Gerätereihenfolge fest.
- Offen für die Geräteabnahme:
  - Nimmt der DSIM nach dem ULPS-Austritt ohne Bild Befehle an (CMD_LOCK)? Das betrifft auch „Display aus aus der Hibernation“: Display-off und Sleep-in laufen dort mit stehendem DECON.
  - dpm-Reihenfolge per `/sys/class/devlink/` bestätigen.

## 0. Kurzfassung

- **Androids „Hibernation“ ist DRM-Self-Refresh.** Ein Zeitgeber startet nach jedem Commit neu. Laufen 50 ms ab, ohne
  dass eine Sperre gesetzt ist, schickt der Treiber selbst einen Atomic-Commit mit `active = 0` und
  `self_refresh_active = 1`. Den Austritt löst jeder folgende Commit aus; das erledigt der DRM-Kern. Es gibt **keine
  Bildzahl**. Im DT steht nur die bool-Eigenschaft `hibernation` (`A/exynos_drm_hibernation.c:32, 397–448`).
- **Eintritt:** Das Panel bekommt keinen Befehl. Der DECON wartet das letzte Bild ab und stoppt (ohne Reset), schaltet die
  DPP ab und gibt seine Runtime-PM-Stimme ab. Der DSIM gibt seine Stimme ebenfalls ab; der Runtime-Suspend sendet dann
  ULPS nach der Folge für Samsung-DDI, schaltet die PLL aus, isoliert die PHY (PMU 0x3EB8) und meldet sich als idle-ip
  „ruhend“. Am Ende des Commits geht die Domäne DPU aus (und mit ihr DISP [V]). Die Bandbreitenstimmen für
  MIF/INT/DISP fallen auf 0.
- **Austritt:** Der DECON läuft voll durch `decon_reg_init` (samt DSC). Der DSIM bekommt das volle `dsim_reg_init`, dann
  den ULPS-Austritt und `dsim_reg_start`; einen leichteren Weg gibt es nicht. Die DPP richtet der normale Ebenen-Commit
  neu ein. Ein Austritt ohne geänderte Ebene sendet unter Android kein Bild (`skip_update`).
- **DSI-Befehle während der Hibernation** (z. B. Helligkeit) wecken **nur den DSIM** über Runtime-PM: ULPS verlassen,
  senden und nach 20 ms Autosuspend wieder ULPS. Über den Gerätelink DSIM→DECON sind dabei Domäne und DECON-Takte an.
  Der DECON selbst bleibt in der Hibernation.
- **Im Port sind die meisten Bausteine schon da:** eigene Init und eigener Stopp für DSIM, DECON und DPP; Domänen über
  genpd und Runtime-PM mit CMU_DISP-Rückschreiben; abgesicherte Lesewege; idle-ip. Der DRM-Kern 7.3 kann die
  Self-Refresh-Übergänge, und die Upstream-Panel-Bridge lässt das Panel dabei schon in Ruhe.
- **Im Port fehlen:**
  - die ULPS-Folgen
  - Runtime-PM-Rückrufe für den DSIM samt Weckweg für DSI-Befehle
  - die Self-Refresh-Zweige in DECON und DSIM
  - die Steuerung (50 ms, Sperrzähler)
  - ein eigenes `atomic_commit` mit Androids Stall-Regel
  - `self_refresh_aware` am Connector
  - Anpassungen an Rettung und System-Suspend
- **Größte Risiken:**
  - **„Display an“ heißt nicht mehr „Domäne an“:** Jeder übersehene Registerzugriff hängt das Gerät auf.
  - **CMD_LOCK nach dem ULPS-Austritt:** Im Port gemessen (5a): Nach TE-Start sperrt der DSIM Befehle bis zum ersten
    Bild. Ob das nach einem DSIM-Reset bei laufendem TE wieder greift, ist offen. Dann hingen Helligkeitsbefehle in der
    Hibernation.
  - **EBUSY für phoc** ohne Androids Stall-Regel.
  - **DSIM-Zugriff bei abgeschalteten cmu_dpu-Takten.**
- **Gewinn [V]:** direkt etwa 10 mA (die Unterschiede aus 5b und 5c von −6 und −4 mA übertragen; das Domänen-Aus lag
  im Rauschen). Dazu SICD bei Display an; im s2idle brachte SICD −10 bis −20 mA. Mit der Gauge allein ist das nicht
  messbar. Details in Abschnitt 6.
- Umsetzung in den Schritten 0–8. Der neue Schalter **`gs101_drm.hibernation`** steht auf **0**. Zuerst kommt eine
  Prüfstufe mit Domänen an (`pd_keep=1`), erst danach das Domänen-Aus.

## 1. Androids Ablauf

### 1.1 Gerätebaum und feste Werte

| Was | Android | Beleg |
|---|---|---|
| DECON0 | `hibernation;` (nur bool), `power-domains = <&pd_dpu>`, keine `clocks` | [B] `D/gs101-drm-dpu.dtsi:235–309` (`:261`, `:305`) |
| Abschalten per DT | `override-hibernation` → nicht angelegt; Kind `camera-operation` (Kameraregister) optional – in gs101/Oriole **nicht** vorhanden, die Kameraprüfung entfällt | [B] `A/exynos_drm_hibernation.c:406–432`; `grep camera-operation` in `D/` und `quellen/gm-touch/raviole/dts/`: nur Kamera-dtsi, kein DECON-Kind |
| Wartezeit | fest **50 ms** (`HIBERNATION_ENTRY_MIN_TIME_MS`) nach der letzten Sperre/Freigabe | [B] `A/exynos_drm_hibernation.c:32, 80–81, 302–303` |
| DSIM0 | **keine** `power-domains`, keine Takte; TE-Pin `hw_te_on`/`hw_te_off`; Panel S6E3FC3 als Kind | [B] `D/gs101-drm-dpu.dtsi:172–203`, `quellen/gm-touch/raviole/dts/gs101-oriole-display.dtsi:9–18` |
| DSIM-Autosuspend | 20 ms | [B] `A/exynos_drm_dsim.c:2747–2748` |
| D-PHY | `isolation = <0x3eb8>`, kein `samsung,reset-sysreg` → nur PMU-Isolation (Bit 0: 1 = an, 0 = isoliert) | [B] `D/gs101-drm-dpu.dtsi:165–170`; `PHY:29, 63–79, 336–347` |
| Domänen | `pd_dpu` ist Kind von `pd_disp`, beide `skip-idle-ip` (kein idle-ip über die Domäne) | [B] `D/gs101-pm-domains.dtsi:100–121` |
| DDI-Typ | `dsim_reg_*_ulps(…, 0, 0x1F)` → `TYPE_OF_SM_DDI = 0` (Samsung-Folge), Lanes 0x1F | [B] `A/exynos_drm_dsim.c:253, 428`; `A/cal_common/exynos_panel.h:20` |
| PLL-Sleep/EWR | `CONFIG_EXYNOS_PLL_SLEEP`, `CONFIG_EXYNOS_EWR` haben keinen Kconfig-Eintrag → im Android-Build aus | [B] `grep` in `quellen/`: nur `#if defined` in CAL/Panel, kein `config` |

### 1.2 Sperrzähler und Zeitgeber

[B] `A/exynos_drm_hibernation.c`:
- `block_cnt` (atomar), `dwork` (verzögerte Arbeit auf dem DECON-kthread-Worker, SCHED_FIFO, `A/exynos_drm_decon.c:2230–2236`), `lock` (Mutex), `enabled`.
- `hibernation_block()` zählt hoch **und** stellt den Zeitgeber auf +50 ms (`:71–84`). `hibernation_unblock()` zählt
  herunter (`:86–94`). `hibernation_unblock_enter()` zählt herunter und stellt den Zeitgeber auf +50 ms, wenn nichts
  mehr sperrt (`:293–306`).
- `hibernation_block_exit()`: sperren, laufende Eintrittsarbeit abbrechen bzw. abwarten, und steht der DECON in der
  Hibernation, **synchron** austreten (`:247–291`). `exynos_hibernation_async_exit()` = dasselbe nicht blockierend,
  danach `unblock_enter` (`:308–315`).
- gesperrt (`:44–55`), wenn: nicht `enabled`, kein Command-Mode, `block_cnt > 0` oder DECON-Zustand ≠ ON.
- `check()` (`:63–69`): Kamera läuft nicht (gs101: kein Register → immer „läuft nicht“) und kein DQE-Dimmen.

Wer sperrt oder den Zeitgeber schiebt:

| Stelle | Wirkung | Beleg |
|---|---|---|
| CRTC-`atomic_check` bei `active` | `block` + `unblock_enter` = Zeitgeber +50 ms; gilt auch für Test-Commits [V: jede Prüfung ruft den CRTC-Check] | [B] `A/exynos_drm_decon.c:536–546` |
| äußerer `commit_tail` (CRTC alt oder neu aktiv) | `block` vor dem Warten auf Fences, `unblock_enter` nach dem Tail | [B] `A/exynos_drm_drv.c:472–514` |
| Vblank an/aus | `block` in `decon_enable_vblank`, `unblock_enter` in `decon_disable_vblank` | [B] `A/exynos_drm_decon.c:191–232` |
| TUI | `block_exit` / `unblock_enter` | [B] `A/exynos_drm_drv.c:671–674, 764–766` |
| debugfs `hibernation` | `0`: `block_exit`, `enabled = false`; `1`: `enabled = true`, `block`; danach `unblock_enter` | [B] `A/exynos_drm_debug.c:1490–1516` |
| sysfs `early_wakeup` | `async_exit` (Nutzer im Userspace, HWC – nicht in `quellen/` [V]) | [B] `A/exynos_drm_decon.c:1542–1566` |
| Eintrittsversuch selbst | `block` um `enter` herum | [B] `A/exynos_drm_hibernation.c:346–348` |
| System-Suspend | Arbeit abbrechen, Worker leeren, bei `block_cnt == 0` synchron eintreten | [B] `A/exynos_drm_hibernation.c:374–395`, `A/exynos_drm_decon.c:2376–2394` |

**Nicht** gesperrt wird von Panel-Treiber, DSI-Transfer, Rettung (`exynos_drm_recovery.c`) und Helligkeit
(`grep hibernation` in `P/` und `A/exynos_drm_dsim.c`: kein Aufruf). [B]

Eintrittsversuch (`_exynos_hibernation_run`, `:324–356`, Handler `:358–372`):

| Fall | Ergebnis | Beleg |
|---|---|---|
| gesperrt, DECON ON | `-EBUSY`, kein neuer Versuch (das nächste `unblock_enter` plant neu) | [B] `:334–338, 367–370` |
| `check()` falsch | `-EAGAIN` → neuer Versuch in 50 ms | [B] `:341–344, 368–370` |
| CRTC nicht `enable` | `-ENOTCONN` | [B] `:124–128` |
| schon im Self-Refresh | nichts | [B] `:131–135` |
| ein Connector nicht `self_refresh_aware` | **kein** Commit, Rückgabe 0 | [B] `:149–152` |
| normaler Commit noch offen | `-EBUSY` vom nicht blockierenden Commit („aborted due to normal commit pending“) | [B] `:154–160, 181–182` |
| `-EDEADLK` | Backoff, neuer Versuch | [B] `:163–168` |

### 1.3 Mechanik: DRM-Self-Refresh-Zustand

- **Eintritts-Commit** (`exynos_crtc_self_refresh_update`, `A/exynos_drm_hibernation.c:96–188`):
  - neuer Zustand mit `active = 0` und `self_refresh_active = 1`, betroffene Connectoren dazu
  - aus der Arbeit **nicht blockierend** (`:367`); aus `block_exit` blockierend (`:290`)
  - Austritt von innen (`block_exit`/`async_exit`): `active = 1`, Merker `hibernation_exit = 1` (`:137–143`)
- **Austritt durch jeden Commit:** Der DRM-Kern übernimmt beim Duplizieren `active = effectively_active` und setzt
  `self_refresh_active = 0` (Port-Kern: `DRM/drm_atomic_state_helper.c:183–185`). `drm_self_refresh_helper_alter_state`
  erzwingt bei altem Self-Refresh `allow_modeset` und schaltet `async_update` ab (`A/exynos_drm_drv.c:357`,
  `DRM/drm_self_refresh_helper.c:194–202`).
- **Stall-Regel** (`A/exynos_drm_drv.c:570–590`): War der alte Zustand Self-Refresh oder steht `hibernation_exit`,
  wartet ein nicht blockierender Commit auf den vorigen, statt `-EBUSY` zu liefern. Upstream liefert `-EBUSY`, solange
  der letzte Commit sein `flip_done` noch nicht hat (`DRM/drm_atomic_helper.c:2381–2404`).
- **Für Userspace unsichtbar:** Die CRTC-Eigenschaft ACTIVE liefert `effectively_active`, DPMS liefert ON
  (`DRM/drm_atomic_uapi.c:502–503, 990–991`). [B]
- **Vblank:** Im Self-Refresh bleibt er an, es gibt kein `drm_crtc_vblank_off` (`A/exynos_drm_crtc.c:59–84`). Der
  TE-Interrupt wird auch in der Hibernation verarbeitet (`A/exynos_drm_decon.c:2029–2031, 2047–2048`). [B]
- **Abschaltreihenfolge bei Android** (eigene `exynos_disable_outputs`, `A/exynos_drm_fb.c:549–714`): Bridge-disable →
  CRTC-disable → Encoder-disable → Bridge-post_disable. Während des Abschaltens hält der Treiber eine Runtime-PM-Stimme
  für den DECON (`:633–637`) und gibt sie erst am Ende des Tails ab (`:834–837`). [B]
- **`skip_update`** (`A/exynos_drm_crtc.c:207–223`, `A/exynos_drm_decon.c:825–845`): Kein Bild, wenn der alte Zustand
  Self-Refresh ist, sich die Farbverwaltung nicht ändert und keine Ebene wirklich neu ist – oder bei
  `hibernation_exit`. Das Panel zeigt dann weiter seinen Bildspeicher. Ebenenprüfungen entfallen bei
  `hibernation_exit` (`A/exynos_drm_plane.c:354–358`). [B]
- **BTS:** Beim Übergang `active` 1 → 0, also auch beim Eintritt, fallen die QoS-Stimmen für MIF, INT und DISP auf 0
  (`A/exynos_drm_fb.c:471–472`, `A/exynos_drm_bts.c:927–949`). [B]

### 1.4 Eintritt – Reihenfolge

| # | Schritt | Beleg [B] |
|---|---|---|
| 1 | Panel-Bridge `disable`: nur `ctx->self_refresh_active = true`; `panel_update_idle_mode_locked` tut ohne `set_self_refresh` nichts, und S6E3FC3 hat keins → **kein DSI-Befehl** | `P/panel-samsung-drv.c:3666–3682, 1283–1284`; `P/panel-samsung-s6e3fc3.c:590–605` |
| 2 | Runtime-PM-Stimme DECON für die Dauer des Abschaltens | `A/exynos_drm_fb.c:633–637` |
| 3 | CRTC-disable → `decon_enter_hibernation` (nur aus ON) | `A/exynos_drm_decon.c:1418–1421, 1374–1399` |
| 3a | auf das laufende Bild warten (`frames_pending == 0` oder DECON idle; Zeitüberschreitung → mit Reset) | `:1343–1365` |
| 3b | DQE-Histogramm parken (Port: kein DQE) | `:1389` |
| 3c | IRQs aus (frame_done, extra, DQE, `decon_reg_set_interrupts(0)`, frame_start) | `:1330–1341` |
| 3d | alle Fenster aus, jede DPP ab (`dpp_reg_deinit` **ohne** Reset, IRQs aus) | `:1138–1166`; `A/exynos_drm_dpp.c:612–648` |
| 3e | `decon_reg_stop(rst)`: Trigger maskieren, per-frame aus + Shadow-Update, auf RUN aus warten (1,5 Bilder), sonst sofort aus; Reset nur bei `rst`; IRQ-Status löschen | `CAL/decon_reg.c:1941–1983, 1479–1500` |
| 3f | `pm_runtime_put(decon)`, Zustand HIBERNATION | `A/exynos_drm_decon.c:1391–1392` |
| 4 | Encoder-disable, Self-Refresh-Zweig: `pm_runtime_put_sync(dsim)` | `A/exynos_drm_dsim.c:518–531` |
| 4a | Runtime-Suspend des DSIM (nach Autosuspend 20 ms seit der letzten Aktivität [V: `rpm_idle` → `RPM_AUTO`]) → `_dsim_enter_ulps_locked` | `:2807–2827, 410–442` |
| 4b | unter `cmd_lock`: offene Befehle/Packet-Go prüfen, Zustand ULPS; DSIM-IRQ aus | `:420–426` |
| 4c | `dsim_reg_stop_and_enter_ulps(SM-DDI)` (Tabelle 1.6) | `:427–429` |
| 4d | `phy_power_off` → PMU-Isolation an (bei Referenzzähler 0) | `:431`; `PHY:171–220` |
| 4e | idle-ip **ruhend** | `:433–435` |
| 4f | TE-Pin bleibt `hw_te_on` (`te_off` nur beim vollen Aus) | `:544–546` |
| 5 | Panel-Bridge `post_disable`: `unprepare` nur, wenn das Panel nicht mehr „enabled“ ist → Panel bleibt an | `P/panel-samsung-drv.c:3716–3726` |
| 6 | Ende des Tails: Stimme DECON abgeben → `decon_runtime_suspend` (aclk aus, DQE-Reset) → genpd `pd_dpu` aus; `pd_disp` aus, wenn auch sein Debug-Gerät ruht [V] | `A/exynos_drm_fb.c:834–837`, `A/exynos_drm_decon.c:2280–2307` |
| 7 | BTS-Stimmen auf 0 | `A/exynos_drm_fb.c:471–472` |

Der Gerätelink DSIM→DECON (`DL_FLAG_PM_RUNTIME`, angelegt im Encoder-enable, `A/exynos_drm_dsim.c:347–358`) sorgt dafür,
dass der DECON erst nach dem DSIM ruht. Der DSIM liegt physisch in DISP, hat im DT aber keine Domäne. [B]

### 1.5 Austritt – Reihenfolge (jeder Commit nach dem Self-Refresh)

| # | Schritt | Beleg [B] |
|---|---|---|
| 1 | CRTC-enable → `decon_enable`, Zustand HIBERNATION → `decon_exit_hibernation` (WARN bei Modus-/Connector-Wechsel) | `A/exynos_drm_decon.c:1251–1263, 1193–1218` |
| 1a | `pm_runtime_get_sync(decon)` → genpd DISP, DPU an; `decon_runtime_resume` (aclk an) | `:1204`, `:2309–2332` |
| 1b | `_decon_enable_locked` = **`decon_reg_init`** (SRAM, Betriebsart, Hintergrund, Latenz, Urgent, Trigger, LCD-Pfad samt DSC, Splitter, IRQ-Status löschen) + IRQs an | `:969–973`; `CAL/decon_reg.c:1847–1903, 1427–1447` |
| 1c | DQE-LPD und Partial wiederherstellen (Port: keins), Zustand ON | `:1209–1212` |
| 2 | Panel-Bridge `pre_enable`/`enable`: Panel ist aktiv → kein `drm_panel_enable`; `self_refresh_active` zurücksetzen | `P/panel-samsung-drv.c:3651–3664, 3520–3531` |
| 3 | Encoder-enable, alter Zustand Self-Refresh: `pm_runtime_get_sync(dsim)` → Runtime-Resume → `_dsim_exit_ulps_locked` | `A/exynos_drm_dsim.c:368–370, 2829–2853, 232–264` |
| 3a | idle-ip **beschäftigt**, `phy_power_on` (Isolation aus) | `:245–249` |
| 3b | **volles `dsim_reg_init`** (`panel_ctrl` = false wird in der CAL nicht ausgewertet), dann `dsim_reg_exit_ulps_and_start(SM-DDI)` | `:251–254`; `CAL/dsim_reg.c:2080–2119, 2189–2197` |
| 3c | Zustand HSCLKEN, DSIM-IRQ an | `:256–257` |
| 4 | Ebenen: Ein normaler Commit richtet die DPP über `atomic_update` neu ein. Bei `skip_update` gibt es keinen Start; der Bildspeicher des Panels bleibt sichtbar | 1.3 |
| 5 | DECON-Flush: `decon_reg_start` → Bild beim nächsten TE | `A/exynos_drm_decon.c:894–906` |

### 1.6 DSIM-ULPS-Registerfolgen (CAL, Samsung-DDI)

Eintritt `dsim_reg_stop_and_enter_ulps` (`CAL/dsim_reg.c:2200–2232`), daneben zum Vergleich `dsim_reg_stop` (`:2130–2172`, = Port-Stopp):

| Schritt | ULPS-Eintritt | `dsim_reg_stop` (Port heute) |
|---|---|---|
| INTSRC löschen, IRQs maskieren | ja | ja |
| HS-Takt aus, auf Stop-State Takt warten | ja (`:2210`) | ja |
| **ULPS anfordern:** ESCMODE `TX_ULPS_CLK` (Bit 1) + `TX_ULPS_DATA` (Bit 3); warten bis DPHY_STATUS `ULPS_DAT` (Bits 7:4) = 0xF **und** `ULPS_CLK` (Bit 9), 10 µs-Schritte, höchstens 2 ms; Anforderung wieder löschen | ja (`:1959–1972`, `:1462–1478`; Register `CAL/regs-dsim.h:75–81, 112–122`) | – |
| Leerlauf abwarten | nur Video-Mode (Command: sofort) (`:1041–1047`) | dito |
| Linktakt = OSC | ja | ja |
| SYSREG D-PHY `M_RESETN` setzen | **nein** | ja (`:2153–2154`) |
| PHY-Lanes aus | ja | ja |
| Escape-Takt der Lanes aus | **nein** | ja (`:2160`) |
| Escape-Teiler 0xFF + ESCCLK aus, PLL aus | ja (`dsim_reg_set_clocks(…, 0)`, `:1834–1844`) | ja |
| Software-Reset | ja | ja (nur ohne Fehler) |

Austritt (`_dsim_exit_ulps_locked`): PHY-Isolation aus, dann das volle `dsim_reg_init` (`:2080–2119`, = Port-Init ohne
die letzten Start-Schritte) und danach `dsim_reg_exit_ulps_and_start` (`:2189–2197`):

| Schritt (Samsung-DDI, `:1973–1997`) |
|---|
| ESCMODE `TX_ULPS_CLK` + `TX_ULPS_DATA` setzen, warten bis alle Lanes + Takt ULPS melden |
| ESCMODE `TX_ULPS_CLK_EXIT` (Bit 0) + `TX_ULPS_DATA_EXIT` (Bit 2) setzen, warten bis ULPS-Bits in DPHY_STATUS alle 0 |
| `udelay(100)` (Kommentar sagt 1 ms, Code 100 µs) |
| ULPS-Anforderung löschen, Exit-Anforderung löschen |
| `dsim_reg_start`: HS-Takt anfordern (nicht-kontinuierlich: ohne Warten), IRQs entmaskieren, INTSRC löschen (`:2122–2127`) |

### 1.7 Panel und TE in der Hibernation

- Das Panel bleibt an und bekommt keinen Befehl (1.4 #1, #5). S6E3FC3 hat keinen Leerlaufmodus mit niedrigerer
  Bildrate (kein `set_self_refresh`; `te_idle_us = 700` ist nur ein DSIM-Unterlaufparameter,
  `P/panel-samsung-s6e3fc3.c:470–473`, `A/exynos_drm_dsim.c:1057`). [B]
- Im Command-Mode frischt das Panel aus seinem eigenen Bildspeicher auf. Im Port ist das schon Alltag: Übertragen
  wird nur bei Änderung, „Stillstand 0 Bilder“ (`docs/status.md:57`, `docs/roadmap.md:19`). Neu ist nur, dass die Lanes im ULPS
  (LP-00) statt im Stop-State (LP-11) stehen. [B für den Stillstand, V für ULPS]
- TE läuft weiter. Der TE-Pin bleibt auf der Funktion `hw_te_on`. Der TE-IRQ ist nur bei eingeschaltetem Vblank aktiv
  (`decon_enable_te_irq`, `A/exynos_drm_decon.c:177–189`). [B]

### 1.8 DSI-Befehle und Helligkeit während der Hibernation

- `dsim_host_transfer` holt `pm_runtime_resume_and_get(dsim)`. Ist der DSIM im ULPS, folgt der ULPS-Austritt; der
  Gerätelink weckt dabei den DECON per Runtime-PM (Domäne und aclk an, **kein** `decon_reg_init`, Zustand bleibt
  HIBERNATION). Danach wird gesendet, `mark_last_busy` gesetzt und per `put_sync_autosuspend` abgegeben; nach 20 ms
  folgt wieder ULPS (`A/exynos_drm_dsim.c:2332–2383, 2747–2748`). [B]
- Ohne Packet-Go (Einzelbefehl) wartet Android nicht auf Vblank (`:2152–2163`). Mit Packet-Go wartet es höchstens ein
  Vblank (`need_wait_vblank`, `:2045–2080`). Die CAL beschreibt „CMD LOCK“ als TE-gesteuertes Fenster
  (`:2026–2043`, Statusbit `CAL/regs-dsim.h:55`). [B]

### 1.9 Anzeige aus aus der Hibernation, System-Suspend

- **Display aus aus der Hibernation:** Die Panel-Bridge schaltet das Panel per DSI ab; das weckt den DSIM über
  Runtime-PM. Der Encoder-disable (`was_in_self_refresh`) holt eine Stimme (ULPS-Austritt) und stoppt dann voll
  (`_dsim_disable`, TE-Pin aus) (`A/exynos_drm_dsim.c:532–547`). Der DECON steht in HIBERNATION; es wird nur der
  Zustand OFF gesetzt, ohne Registerzugriff (`A/exynos_drm_decon.c:1410–1441`). [B]
- **System-Suspend:** Mit Hibernation betritt Android im Suspend die Hibernation, statt die Pipeline abzuschalten
  (`A/exynos_drm_decon.c:2376–2394`). Gedacht ist das für Display an im Schlaf (AOD). Der DSIM tritt im späten Suspend
  in ULPS (`A/exynos_drm_dsim.c:2855–2901`). [B]

### 1.10 Fehlerfälle

- ULPS-Ein- oder -Austritt ohne Statusbestätigung: nur ein CAL-Fehler im Log, der Ablauf läuft weiter
  (`CAL/dsim_reg.c:2020–2021, 2211–2222`). [B]
- Bildende nicht innerhalb der Zeit: Stopp mit Reset (`A/exynos_drm_decon.c:1353–1355`). [B]
- `decon_runtime_suspend` außerhalb HIBERNATION/OFF: WARN, Dump, `-EINVAL` (`:2284–2291`). [B]
- DSI-Transfer, wenn der DSIM nach dem Resume nicht HSCLKEN ist: WARN, `-EPERM` (`A/exynos_drm_dsim.c:2348–2351`). [B]
- Fehlermerker-IRQ in HIBERNATION: Rettung (`:1711–1722`). [B]

### 1.11 Was Android auf gs101 hier nicht nutzt

PLL-Sleep, EWR (1.1); Leerlauf-Bildrate des Panels (1.7); Kameraprüfung (1.1); Writeback; DQE und Partial (im Port
nicht vorhanden). [B]

## 2. Ist-Stand im Port

### 2.1 Vorhanden

| Baustein | Stand | Beleg [B] |
|---|---|---|
| DSIM-Init/Stopp als Daten | `dsim_reg_init` + `dsim_reg_start` bzw. `dsim_reg_stop`, KUnit gegen Registermodell | `G/gs101_dsim_seq.c:218–258, 264–288` |
| PHY-Isolation | PMU `GS101_PHY_CTRL_MIPI_DCPHY_M4M4` (0x3EB8) Bit 0 per SMC-RMW, wie Android | `G/gs101_dsim.c:152–164`; `K/include/linux/soc/samsung/exynos-regs-pmu.h:1005` |
| TE-Pinctrl | `hw_te_on`/`hw_te_off`, an im Encoder-enable, aus im Encoder-disable | `G/gs101_dsim.c:134–143, 585, 627` |
| DSIM-idle-ip | beschäftigt von eigener Init bis eigenem Stopp, „übernommen“ = beschäftigt | `G/gs101_dsim.c:95, 562–563, 615, 630–631, 802` |
| DECON-Stopp/Reset/Init | per-frame-Stopp, sonst sofort, Reset von DECON + DSC, eigene Init (decon_reg_init samt DSC, Fenster 5), Start erst im Flush | `G/gs101_decon.c:419–457, 465–516, 544–582`; `G/gs101_decon_seq.c:94–226` |
| Abwarten des Bildes | `gs101_decon_quiesce` (Trigger maskieren, bis 100 ms auf Bildende) | `G/gs101_decon.c:523–537` |
| DPP | Stopp mit Reset im DECON-Abschalten, Init beim nächsten Ebenen-Commit (lazy) | `G/gs101_dpp.c:229–240, 248–268` |
| Domänen | genpd + Runtime-PM je Gerät (`gs101_pd_*`), CMU_DPU mit Runtime-PM, CMU_DISP-Rückschreiben bei `GENPD_NOTIFY_PRE_ON` von `pd_dpu`, egal, welches Gerät sie weckt | `G/gs101_drm_drv.c:41–124`; `G/gs101_decon.c:350–371, 728–734`; Spec 5d.2 3.2–3.4 |
| DT | `decon0`, `dpp0`, `dsim0`, `cmu_dpu` in `pd_dpu`; `pd_dpu` Kind von `pd_disp`; beide `skip-idle-ip` | `K/arch/arm64/boot/dts/exynos/google/gs101.dtsi:2463–2482, 2728–2825` |
| Lesewege bei Domäne aus | `frame_count`, debugfs `decon`/`dpp`/`dsim`/`*-regs` nur über `pm_runtime_get_if_active` | `G/gs101_decon.c:114–127, 156–159, 193–196`; `G/gs101_dsim.c:199–202, 236–239` |
| DRM-Kern | Self-Refresh-Übergänge (`crtc_needs_disable`, Duplizieren, `alter_state` in `drm_atomic_helper_check`) | `DRM/drm_atomic_helper.c:1135, 1141–1170`; `DRM/drm_atomic_state_helper.c:183–185` |
| Panel-Bridge | Upstream `panel.c` überspringt prepare/enable/disable/unprepare im Self-Refresh | `DRM/bridge/panel.c:113–187`; Port nutzt sie: `G/gs101_dsim.c:656` |
| Flip-Ereignis bei inaktivem CRTC | Port ohne Vblank: `no_vblank = 1`, `drm_atomic_helper_fake_vblank` im Tail (wie bei Display aus) | `G/gs101_drm_drv.c:171–187`; `DRM/drm_atomic_helper.c:705–708` |
| Notschalter | `dsim_keep`, `decon_keep`, `pd_keep` | `G/gs101_dsim.c:61–63`; `G/gs101_decon.c:45–47`; `G/gs101_drm_drv.c:37–39` |

### 2.2 Fehlt

| Baustein | Stand im Port [B] | Android-Vorbild |
|---|---|---|
| ULPS-Folgen | nur Stopp/Init; ESCMODE-ULPS-Bits und DPHY_STATUS-ULPS-Bits fehlen in `G/gs101_regs.h:71–108`; Ablaufformat kennt kein Warten (nur W/RMW/POLL/POLL_FRAME, `G/gs101_seq.h:37–41`) | `CAL/dsim_reg.c:1959–2000, 2189–2232` |
| DSIM-Runtime-PM | Treiber ohne `.pm` (`G/gs101_dsim.c:836–843`), Runtime-PM nur als Domänenreferenz | `A/exynos_drm_dsim.c:2807–2853, 2747–2748` |
| Weckweg für DSI-Befehle | Transfer lehnt im Zustand „aus“ ab (`-ENODEV`, `G/gs101_dsim.c:512–516`) | `A/exynos_drm_dsim.c:2341–2378` |
| Gerätelink DSIM→DECON, DECON-Takte im Runtime-Resume | Takte nur in `gs101_pd_on/off` (`G/gs101_drm_drv.c:83–114`) | `A/exynos_drm_dsim.c:347–358`; `A/exynos_drm_decon.c:2280–2332` |
| Self-Refresh-Zweige | DECON/DSIM kennen nur an/aus; DECON-disable ohne `pd.held` = „Einschalten gescheitert“ (`G/gs101_decon.c:479–484`) | 1.4, 1.5, 1.9 |
| Zustände | DECON: kein HIBERNATION (`G/gs101_hw.h:47–53`); DSIM: kein ULPS (`G/gs101_dsim.c:65–70`) | `A/exynos_drm_decon.h:50` |
| Steuerung | fehlt (Zeitgeber, Sperrzähler, Eintritts-Commit, Schalter) | `A/exynos_drm_hibernation.c` als Ganzes |
| `atomic_commit` mit Stall-Regel, äußerer Tail mit Sperre | `drm_atomic_helper_commit` (`G/gs101_drm_drv.c:189–194`) | `A/exynos_drm_drv.c:472–514, 561–638` |
| `self_refresh_aware` | Bridge-Connector setzt es nicht [V: Vorgabe 0] | `P/panel-samsung-drv.c:2236–2237` (nur Command-Mode) |
| Rettung | läuft nur bei `state->active` → im Self-Refresh übersprungen (`G/gs101_dsim.c:293–295`) | – (Android: Rettung über `decon_trigger_recovery`) |
| System-Suspend | `drm_mode_config_helper_suspend` (`G/gs101_drm_drv.c:340–352`) – Hibernation-Arbeit müsste vorher ruhen | 1.9 |
| Diagnose | – | debugfs `hibernation` (`A/exynos_drm_debug.c:1473–1521`), Ereignislog |

### 2.3 Bewusste Abweichungen (Vorschlag, im Ledger zu führen)

| Punkt | Android | Port-Vorschlag | Begründung |
|---|---|---|---|
| DECON-Reset beim Eintritt | nur nach Zeitüberschreitung | wie bisher bei Display aus: Stopp **und** Reset von DECON/DSC, DPP mit Reset | ein erprobter Weg für beide Fälle (Domäne aus, Prüfstufe `pd_keep=1`); bei Domänen-Aus ohne Wirkung; DPP-Reset ist schon 5c-Abweichung |
| System-Suspend | Hibernation statt Abschalten (für AOD) | bleibt `drm_mode_config_helper_suspend` (Display ganz aus); vorher Steuerung sperren, Arbeit abbrechen | Phosh hat kein AOD, S.1-Design (`G/gs101_drm_drv.c:334–339`) |
| `early_wakeup` | sysfs, Nutzer HWC | nicht übernehmen | kein Nutzer unter Phosh; Nachrüsten jederzeit möglich |
| Vblank-Sperre | `block` solange Vblank an | entfällt | Port ohne Vblank (`G/gs101_drm_drv.c:171–175`); kommt Vblank, Sperre nachziehen |
| Arbeit auf dem DECON-kthread (SCHED_FIFO) | ja | eigene geordnete Workqueue | Port-Commits laufen auf `system_dfl_wq` (`DRM/drm_atomic_helper.c:2316`); Reihenfolge sichern Sperren und Commit-Abhängigkeiten |
| BTS | Stimmen 0 | entfällt | Port hat keine QoS-Stimmen der Anzeige (`grep qos G/`: nur RDMA-QoS-Tabelle) |

## 3. Risiken

| Risiko | Was bekannt ist | Folge | Gegenmaßnahme |
|---|---|---|---|
| **Registerzugriff auf stromlose Blöcke bei Display an** | [B] CLAUDE.md „Anzeige stromlos (5d.2)“: jeder Zugriff auf DECON/DSC/DPP/DSIM/D-PHY/CMU_DPU/CMU_DISP/SYSREG_* bei Domäne aus hängt das Gerät auf. Bisher galt „Display an ⇒ Domäne an“; mit Hibernation nicht mehr. Kandidaten: Wächter-Warnung liest Register (`G/gs101_decon.c:261–266`), DECON-IRQ, DSIM-Transfer, Rettung, `gs101_dsim_log_stop` (`:533–546`), externe Skripte (`dpu-regdump.py`, `reg-probe.py`, regmap-debugfs `1c020000`/`1c221000`) | Hänger, Hard-Reset | Wächter vor dem Abgeben abbrechen (wie heute `:491`); Transfer nur mit Runtime-PM-Referenz; Rettung über Austritt; Liste aller `readl`/`writel` in `G/` gegen „Referenz gehalten?“ prüfen (Schritt 4); CLAUDE.md-Stolperfalle erweitern: Skripte nur mit `hibernation=0` oder `pd_keep=1` |
| **CMD_LOCK nach ULPS-Austritt** | [B] Port 5a: „nach TE-an sperrt der DSIM Befehle (CMD_LOCK, LINK_STATUS1 Bit 25) bis zur ersten Bildübertragung; danach frei, auch ohne Bilder“ (`docs/phase5/2026-10-13-phase5a-ledger.md:24`, `logbuch.md:255`, `K/drivers/gpu/drm/panel/panel-samsung-s6e3fc3.c:167–173`). Nach dem Austritt ist der DSIM frisch zurückgesetzt, TE läuft durch. [V] ob die Sperre dann greift. Port nutzt Bootloader-Werte für `CMD_TE_CTRL0/1` statt CAL (`G/gs101_dsim_seq.c:37–39`) | Helligkeitsbefehl in der Hibernation läuft in 80 ms Zeitlimit → Fehler → Rettung (Aus/An) | **Schritt 2 klärt das vor allem anderen.** Greift die Sperre: Androids Werte für `CMD_TE_CTRL0/1` prüfen (REA/CAL-Formel) statt umgehen; notfalls DSI-Befehl in der Hibernation per Austritt (Bild) statt nur DSIM-Wecken – als Abweichung |
| DSIM-Zugriff ohne cmu_dpu-Takte | [V] DSIM liegt in DISP; bisher lief jeder DSIM-Zugriff, während der DECON die fünf cmu_dpu-Gates hielt. In der Hibernation wecken DSI-Befehle nur DSIM und Domäne | SError beim Senden | wie Android: Gerätelink DSIM→DECON, DECON-Takte in dessen Runtime-Rückrufen (Schritt 3) – dann hält ein DSI-Befehl auch die Takte |
| EBUSY für phoc | [B] Upstream: nicht blockierender Commit, während der Eintritts-Commit noch kein `flip_done` hat → `-EBUSY` (`DRM/drm_atomic_helper.c:2397–2403`) | verworfene Bilder, Ruckler beim Aufwachen | Androids Stall-Regel im eigenen `atomic_commit` (Schritt 4) |
| Schwarzes oder gestörtes Bild | [V] falsche ULPS-Folge (z. B. LP-11 → LP-00 ohne Escape) kann den DDI verwirren; Panel-Bildspeicher bleibt laut 5a im Stillstand erhalten [B] | dunkles Bild bis Rettung | Androids Samsung-DDI-Folge 1:1; Schritt 2 mit Sichtkontrolle, 100 Zyklen |
| TE-Verlust/Trigger nach Austritt | [B] TRIG_CON-Polarität überlebt nur SW-Reset, nicht Domänen-Aus; die Init schreibt sie (5c/5d.2: Bild nach Domänen-Aus normal) | kein Bild nach Austritt | Austritt = erprobte Init; Abnahme „Bild nach Austritt“ in jedem Schritt |
| Rennen Eintritt ↔ Commit/Display aus | [B] Android: Mutex + Sperrzähler + Modeset-Sperren + Stall-Regel | doppelter Eintritt, Austritt ins Leere | Androids Logik unverändert; KUnit für die Zustandsentscheidung |
| DSI-Befehl während ULPS-Eintritt | [B] Android: Runtime-PM serialisiert (Resume wartet auf laufenden Suspend) | Befehl auf halb abgeschalteten DSIM | Transfer holt die Referenz **vor** `cmd_lock`, Rückrufe nehmen `cmd_lock` selbst (wie `state_lock`/`cmd_lock` bei Android) |
| Rettung im Self-Refresh | [B] `G/gs101_dsim.c:293–295` prüft `active` → keine Rettung | Hänger bleibt | `drm_atomic_crtc_effectively_active` prüfen, Hibernation sperren, Rettung = Aus/An aus dem Self-Refresh |
| Häufiges Ein-/Austreten | [V] phoc committet im Stillstand selten (Uhr, Cursor) | Energie je Zyklus, Latenz | Schritt 0 misst die Commit-Rate; Zähler in debugfs |
| Austrittslatenz | [B] Domänen-SMC je 0,15–0,27 ms (Spec 5d.2 §2); [V] dazu CMU-Rückschreiben, DECON-Init, PLL-Lock, ULPS-Austritt (100 µs) ≈ 1–3 ms | erstes Bild nach Leerlauf später | wie Android; messen (Schritt 4) |
| `frame_count` | [B] liest bei Domäne aus 0 (`G/gs101_decon.c:121–125`), beginnt nach jedem Aus bei 0 | Testskripte, die Stillstand am Zähler erkennen, werden irregeführt | debugfs `frame_dones` (Software) verwenden; CLAUDE.md |
| System-Suspend aus der Hibernation | [B] `drm_atomic_helper_suspend` dupliziert (aktiv = 1), schaltet dann ab → Weg „Display aus aus Self-Refresh“ (1.9) | Hänger im Schlafpfad | Steuerung vorher sperren; Weg in Schritt 4 einzeln abnehmen (20 × s2idle, 5 × deep) |
| Kaltstart „übernommen“ | [B] erster Eintritt stoppt den Bootloader-Zustand, Austritt = erste eigene Init (5c-Weg) | – | wie Display aus/an; Abnahme nach Kaltstart |

## 4. Umsetzungsplan

Grundsätze:
- **Androids Teile als Ganzes:** `exynos_drm_hibernation.c` wird zu `G/gs101_hiber.c` (Zähler, Zeitgeber, Eintritt,
  Austritt, Abbruch, Prüfung, Suspend), dazu Androids `exynos_atomic_commit`/`commit_tail` (Stall-Regel, Sperre), die
  ULPS-Funktionen aus `exynos_drm_dsim.c` und die CAL-Folgen. Keine eigenen Varianten, keine Versuchsreihen mit
  Zeiten: 50 ms und 20 ms sind feste Android-Werte.
- **Schalter `gs101_drm.hibernation`** (bool, 0644, **Vorgabe 0**, Kernel-Zeile oder Laufzeit), mit Androids
  debugfs-Semantik beim Umschalten: 0 = `block_exit` + aus, 1 = an + `block` + `unblock_enter`
  (`A/exynos_drm_debug.c:1504–1513`). `decon_keep=1` oder `dsim_keep=1` sperren die Hibernation. `pd_keep=1` lässt sie
  zu, hält aber die Domänen an (Prüfstufe).
- Zustandsentscheidungen als reine Funktionen in `G/gs101_hw.c` mit KUnit (wie `gs101_decon_enable_act`).
- Jeder Schritt = eigener Commit, RAM-Start mit Rettungsmarke `oriole-testboot`, Abnahme, Logbuch; geflasht erst nach
  bestandener RAM-Abnahme und Kaltstart-Prüfung.
- **Rückfall in jedem Schritt:** `echo 0 > /sys/module/gs101_drm/parameters/hibernation` (tritt sofort aus). Bei
  Hänger hilft der Watchdog bzw. ein Neustart in den geflashten Kernel (Schalter dort 0). Ab Schritt 5 zusätzlich
  `pd_keep=1`.

### Schritt 0 – Lesen am Gerät, ohne Kernel-Änderung

| Was | Wie | Wozu |
|---|---|---|
| Commit-Rate im Stillstand | debugfs `gs101-drm/decon` `frame_starts`/`frame_dones` über 60 s: Sperrbildschirm, Startbildschirm, Terminal mit Cursor, Einstellungen | wie oft die Hibernation verlassen würde |
| Helligkeitsänderungen | `/sys/class/backlight/s6e3fc3/brightness` alle 0,5 s über 5 min, automatische Helligkeit an/aus | wie oft DSI-Befehle in der Hibernation kämen |
| CMD_LOCK im Stillstand | debugfs `gs101-drm/dsim` `LINK_STATUS1` (Bit 25) bei stehendem Bild, mehrmals | Ausgangswert für Schritt 2 |
| idle-ip | `gs101-cpupm/time_in_state` (r267): `dsim` bei Display an beschäftigt | Ausgangswert |
| Domänen | `pm_genpd_summary`: `dpu`/`disp` bei Display an `on` | Ausgangswert |
| Strom | Display an, stehendes Bild, Kabel ab, Lader aus: 2 × 10 min (`scripts/strom-mittel.py`) und ODPM (`tools/odpm/odpm.py`, alle Kanäle) | Vergleich für Schritte 4–6; welche Schiene die Anzeige-Logik trägt [V: S5M_VDD_INT] |

### Schritt 1 – ULPS-Folgen als Daten, KUnit (ohne Wirkung)

- `G/gs101_regs.h`: ESCMODE `TX_ULPS_CLK_EXIT/CLK/DATA_EXIT/DATA` (Bits 0–3), DPHY_STATUS `ULPS_DAT` (7:4), `ULPS_CLK` (9)
  nach `CAL/regs-dsim.h:75–81, 112–122`.
- `G/gs101_seq.h`: neue Operation `GS101_OP_DELAY` (µs). Sonst müsste der Austritt in zwei Folgen zerfallen.
- `gs101_dsim_ulps_enter_seq()` = `dsim_reg_stop_and_enter_ulps` (Tabelle 1.6, Spalte 1).
- `gs101_dsim_ulps_exit_seq()` = Init-Folge bis vor „dsim_reg_start“ + Samsung-DDI-Austritt + Start
  (`G/gs101_dsim_seq.c:218–258` aufteilen).
- KUnit (`G/gs101_dsim_seq_test.c`): Registermodell meldet ULPS in DPHY_STATUS nach Anforderung. Geprüft werden die
  Schritt-Reihenfolge, „kein SYSREG-Reset im Eintritt“ und „Austritt endet mit demselben Registerbild wie die Init“
  (Bootloader-Dump).
- Abnahme: KUnit grün mit Gegenprobe (Lehre 5d.2: danach `touch`), W=1 sauber. Kein Gerätetest.

### Schritt 2 – ULPS-Probe per debugfs bei Display an (Messhilfe, danach entfernen)

- debugfs `gs101-drm/ulps-probe` (Schreiben `<ms>`), Muster `pd-test` aus 5d.2. Unter **allen Modeset-Sperren** läuft
  nacheinander:
  1. `gs101_decon_quiesce`
  2. ULPS-Eintritt, PHY isolieren
  3. `<ms>` warten
  4. Isolation aus, ULPS-Austritt
  5. ohne Bild ein Lesebefehl (`get_power_mode`) und ein Helligkeitsbefehl mit dem aktuellen Wert
- Ausgabe: DPHY_STATUS vor und nach jedem Schritt, LINK_STATUS1 (CMD_LOCK) direkt nach dem Austritt und nach dem
  Befehl, Zeiten, Ergebnis der Befehle. Domänen bleiben an; der DECON wird nicht angefasst.
- Abnahme (Nutzer schaut aufs Display):
  - Bild bleibt in jedem Zyklus stehen; nach dem Austritt zeichnet Touch normal.
  - 100 Zyklen mit 50 ms und 10 Zyklen mit 60 s ohne Fehler.
  - **CMD_LOCK nach dem Austritt: 0 und Befehle gehen**. Ist es 1 oder hängt der Befehl, geht es mit Schritt 3 erst
    nach Klärung weiter (REA der `CMD_TE_CTRL`-Werte, Risiko 2).
- Rückfall: Datei nicht benutzen. Hängt das Bild, `recover`.

### Schritt 3 – DSIM-Runtime-PM wie Android (ohne Auslöser)

- DSIM-Zustand `GS101_DSIM_ULPS`.
- Runtime-Rückrufe: Suspend = ULPS-Eintritt nur aus „an“/„übernommen“, Resume = ULPS-Austritt nur aus ULPS, je mit
  idle-ip ruhend bzw. beschäftigt; `cmd_lock` im Rückruf.
- Autosuspend 20 ms.
- Transfer: `pm_runtime_resume_and_get` vor `cmd_lock`, danach `mark_last_busy` + `put_autosuspend`.
- Gerätelink DSIM→DECON (`DL_FLAG_PM_RUNTIME`). Die DECON-Takte wandern aus `gs101_pd_on/off` in die Runtime-Rückrufe
  des DECON (wie `decon_runtime_suspend/resume`).
- Ohne Auslöser hält der DSIM bei Display an weiter seine Referenz: Das Verhalten ändert sich nicht.
- Abnahme:
  - 20 × Display aus/an, Helligkeitsschleife, `recover`, glmark2 ≥ 800
  - `pm_genpd_summary`/Zähler unverändert gegen Schritt 0
  - KUnit für die Rückrufentscheidung
- Rückfall: Paket/Abbild davor (kein Laufzeitschalter nötig, da ohne Auslöser).

### Schritt 4 – Steuerung und Self-Refresh-Zweige, Prüfstufe mit Domänen an

- `G/gs101_hiber.c` nach `A/exynos_drm_hibernation.c`, Arbeit auf einer eigenen geordneten Workqueue.
  - **Sperren:** CRTC-`atomic_check` (Umschalten bei `active`), äußerer Tail, Rettung, System-Suspend
    (`gs101_drm_sys_suspend`: sperren + Arbeit abbrechen; Resume: `unblock_enter`), `decon_keep`/`dsim_keep`.
  - **debugfs `gs101-drm/hibernation`:** an/aus, `block_cnt`, Eintritte, Austritte, EBUSY-Abbrüche, Zeit in der
    Hibernation, letzte Ein-/Austrittsdauer.
- **Eigenes `atomic_commit`** nach `A/exynos_drm_drv.c:561–638` (Stall-Regel) und äußerer Tail nach `:472–514`.
  Der innere Tail `gs101_drm_commit_tail` bleibt.
- **Encoder-`atomic_check`:** `conn_state->self_refresh_aware = true` (Command-Mode, wie `P/panel-samsung-drv.c:2237`).
- **DSIM-Encoder-disable**, neuer Zustand mit `self_refresh_active`: Quiesce, dann die Display-an-Referenz direkt per
  `pm_runtime_put_sync` abgeben (nicht über `gs101_pd_off`, damit `pd_keep` die Domänen hält, ULPS aber trotzdem
  kommt). TE-Pin bleibt an.
- **DSIM-Encoder-disable**, alter Zustand Self-Refresh (Display aus aus der Hibernation): erst Referenz holen
  (ULPS-Austritt), dann normaler Stopp (`A/exynos_drm_dsim.c:536–546`).
- **DSIM-Encoder-enable**, alter Zustand Self-Refresh: Referenz holen (ULPS-Austritt).
- **DECON:** neuer Zustand `GS101_DECON_HIBERNATION`.
  - Disable mit Self-Refresh: der heutige Stopp samt Reset und DPP-Abschaltung (Abweichung 2.3), Zustand
    HIBERNATION, `power_off`.
  - Enable aus HIBERNATION: `power_on`, Init, IRQ-Folge, Zustand ON.
  - Disable aus HIBERNATION: nur Zustand OFF.
- Rettung: `effectively_active` prüfen, vorher `block_exit`.
- Abnahme mit `hibernation=1`, **`pd_keep=1`**:
  - Stillstand → nach 50 ms Eintritt (Zähler), `gs101-cpupm` meldet `dsim` ruhend, Bild steht.
  - Wischen, Scrollen, Tastatur ohne Ruckler; im Journal keine phoc-Fehler „Device or resource busy“.
  - Helligkeitsregler in der Hibernation: Wert kommt an, kein DSI-Zeitlimit, keine Rettung.
  - Display aus und an aus der Hibernation, 20 Zyklen.
  - glmark2 (Dauerbilder, keine Hibernation) ≥ 800; `recover` aus der Hibernation.
  - 20 × s2idle, 5 × deep (`scripts/aufwach-loop.sh`) aus der Hibernation heraus.
  - 30 min Nutzung; Austrittsdauer im debugfs.
- Rückfall: Schalter 0.

### Schritt 5 – Domänen aus in der Hibernation

- `pd_keep=0`. Vorab per `grep` alle Registerzugriffe in `G/` gegen „Referenz gehalten?“ abhaken (Risiko 1).
- Abnahme:
  - `pm_genpd_summary` in der Hibernation `dpu`/`disp` `off-0`; CMU_DISP-Rückschreiben zählt je Austritt
    (debugfs `decon`).
  - Helligkeit in der Hibernation (weckt jetzt Domäne und DECON-Takte über den Gerätelink).
  - debugfs-Lesen und `clk_summary` in der Hibernation ohne Hänger.
  - Abnahme aus Schritt 4 wiederholen; danach Kaltstart.
- Rückfall: `pd_keep=1` (Laufzeit) bzw. Schalter 0.
- Danach CLAUDE.md ergänzen: Stolperfalle „Anzeige stromlos auch bei Display an (Hibernation)“, Notschalter
  `gs101_drm.hibernation=0`.

### Schritt 6 – SICD bei Display an messen

- Voraussetzung: Schritt 5 und CPD/SICD-Plan Schritt 9 (`gs101_sicd_betrieb`).
- Ablauf: Display an, stehendes Bild, Kabel ab, WLAN verbunden (Bus ruht dank r253) bzw. aus.
- Gemessen wird `sicd` in `gs101-cpupm/time_in_state` (Eintritte steigen nur in der Hibernation),
  `acpm-flexpmu.py` `sicd_soc`, Strom 2 × 10 min gegen Schritt 0 und Schritt 5.

### Schritt 7 – Android-Feinheiten

- **`skip_update`:** Austritt ohne neue Ebene/Farbverwaltung sendet kein Bild (`A/exynos_drm_crtc.c:207–223`). Nur,
  wenn Schritt 0 zeigt, dass es solche Commits nennenswert gibt [V: unter phoc fast immer neuer Puffer].
- `early_wakeup` bleibt weg (2.3).

### Schritt 8 – Vorgabe an

- Nach einem Alltagstest von mindestens einem Tag (Akkubilanz gegen Schritt 0): Gerätepaket
  `kernel-cmdline.conf` mit `gs101_drm.hibernation=1`.
- Danach `docs/status.md`, `docs/offene-tests.md` und CLAUDE.md (Notschalter, Stolperfallen, `frame_count`)
  nachführen.

## 5. Offene Punkte und was am Gerät gelesen werden muss

1. [V] **CMD_LOCK nach dem ULPS-Austritt** bei laufendem TE (Schritt 2). Falls die Sperre greift: Warum nicht unter
   Android? Kandidaten sind die `CMD_TE_CTRL0/1`-Werte (Port: Bootloader `0x40`/`0x2B343138`, CAL-Formel `0x15`/`0x2B4B3221`,
   `G/gs101_dsim_seq.c:37–39`) und das Packet-Go-Verhalten.
2. [V] Braucht ein DSIM-Zugriff cmu_dpu-Gates? Mit dem Gerätelink (Schritt 3) ist das egal, ohne ihn nicht.
3. [V] Geht unter Android `pd_disp` in der Hibernation mit aus, oder hält das Debug-Gerät `dbgdev-pd-disp`
   (`D/gs101-pm-domains.dtsi:300–303`) sie an? Für den Port ist das ohne Belang (gleiche Struktur, kein solches Gerät).
4. [V] Wie oft committet phoc im Stillstand, und wie oft ändert sich die Helligkeit (Schritt 0)?
5. [V] Wie lange dauern Ein- und Austritt im Port (Schritt 4, debugfs)? Erwartet 1–3 ms für den Austritt.
6. [V] Welche ODPM-Schiene trägt DPU/DISP und die D-PHY? Liegt der Gewinn innerhalb der Auflösung? (Schritt 0/5)
7. [V] ACPM-DVFS „disp“: Android senkt die DISP-Stimme in der Hibernation auf 0 (BTS). Der Port stimmt nie ab; die
   Stufe bleibt, wie Bootloader/Firmware sie setzen (Statusvermerk 2026-11-12: „bei Display an hält DISP (400 MHz) die
   Versorgung“). Ob DISP-Stufe und Domänen-Aus zusammenspielen, gehört in einen eigenen Punkt.
8. [V] Bleibt das Bild bei sehr langem ULPS (Minuten) ohne Artefakte? Unter Android Alltag; im Port in Schritt 2 mit
   60 s und in Schritt 4 im Alltag prüfen.
9. Nicht gelesen: HWC-Seite von Android (wer `early_wakeup` schreibt), Androids Laufzeit-Vblank-Verhalten. Für den Port
   ohne Vblank ohne Belang.

## 6. Stromgewinn (Einschätzung)

| Anteil | Grundlage | Wert |
|---|---|---|
| DSIM: PLL aus, PHY isoliert | [B] 5b bei Display aus: 243 → 237 mA (`docs/roadmap.md:19–20`) | **≈ −6 mA [V: Übertrag auf Display an]** |
| DECON/DSC/DPP gestoppt + zurückgesetzt | [B] 5c bei Display aus: 237 → 233 mA (`docs/roadmap.md:21`) | **≈ −4 mA [V]** |
| Domänen DPU/DISP aus | [B] 5d.2: „Strom-Gewinn im Messrauschen“ (`docs/roadmap.md:23`, Spec 5d.2 §6) | ≈ 0 |
| SICD bei Display an | [B] s2idle-Messung: SICD ≈ −10…20 mA (CPD/SICD-Plan 5.10, Logbuch 2026-10-18); [V] im Betrieb weniger (10-ms-Schwelle, Hintergrundlast, Commits) | **0 bis −20 mA [V]** |
| Panel | bleibt unverändert an (L22M_DISP_VCI, `docs/suspend/2026-11-24-odpm-deep-zerlegung.md:34`) | 0 |

Zusammen bei stehendem Bild etwa **−10 mA direkt, bis −30 mA mit SICD [V]**, gegen rund 320 mA wach mit Display an
(`logbuch.md:852`). Das sind 3–10 %. Die Gauge löst nur etwa 6 mA auf (CLAUDE.md, Schritt (0)); belastbar ist das erst
mit ODPM und längeren A/B-Fenstern (Schritte 0, 5, 6). Der zweite Nutzen ist unabhängig vom Betrag: Die Anzeige sperrt
bei stehendem Bild den Systemleerlauf nicht mehr. So ist es bei Android, und erst damit kann SICD bei wachem Gerät
überhaupt greifen.

Umfang [V]: rund 600 Zeilen. Davon etwa 200 Steuerung, 150 DSIM-ULPS/Runtime-PM, 100 DECON-Zweige und Zustände,
120 `atomic_commit`/Tail, dazu KUnit und Abläufe.

## Stand 2026-11-27 10:14 – ULPS-Austritt geklärt

- **Ursache der 2–5 % gescheiterten Austritte:** Ein TE-Ereignis während der Neueinrichtung des DSIM (Init + ULPS-Teil, ~0,7 ms) versetzt ihn in `CMD_MODE` + `CMD_LOCK` (LINK_STATUS1 0x06000000, Bits laut Androids `regs-dsim.h`). Dann geht nur die Taktlane in ULPS, die Datenlanes nehmen keine Escape-Anforderung an (DPHY_STATUS 0x20f), und erst ein Bild löst die Sperre. Eine Wiederholung 2 ms später scheitert ebenso; Warten auf den Stop-Zustand hilft nicht.
- **Abhilfe (bewusste Abweichung von Android):** TE-Pin vor dem ULPS-Eintritt per pinctrl aus, nach Austritt und Start wieder an. ULPS-Probe: 0 TE-Fehler in 349 Proben mit TE aus (r276/r278) gegen 22 in 600 mit TE an. Befehle nach dem Wiedereinschalten von TE laufen (NOP, get_power_mode). Android trifft den Fall kaum, weil seine Austritte aus Commits am Vsync kommen.
- Umgesetzt in der ULPS-Probe (Kernel r278, geflasht) und im Runtime-PM des DSIM auf `vorarbeit-hiber` (`261a4ee2c`, auf `2e5c1de31` gehoben, KUnit 45/45).
- **Nächster Schritt:** RAM-Test des Hibernation-Zweigs mit `gs101_drm.hibernation=1` bei Display an (Bild, Touch, Helligkeit, Zähler `rpm_ulps_in/out/err` im debugfs `dsim`), am besten mit dem Nutzer am Handy.

## Stand 2026-11-30 09:05 – Schritt 4 am Gerät abgenommen (r279/r280, RAM), Schritt 5 vorbereitet

- **Kernel r279** = r278 + `vorarbeit-hiber` (Patch 0162, Schalter `gs101_drm.hibernation`, Vorgabe 0). **r280** = r279 +
  `7b4bd5e07` (Legacy-DPMS bleibt in der Hibernation an, s. u.). Abnahmeskript `scripts/hiber-abnahme.sh` (Teile
  `regress`, `deep`, `hiber`), Protokoll `/var/tmp/hiber-abnahme.log`.
- **Regression mit Schalter 0** (r279): 10× Display aus/an per virtueller Power-Taste – nach „aus“ alle fünf DPU-Gates
  (`clk_enable_count`) 0 und `dpu`/`disp` `off-0`, nach „an“ Zustand „an“, Bildzähler läuft, Panel-ID jedes Mal gleich.
  3× deep (RTC 20 s): Gates über deep 0, Display danach normal. r280: `recover` 3× bei Display an (3 Rettungen, Zustand
  „an“), danach aus/an normal; s2idle siehe Logbuch.
- **Hibernation mit `pd_keep=1`** (Prüfstufe Schritt 4; 20 Commits per Lautstärke-OSD, zweimal Display aus aus der
  Hibernation): r279 89 Eintritte/88 Austritte, r280 95/92 (+2× ganz aus), **0 Fehler**, DSIM-ULPS 97/97, Austritt
  0,7–1,7 ms, Eintritt 0,1–0,4 ms. „Display aus aus der Hibernation“ (Sleep-in mit stehendem DECON, offener Punkt
  oben) läuft. Bild und Touch nicht per Auge geprüft (kein Nutzer am Handy).
- **Befund DPMS:** `drm_atomic_helper_update_legacy_modeset_state()` setzt `connector->dpms` aus `crtc_state->active`;
  in der Hibernation (active 0, self_refresh_active 1) meldete sysfs `dpms` „Off“ bei stehendem Bild. Der
  Einschlafdienst liest genau diesen Wert und hätte ohne Kabel bei eingeschaltetem Display schlafen gelegt. Ab r280
  setzt der gs101-Commit-Tail ihn bei Self-Refresh auf „On“ (bewusste Abweichung vom Legacy-Verhalten des Kerns;
  Android liest den Wert nicht). Am Gerät: 20/20 Proben in der Hibernation „On“.
- **Nächster Schritt: Schritt 5** (`pd_keep=0`). Vorab die Prüfung aller Registerzugriffe gegen „Referenz gehalten?“
  (Risiko 1) – läuft als unabhängige Durchsicht. Bild/Touch/Helligkeit in der Hibernation mit dem Nutzer ansehen.

## Stand 2026-11-30 09:30 – Schritt 5 am Gerät (r281, RAM)

- **Durchsicht vorab** (unabhängiger Agent, nur Lesen, Zweig `7b4bd5e07`): Im Treiber greift kein Pfad bei
  Hibernation + `pd_keep=0` ohne gehaltene Referenz und laufende Takte auf Register zu (sysfs `frame_count`, debugfs
  `decon`/`dpp`/`dsim` über `pm_runtime_get_if_active`; Flip-Wächter und DECON-IRQ durch die Reihenfolge
  `cancel_delayed_work_sync`/`disable_irq` vor `gs101_pd_off`; DSI-Transfer weckt über den Gerätelink erst DISP, dann
  DPU samt CMU_DISP-Rückschreiben und Gates, dann den ULPS-Austritt; Systemschlaf verlässt den Self-Refresh vor
  `suspend_late`). Risiken außerhalb: `/dev/mem`-Skripte und regmap-debugfs (Stolperfalle in CLAUDE.md eingetragen).
  Einziger Wettlauf: Messhilfe `ulps-probe` gegen den sperrenlosen Eintritts-Tail → **r281** (`vorarbeit-hiber`
  `ulps-probe bei eingeschalteter Hibernation sperren`) lehnt sie bei gesetztem Schalter mit `-EBUSY` ab.
- **Abnahme** (`hiber-abnahme.sh hiber0 20`, 09:23): In der Hibernation `dpu`/`disp` `off-0`, alle fünf DPU-Gates 0.
  100 Eintritte, 98 Austritte (+1× ganz aus), **0 Fehler**, Domänen 101× an/102× aus, **kein `-110`**, DSIM-ULPS
  106/106, Austritt bis 2,0 ms. Helligkeit ±1 in der Hibernation 4× (weckt DSIM und Domänen, keine Rettung). Display
  aus aus der Hibernation und wieder an 2/2. DPMS in allen Proben „On“. Bild/Touch nicht per Auge geprüft.
- **Strom bei stehendem Bild** (ODPM je 20 s, USB am Kabel, `hibernation` 0 → 1): Bucks 641,6 → 628,6 mW, Satz 1
  787,5 → 771,9 mW (L3M −5, L4M −6,5, LLDO3 −7 mW). Direkte Ersparnis also ~15 mW, im Rauschen der CPU-Schienen.
  Der Hebel ist Schritt 6 (SICD bei Display an); am Kabel sperren ihn USB und der WLAN-Link ohnehin.
- **Schritt 6 erstmals gemessen** (r281, USB nachgestellt ab, Lader aus, Display an, je 40 s, `pd_keep=0`): mit
  Hibernation **50 SICD-Eintritte** (`gs101-cpupm/time_in_state`), ohne 0 – dann sperrt `1c2c0000.dsi`. ODPM-Bucks
  404,4 → 391,1 mW. Häufigste verbleibende Sperre: `14520000.pcie` (WLAN-Link, ~70 % beschäftigt; bei Display an
  fragt NetworkManager alle 6 s die Station ab – Android fragt die Signalstärke bei Display an alle 3 s ab).
- **r281 geflasht** (09:32), Schalter weiter Vorgabe 0. `haupt-r193` per Fast-Forward auf `386443343`.
- **Offen:** Sichtprüfung mit dem Nutzer (Bild bleibt stehen, Touch, Helligkeit, Scrollen/Video), danach Schritt 8
  (Alltagstest ≥ 1 Tag mit Schalter an, dann Vorgabe).
