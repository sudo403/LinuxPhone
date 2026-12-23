# Spike: Suspend auf gs101 (2026-10-16)

**Frage:** Kommt das Pixel 6 mit Kernel r58 aus `s2idle`/`deep` zurück, und wo hängt es?
**Antwort: Nein – beide hängen.** Zweiter Anlauf (14:20–15:20, r62 nur im RAM) hat die Ursachen eingegrenzt: **(1) `bcmdhd` blockiert die Spätphase, (2) danach hängt die Stufe `processors` (CPU-Hotplug im Suspend).** Suspend bleibt im Gerätepaket gesperrt.

## Befunde

| Versuch | Ergebnis |
|---|---|
| `rtcwake -m freeze -s 30` (r58) | hängt, kein Aufwachen, harter Neustart |
| `pm_test=freezer`, `devices` mit `freeze` und `mem` (r59, RAM-Boot) | **alle durch** (je ~6 s) – alle Treiber überstehen ihren normalen Suspend/Resume |
| `pm_test=platform` mit `mem` (r59) | hängt |
| `pm_test=platform` (r60, Lockup-Erkennung, `panic=5`) | Selbstneustart nach ~35 s |
| `pm_test=platform` mit allen CPU-C2-Zuständen aus (r60) | hängt **ohne** Selbstneustart (vermutlich alle Kerne fest, z. B. Bus-Hänger) |
| ramoops/pstore (`0xfd3ff000`, 4 MB wie Android) | eingerichtet, aber **nach jedem Neustart leer**, auch nach absichtlicher Panik (`sysrq c`) → Bootloader löscht den Bereich oder Neustart ist kalt |

`pm_test=platform` führt nur die späten und noirq-Rückrufe aus (Suspend und Resume) – PSCI hat keine eigenen Plattform-Rückrufe. Daher steckt der Hänger in einem `suspend_late`/`suspend_noirq`/`resume_noirq`/`resume_early` eines gebundenen Treibers. Kandidaten (gebundene Treiber mit solchen Rückrufen): `exynos-pmu` (setzt nur `sys_insuspend`, CPU-C2-Test spricht dagegen), `exynos-usi`, `samsung-pinctrl`, `exynos5-hsi2c`, genpd (`pmdomain`, eigene DPU/DISP-Domänen), `pcieport`/`pcie-gs101` (WLAN), `samsung-uart` (BT), `simple-pm-bus`.

## Nebenbefund: GPS-Treiber

`drivers/misc/bcm47765/bbd.c:807` meldet einen PM-Notifier an (`register_pm_notifier`), aber nie wieder ab. Nach `rmmod bcm47765` springt jeder Suspend in entladenen Code (Oops in `notifier_call_chain`, beobachtet 13:53). Muss in Patch 0013 behoben werden (`unregister_pm_notifier` in `bbd_exit`).

## Lehren für den nächsten Anlauf

- Diagnose-Kernel **nur im RAM** booten (r59-Art, ohne `panic`-Automatik): Ein geflashter Kernel mit Lockup-Panik führte nach dem Oops in eine Bootschleife.
- Eingrenzen durch **Weglassen**: vor `pm_test=platform` Treibergruppen entladen/abbinden (zuerst WLAN/PCIe, BT/USI16, GPS/USI5 – erst nach dem bbd-Fix; dann I²C, Anzeige). Jeder Hänger braucht Power+Leiser → Fastboot → RAM-Boot.
- `pm_print_times`/`pm_async=0` helfen nur, wenn das Log ankommt; ohne pstore bräuchte es eine andere Ausgabe (z. B. Ergebnis per Weglassen, oder Debug-Ausgabe auf ein Gerät, das bis noirq aktiv bleibt).
- Ein abgebrochener Tool-Aufruf kann trotzdem schon gelaufen sein (hier: Sperrdatei + Neustart) – Zustand danach immer prüfen.

## Stand nach dem Spike

r58 wieder geflasht (Abbilder bitgleich mit 2026-10-14: `36012748…`, `01bf67e4…`), Paket r58 installiert, Sperrdatei entfernt. Wegwerf-Stände: pmaports-Zweig `spike/suspend` (r59/r60-Konfiguration, Patch `0014-spike-ramoops.patch`), Kernel-Zweig `suspend-spike` (ramoops-Knoten). Nicht in `local/x1-akku` übernommen.

## Zweiter Anlauf (2026-10-16 14:20–15:20, r62 = r61 + `PM_DEBUG`, nur RAM-Boot)

| Test | Ergebnis |
|---|---|
| GPS-Fix: `rmmod bcm47765`, dann `pm_test=freezer` | ✅ kein Oops mehr (r61 behebt ihn) |
| A: ohne WLAN/PCIe, BT/USI16, GPS/USI5 → `platform` | ✅ |
| B: nur ohne WLAN/PCIe (BT, GPS geladen) → `platform` | ✅ → BT und GPS unschuldig |
| C: PCIe neu geladen, `bcmdhd` sollte per `/run/modprobe.d` gesperrt sein – udev lud ihn trotzdem; WLAN aus, Chip stromlos → `platform` | ❌ hängt (nicht aussagekräftig für PCIe allein, aber: bcmdhd hängt auch bei stromlosem Chip) |
| C2: nur `rmmod bcmdhd4389`, `pcie-gs101` + Link bleiben → `platform` | ✅ → **Schuldiger: `bcmdhd`** (später/noirq-Rückruf, vermutlich Zugriff auf den Chip über PCIe) |
| D: ohne bcmdhd → `processors` | ❌ hängt |
| CPU-Hotplug im Betrieb: CPU7/CPU1 einzeln, alle CPUs 1–7 aus/an | ✅ |
| E: ohne bcmdhd, CPUs 1–7 vorher aus → `processors` | ❌ System halb hängend (Ping ja, SSH/PIN nein) |

Weitere Befunde:
- Nach einem durchgelaufenen `pm_test=platform` mit eingeschaltetem Display: 27× „kein Bildende“, DSI antwortet nicht, Treiber baut sich selbst neu auf, **Phosh stürzt ab** (schwarzer Bildschirm). `gs101-drm` hat keine System-Suspend-Behandlung (Anzeige wird nicht vorher abgeschaltet).
- Nach einem `pm_test`-Durchlauf **hängt das spätere Herunterfahren** (Neustart in den Bootloader kam nicht an).
- `/run/modprobe.d` mit `install … /bin/false` verhindert das Laden durch udev nicht (der dokumentierte Notschalter liegt in `/etc/modprobe.d`).

## Empfehlung für die Suspend-Phase

Spec mit drei Teilen:
1. **bcmdhd:** späte/noirq-PM-Rückrufe (`dhdpcie_pm_*`) gegen stromlosen Chip/Link-Aus absichern bzw. WLAN vor dem Suspend sauber herunterfahren (Link aus, Chip aus) und danach wieder hoch.
2. **Anzeige:** `gs101-drm` bekommt System-Sleep-Ops (`drm_mode_config_helper_suspend/resume`), damit die Pipeline vor genpd-noirq aus ist.
3. **CPU-Hotplug im Suspend:** warum `processors` hängt, obwohl Hotplug im Betrieb geht – Kandidaten: `exynos-pmu` (`sys_insuspend` + cpuhp-Pfad), cpufreq-dt/ACPM-Mailbox mit abgeschaltetem IRQ, ACPM-Firmware. Danach `core` und echtes `deep`.
Danach Herunterfahren-nach-Suspend prüfen.

## Stand nach dem zweiten Anlauf

**r61 geflasht** (r58 + GPS-PM-Notifier-Fix, Abbilder `dc8475aa…`/`dad9e3ae…`), Paket r61 installiert. Wegwerf-Stände: pmaports `spike/suspend2` (r62).
