# Plan Phase 3 – Akku und Laden

Spec: `docs/superpowers/specs/2026-10-12-pixel6-phase3-akku-laden-design.md`
Rechner: Laptop `x1` (kein Virenscanner → `virenscanner-workaround.sh` entfällt; auf dem Baurechner wie gewohnt davor ausführen)

## Task 1 – Kernel 7.3 + Akku-Config (✅ 2026-10-12)
- MR-!9733-Commits (6) per cherry-pick auf `local/oriole` (konfliktfrei).
- `local:`-Commit: `CONFIG_BATTERY_MAX17042=y`, `CONFIG_CHARGER_MAX77759=y`, `CONFIG_TYPEC_TCPCI_MAXIM=y`, pkgrel 1. Nur diese Zeilen geändert; restliche Config gleicht der Build (syncconfig) mit der Alpine-Toolchain ab.
- Patches exportiert (`patches/pmaports/0001–0012`).

## Task 2 – Bauen (✅ 2026-10-12, 53 min auf x1)
- `cd pmaports && pmbootstrap build --lax linux-postmarketos-gs101`
- Prüfen im gebauten Paket: `.config` enthält die drei Optionen `=y`; `max17042_battery`, `max77759_charger`, `tcpci_maxim` eingebaut (keine `.ko`).

## Task 3 – Ausgangsmessung auf 7.0.6 (übersprungen: Laptop-Schlüssel fehlte, Ist-Zustand aus Phase 2 bekannt)
- `ls /sys/class/power_supply/`, je `uevent`; `uname -r`; `upower -d`; `cat /etc/UPower/UPower.conf | grep -E 'Percentage|Critical|UsePercentage'`.
- Ins Logbuch.

## Task 4 – Installieren (✅ 2026-10-12, Hürden siehe Logbuch)
1. Nutzer: `cd ~/Projekte/pixel6/pmaports && pmbootstrap install` (Ziffern-PIN).
2. Prüfen: `pmbootstrap export`; Kernelversion im Rootfs-Chroot 7.3.
3. Fastboot: Nutzer `ssh -t user@172.16.42.1 sudo systemctl reboot --reboot-argument=bootloader` (Lautstärke-runter halten).
4. `fastboot getvar current-slot` = `a`; **mit Freigabe** `pmbootstrap flasher flash_rootfs` + `pmbootstrap flasher flash_kernel`; `fastboot reboot`.
5. SSH herstellen (Skill `oriole-ssh`, vorher `ssh-keygen -R 172.16.42.1`); nach dem Entsperren USB-Modus „Developer“.

## Task 5 – Abnahme (✅ 2026-10-12; zusätzlich `syscon-poweroff` nötig, siehe Logbuch)
1. Basis: `uname -r` = 7.3…, Phosh/Touch/Tastatur am Gerät.
2. Fuel Gauge: Akku in `/sys/class/power_supply/`, Werte plausibel.
3. Laden: `status`, `current_now`, `tcpm-source*/online`, `dmesg | grep -i -E 'max77759|max17042|tcpci|charger'`; Ladestand nach ~30 min.
4. Entladen: Kabel ~15 min ab, wieder an, Journal/sysfs.
5. Phosh-Anzeige + `upower -d`.
6. UPower: `CriticalPowerAction=PowerOff`.
- Nach Abnahme: `localectl set-locale LANG=de_DE.UTF-8` (Nutzer, sudo).

## Task 6 – Dokumentation
Logbuch, `CLAUDE.md` (Kernel 7.3, Akku), Skill `oriole-flash` (Kernelquelle tensor-exynos), Abschnitt „Akku prüfen“ in `oriole-ui`, Roadmap B ✅, `docs/laptop-setup.md` (neue Patch-Anzahl).
