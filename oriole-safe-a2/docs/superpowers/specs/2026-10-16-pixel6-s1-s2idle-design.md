# Pixel 6 – Phase S.1: Suspend mit s2idle (Design)

**Umsetzung: offen.**
Stand 2026-10-16 · Roadmap „Suspend“ · nach dem Spike `docs/suspend/2026-10-16-suspend-spike.md` (Kernel r61 geflasht).

## 1. Ziel
Das Pixel 6 kann mit **s2idle** schlafen und wacht zuverlässig wieder auf: per Power-Taste, RTC (Wecker/Timer) und USB-C (Kabel/Lader). Danach funktionieren Display, Touch, WLAN (verbindet wieder), Bluetooth, GPS und das USB-Netz. Phosh legt das Handy im Akkubetrieb nach Leerlauf von selbst schlafen.

**Abnahme S.1:**
1. `pm_test` freezer, devices und platform mit `state=freeze` laufen durch, mit WLAN aus **und** mit WLAN an (verbunden).
2. `rtcwake -m freeze -s 30`: 20 Zyklen hintereinander ohne Hänger, danach Display, Touch, WLAN (verbunden ≤ 30 s nach dem Aufwachen), BT, GPS-Socket und USB-Netz in Ordnung.
3. Aufwachen per Power-Taste und durch Einstecken des USB-Kabels.
4. Strom im s2idle (Display aus, Kabel ab) gemessen und notiert, Vergleich mit Leerlauf ohne Suspend (~183 mA).
5. Phosh-Leerlauf-Suspend im Akkubetrieb: Handy schläft ein und lässt sich per Power-Taste wecken.
6. Neustart und Ausschalten nach mindestens einem Suspend funktionieren (im Spike hing das Herunterfahren nach `pm_test`).
7. `deep` bleibt gesperrt (`MemorySleepMode=s2idle`), Notschalter vorhanden.

**Nicht Teil von S.1:** `deep` und der Hänger beim CPU-Hotplug im Suspend (Folgephase S.2), GPU-Domänen, Stromoptimierung einzelner Treiber, Wecken durch WLAN-Pakete (WoWLAN).

## 2. Befunde (aus dem Spike)
- `pm_test` freezer/devices (freeze und mem) laufen durch → alle Treiber überstehen ihren normalen Suspend/Resume.
- `pm_test=platform` hängt mit `bcmdhd`; ohne `bcmdhd` (PCIe-Link bleibt) läuft es durch, auch mit BT und GPS. Mit `bcmdhd` hängt es auch bei WLAN aus und stromlosem Chip.
- Wir bauen bcmdhd ohne `DHD_PCIE_RUNTIMEPM` (`bcmdhd/Kbuild`), also gelten die „linux platforms“-PM-Ops: `.suspend = dhdpcie_pci_suspend`, `.resume = dhdpcie_pci_resume`, `.resume_early = dhdpcie_pci_resume_early` (`dhd_pcie_linux.c:265`). `resume_early` liest gleich zu Beginn `pcie_corereg(…ftn_ctrl.control)` über die BAR – bei stromlosem Chip bzw. Link aus friert ein solcher Zugriff auf gs101 den Bus ein. Das ist der erste Kandidat; `suspend`/`resume` (`dhdpcie_set_suspend_resume`) werden ebenfalls geprüft.
- `gs101-drm` hat keine `dev_pm_ops`. Nach `pm_test=platform` mit eingeschaltetem Display: 27× „kein Bildende“, DSI ohne Antwort, Treiber baut sich selbst neu auf, Phosh stürzt ab.
- s2idle braucht kein CPU-Hotplug (`pm_sleep_disable_secondary_cpus` nur bei `mem`); die CPUs gehen in cpuidle-C2 (im Betrieb vielfach erprobt, `CPU_INFORM` über `exynos-pmu`). Der Hänger der Stufe `processors` betrifft daher nur `deep`.
- Weckquellen laut `/sys/class/wakeup`: gpio-keys (Power), `s2mpg10-rtc`, tcpm/Lader, fts (Touch), WLAN (`wlan_wd_wake`), BT (`serial0-0`), acpm-PMIC.
- Nach `rmmod bcm47765` + Suspend gab es einen Oops (PM-Notifier) – in r61 behoben.

## 3. Design

### 3.1 WLAN: bcmdhd schläft sicher
Änderungen im bcmdhd-Arbeitsbaum (`bcmdhd/`, Zweig `oriole`, Export `scripts/export-bcmdhd.sh` → `bcmdhd-oriole.diff` im Kernelpaket):
- **`dhdpcie_pci_resume_early`:** Chip-Register nur lesen, wenn der Bus läuft. Kriterium: `bus->dhd->busstate != DHD_BUS_DOWN` **und** der Link ist laut `pcie-gs101` oben (Abfrage über die vorhandene Kompatibilitätsschicht `exynos_pcie_*`, z. B. Link-Status-Funktion; fehlt sie, kommt eine schmale Funktion `exynos_pcie_rc_chk_link_status`-artig dazu). Sonst sofort `return 0`.
- **`dhdpcie_pci_suspend`/`resume`:** dieselbe Bedingung. Bei WLAN aus (Bus down) nichts tun. Bei WLAN an den vorhandenen Pfad `dhdpcie_set_suspend_resume` nutzen (Firmware in D3, Host-Seite L2) und prüfen, dass `pcie-gs101` dabei Link und Chipstrom passend behandelt; Wiederaufbau beim Resume über denselben Pfad.
- Messpunkt: Zähler/Meldungen im bestehenden debugfs `pcie-gs101/wlan` (Suspends/Resumes).
- **Rückfall (nur falls die Absicherung nicht reicht):** systemd-sleep-Hook im Gerätepaket, der vor dem Suspend `ip link set wlan0 down` + Link aus (`pcie-gs101/wlan aus`) und danach den Weg zurück ausführt. Entscheidung im Plan nach dem ersten Gerätetest, als Ruling festgehalten.

### 3.2 Anzeige: gs101-drm mit System-Sleep
- Im DRM-Gerät (`gs101_drm_drv.c`, Master-Gerät der Komponenten) `dev_pm_ops` mit `SET_SYSTEM_SLEEP_PM_OPS(gs101_drm_sys_suspend, gs101_drm_sys_resume)`, die `drm_mode_config_helper_suspend()` bzw. `…_resume()` aufrufen. Damit schaltet die Atomic-Pipeline (DECON/DPP/DSIM, Panel) in der normalen Suspend-Phase ab – über denselben Weg wie „Display aus“ (5b/5c/5d.2), sodass die Domänen DPU/DISP per Runtime-PM aus sind, bevor genpd in der noirq-Phase arbeitet.
- Reihenfolge: Das DRM-Gerät muss vor DECON/DPP/DSIM suspendieren und nach ihnen resumen. Komponenten-Framework/Gerätehierarchie liefern das nicht automatisch → `device_link_add(drm_dev, komponente, DL_FLAG_STATELESS)` beim Binden (Verbraucher = DRM-Gerät, Lieferant = Komponente) oder Prüfung, dass die Komponenten selbst keine System-Sleep-Ops brauchen (sie haben nur Runtime-PM). Entscheidung im Plan nach Lesen des Bindungscodes.
- fbdev/Konsole: `drm_fb_helper` wird über `drm_mode_config_helper_suspend` mit behandelt.

### 3.3 Freigabe und Weckquellen (Gerätepaket)
- `90-google-oriole-kein-suspend.conf` wird ersetzt durch `90-google-oriole-suspend.conf`: `[Sleep]` `AllowSuspend=yes`, `MemorySleepMode=s2idle`, `AllowHibernation=no`, `AllowHybridSleep=no`, `AllowSuspendThenHibernate=no`.
- Kernel-Parameter `mem_sleep_default=s2idle` in `kernel-cmdline.conf`, damit auch direktes `echo mem > /sys/power/state` nicht `deep` nimmt.
- Weckquellen: Power-Taste, RTC, tcpm/Lader bleiben an. **Touch (fts)** standardmäßig aus (`power/wakeup` = disabled per udev-Regel), sonst weckt jede Berührung in der Tasche. **BT** zunächst an lassen, im Test auf unnötiges Aufwachen beobachten; bei Bedarf per udev-Regel aus.
- **Notschalter:** `/etc/systemd/sleep.conf.d/99-kein-suspend.conf` mit `AllowSuspend=no` (überschreibt das Gerätepaket); dokumentiert in CLAUDE.md.

### 3.4 Test- und Entwicklungsweg
- Neue Kernel zuerst **nur im RAM** (r62-Art mit `PM_DEBUG`, Paket aufs Handy, `fastboot boot`); Rootfs-Module passen dann zum RAM-Kernel – vor einem normalen Neustart Kernel und Flash wieder angleichen (Lehre aus dem Spike).
- Vor jedem `pm_test`/`rtcwake`-Lauf den Zustand protokollieren (geladene Module, WLAN-Zustand, Display) und die Ergebnisse mit `sync` auf die Platte schreiben; Hänger → Nutzer Power+Leiser → RAM-Boot.
- Geflasht wird erst nach bestandener Abnahme 1–3, mit Freigabe des Nutzers.

## 4. Tests (Zuordnung zur Abnahme)
1. WLAN aus: `pm_test` freezer/devices/platform mit `freeze` → ✅ (Abnahme 1).
2. WLAN an und verbunden: dieselben Stufen → ✅, danach WLAN verbunden.
3. Display an während des Tests → kein „kein Bildende“, Phosh lebt.
4. `rtcwake -m freeze -s 30` einmal, dann 20× in Schleife (Skript mit Protokoll je Zyklus), danach Funktionsprüfung (Abnahme 2).
5. Power-Taste und USB-Einstecken als Weckquelle (Abnahme 3).
6. Strom: `scripts/gnss-strom.sh`-Art, Phasen „wach, Display aus“ und „s2idle“ (Abnahme 4).
7. Phosh-Leerlauf-Suspend (Akkubetrieb, Zeit in den Einstellungen kurz stellen) (Abnahme 5).
8. Neustart und Ausschalten nach Suspend (Abnahme 6); `cat /sys/power/mem_sleep` → `[s2idle] deep`.

## 5. Risiken
- **bcmdhd hat weitere Zugriffe** in `suspend`/`resume` oder Watchdog-Timern während des Suspends → Hänger bleibt. Dann Rückfall 3.1 (WLAN vor dem Suspend herunterfahren).
- **Eine weitere Spätphasen-Stelle** zeigt sich erst mit WLAN an (z. B. `pcie-gs101` selbst, `pcieport`, AER/PME-Interrupts) → wie im Spike durch Weglassen eingrenzen.
- **s2idle spart wenig:** Ohne `deep` bleiben DRAM-Refresh und SoC-Grundlast; CPUs in C2. Ergebnis ehrlich messen; der große Gewinn kommt ggf. erst mit `deep` (S.2).
- **Unerwünschtes Aufwachen** (BT, WLAN, Lader-Interrupts) → Weckquellen per udev abschalten, `/sys/power/pm_wakeup_irq` und `wakeup_sources` auswerten.
- **Herunterfahren nach Suspend hängt** (Spike) → eigener Testpunkt; Ursache womöglich nur Folge der `pm_test`-Hänger.
- **Display-Reihenfolge** (DRM vs. Komponenten) falsch → Streifen/Hänger beim Resume; deshalb Device-Links oder Prüfung im Plan.
