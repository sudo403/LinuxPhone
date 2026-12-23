# S.1b WLAN bleibt im Schlaf verbunden – Implementation Plan

> Ausführung inline (executing-plans), Ledger `docs/suspend/2026-10-17-s1b-ledger.md`. Steps mit Checkbox (`- [ ]`).

**Goal:** Im s2idle bleibt WLAN verbunden; eingehende Daten wecken das Handy über die Leitung `wl_host_wake` (gpa7-0) und kommen an.

**Architecture:** (1) Gerätebaum: `wl_host_wake` + Pinsteuerung am `wlan`-Knoten; (2) bcmdhd: Out-of-Band-Host-Wake wieder an (`CONFIG_BCMDHD_OOB_HOST_WAKE`), OOB-IRQ als Weckquelle; (3) Gerätepaket: Hook nimmt WLAN nicht mehr herunter (Schalter `WLAN_IM_SCHLAF`), NetworkManager `wifi.wake-on-wlan`, damit NM beim Einschlafen nicht trennt. Dazu die Review-Befunde aus S.1 (gs101-drm drvdata, udev `bind`, C2 zurückstellen, bcmdhd-`extern`).

**Tech Stack:** Linux 7.3 (`linux/` Baurechner, Zweig `g1-gps`), bcmdhd (`bcmdhd/`, Zweig `oriole`), pmbootstrap/abuild, systemd-sleep, NetworkManager 1.58, udev, Python 3 (ntfy-Abo).

**Spec:** `docs/superpowers/specs/2026-10-17-pixel6-s1b-wlan-im-schlaf-design.md`

## Global Constraints
- Bauen auf dem Baurechner (tmux `pixel6-build`, Befehle in `bash -c '…'` wegen zsh-Korrektur), `pmbootstrap build --lax`. Kernel-Commits mit `user.email=user@example.org`. pmaports nie pushen; nach jedem `local:`-Commit `patches/pmaports/` neu exportieren.
- Neue Stände zuerst **nur im RAM** (`fastboot stage`/`boot`), Paket vorher per `apk add` aufs Handy. Flashen erst nach Abnahme 1–5 und nur mit ausdrücklicher Freigabe.
- Schlaftests per Timer-Unit nach SSH-Abmeldung (Block-Inhibitor), Ping-Wächter alle 2 s, Hänger erst nach ≥ 120 s Stille; Tasten-Tests nur mit „JETZT“; das Handy sieht in Tests eingefroren aus (Nutzer vorher sagen).
- Nach jedem Task: Logbuch, Status in `CLAUDE.md`, Ledger, Commit + Push.
- Notschalter S.1 bleiben gültig (`99-kein-suspend.conf`, `pd_keep`).

## Review Focus
1. Firmware-Trap nach > 30 s D3 verschwindet mit verdrahteter Weckleitung (sonst Spec 3.5).
2. NetworkManager trennt beim Einschlafen nicht (mit `wake-on-wlan`) und baut nach dem Aufwachen nicht neu auf.
3. Weckstürme durch Rundsendungen.
4. S.1-Verhalten bei `WLAN_IM_SCHLAF=aus` unverändert.

## Dateien

| Datei | Änderung |
|---|---|
| `linux/arch/arm64/boot/dts/exynos/google/gs101-pixel-common.dtsi` | `wlan`: `wl_host_wake = <&gpa7 0 GPIO_ACTIVE_HIGH>`, `pinctrl-0 = <&wlan_host_wake>`; Pingruppe `wlan-host-wake-pins` (gpa7-0, EINT, Pull-down) → Patch 0008 |
| `linux/drivers/gpu/drm/gs101/gs101_drm_drv.c` | Review 1: drvdata erst nach erfolgreichem `drm_dev_register()` → Patch 0006 |
| `bcmdhd/Kbuild` | `CONFIG_BCMDHD_OOB_HOST_WAKE=y`, `CONFIG_BCMDHD_GET_OOB_STATE=y` (+ `DHDCFLAGS`) wie Google |
| `bcmdhd/dhd_custom_google.c` | GPIO-API für 7.3 prüfen (`of_get_named_gpio`); Review 5: `extern gs101_pcie_link_an` aus dem `#ifdef` |
| `bcmdhd/dhd_linux*.c`/`dhd_pcie_linux.c` | nur falls nötig: `enable_irq_wake` der OOB-IRQ im Suspend |
| `pmaports/…/linux-postmarketos-gs101/*` | Patches 0006/0008 neu, `bcmdhd-oriole.diff`, pkgrel 68 |
| `pmaports/…/device-google-oriole/oriole-s2idle.sleep` | Schalter aus `/etc/oriole-s2idle.conf` (`WLAN_IM_SCHLAF=an|aus`, Standard `an`); C2-Werte sichern/zurückschreiben (Review 3) |
| `pmaports/…/device-google-oriole/90-oriole-wakeup.rules` | `ACTION=="add|bind|change"` (Review 2) |
| `pmaports/…/device-google-oriole/90-oriole-wlan.conf` | `[connection]` `wifi.wake-on-wlan=…` (Wert in Task 4 festgelegt) |
| `pmaports/…/device-google-oriole/APKBUILD` | Konfigdatei, pkgrel 15 |
| `scripts/s1-test.sh` | Weg „c“ mit WLAN-Zustand vorher/nachher (NM-Aktivierungen, BSSID) |
| `tools/ntfy-abo/ntfy-abo.py` (neu) | ntfy-Abo auf dem Handy: Verbindung offen halten, Nachrichten mit Ankunftszeit loggen |

---

### Task 1: Gerätebaum-Weckleitung und gs101-drm-drvdata

- [ ] **Step 1:** DT im `linux/` des Baurechners: Pingruppe `wlan_host_wake: wlan-host-wake-pins { samsung,pins = "gpa7-0"; samsung,pin-function = <GS101_PIN_FUNC_EINT>; samsung,pin-pud = <GS101_PIN_PULL_DOWN>; }` beim FAR_ALIVE-pinctrl (neben `key_voldown`), `wlan`-Knoten um `wl_host_wake` und `pinctrl-names/-0` ergänzen. `make dtbs` (W=1) für `gs101-oriole.dtb`, `dtc -I dtb` gegenprüfen.
- [ ] **Step 2:** `gs101_drm_bind()`: `dev_set_drvdata(dev, drm)` erst nach erfolgreichem `drm_dev_register()`; Unbind/Shutdown/System-Sleep prüfen auf `NULL`. Bau W=1, KUnit `drivers/gpu/drm/gs101` (39/39).
- [ ] **Step 3:** Kernel-Commit(s), Export `scripts/export-gs101-display.sh` (0006, 0008).

### Task 2: bcmdhd mit OOB-Host-Wake

- [ ] **Step 1:** `bcmdhd/Kbuild`: OOB-Optionen wie `google-basis`. `dhd_custom_google.c`: `of_get_named_gpio` unter 7.3 bauen (sonst `gpiod`), Review 5 (Deklaration aus dem `#ifdef`).
- [ ] **Step 2:** Suspend-Pfad lesen: Wo wird die OOB-IRQ angefordert (`dhdpcie_oob_intr_register`), mit welchem Trigger, wird `enable_irq_wake` gesetzt? Fehlt es, ergänzen.
- [ ] **Step 3:** Externer Bau gegen `linux-c2` ohne Warnungen; bcmdhd-Commit; `scripts/export-bcmdhd.sh`; Kernelpaket pkgrel 68, `pmbootstrap checksum`, Bau; pmaports-Commit.

### Task 3: Gerätepaket r15

- [ ] **Step 1:** Hook: `/etc/oriole-s2idle.conf` lesen (fehlt → `an`); bei `an` kein `ip link set wlan0 down`; C2-Werte je CPU nach `/run/oriole-s2idle-c2` sichern und in `post` genau diese zurückschreiben.
- [ ] **Step 2:** udev-Regel `ACTION=="add|bind|change"`.
- [ ] **Step 3:** `90-oriole-wlan.conf` um `[connection]` `wifi.wake-on-wlan=` ergänzen (vorläufig `any`; endgültig nach Task 4).
- [ ] **Step 4:** pkgrel 15, checksum, Bau, pmaports-Commit, Export.

### Task 4: RAM-Boot und erste Gerätetests

- [ ] **Step 1:** r68 + r15 installieren, Abbilder holen (`stock/s1b-r68-r15/`), RAM-Boot. Erwartet: `/proc/interrupts` zeigt die WLAN-Host-Wake-IRQ (gpa7-0), `/sys/class/wakeup` die Quelle, WLAN verbindet wie bisher.
- [ ] **Step 2:** WoWLAN-Zustand: NM-Verbindung mit `wake-on-wlan` aktiviert → Kernel-WoWLAN gesetzt (Prüfung über NM-Log/`nmcli`; `iw` ggf. installieren). Ein Zyklus Weg c (60 s): NM trennt nicht (keine `DISCONNECTED`/`state change` im Journal), nach dem Aufwachen gleiche Adresse/BSSID. Trennt NM doch → Ruling (Spec 3.3).
- [ ] **Step 3:** Trap-Test: ein Schlaf 120 s mit WLAN verbunden → kein `TRAP`/`HANG` im dmesg (Review Focus 1). Trappt es weiter → Ruling (Firmware-Analyse oder Spec 3.5).

### Task 5: Abnahme 1 – verbunden durch den Schlaf
- [ ] 20× Weg c à 60 s + 1× ≥ 10 min, WLAN-Zustand vor/nach jedem Zyklus im Testlog, dmesg ohne TRAP/HANG.

### Task 6: Abnahme 2 – Wecken über ntfy.sh
- [ ] `tools/ntfy-abo/ntfy-abo.py` aufs Handy (zufälliges Thema), als Timer-Unit starten; Schlaf mit Rückfall-Wecker 120 s; Laptop sendet nach 30 s `curl -d "test <zeit>" https://ntfy.sh/<thema>`. Erwartet: Handy wacht vor dem Wecker auf, IRQ-Differenz zeigt die WLAN-Host-Wake-IRQ, das Abo-Log enthält die Nachricht. 3 Wiederholungen.

### Task 7: Abnahme 3/4 – Weckrate und Strom (Nutzer zieht das Kabel)
- [ ] Logger (`/var/tmp/strom-alltag.sh`) + Weckzähler; 30 min Kabel ab, Phosh-Leerlauf schläft nach 15 min ein; Weckvorgänge, Wachzeit, mittlerer Schlafstrom vs. 203 mA.

### Task 8: Abnahme 5/6, Flashen, Doku
- [ ] Kurzlauf Test T (Display an/aus, Power/RTC), Neustart nach Schlaf; Schalter `WLAN_IM_SCHLAF=aus` → S.1-Verhalten.
- [ ] Freigabe einholen, flashen, Doku (CLAUDE.md, Roadmap, offene Tests), Abschluss-Review.
