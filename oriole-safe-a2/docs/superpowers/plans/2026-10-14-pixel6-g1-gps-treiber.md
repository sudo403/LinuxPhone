# G.1 GPS-Kerneltreiber – Plan

**Spec:** `docs/superpowers/specs/2026-10-14-pixel6-g1-gps-treiber-design.md` · **Ledger:** `docs/gps/2026-10-14-g1-ledger.md`

Global: Bauen auf dem Baurechner (tmux `pixel6-build`), Kernel-Zweig `g1-gps` ab `c3-bt`, pmaports `local/x1-akku`, Kernel-pkgrel ab 56; Flashen nur mit Freigabe; jeder Geräteversuch ins Logbuch; Commits mit `user@example.org`.

- [ ] **Task 1 – Treiber in-tree:** `quellen/gps-bcm47765` → `drivers/misc/bcm47765/` (Kconfig/Makefile, Einbindung in `drivers/misc/Kconfig`/`Makefile`), 7.3-Anpassungen bis `make W=1 M=drivers/misc/bcm47765` ohne Fehler; Kernel-Commit „Original“ + Commit „7.3-Anpassungen“ getrennt.
- [ ] **Task 2 – DT:** Regler always-on, `usi5` SPI, `spi_5` + `gps@0`, Pinctrl, `bbd_pps`; dtb W=1; Commit.
- [ ] **Task 3 – Paket r56:** Config-Differenz (olddefconfig A/B) für `BCM_GPS_SPI_DRIVER=m`, `BCM_GPS_PPS_DRIVER=m`; Export-Skript Zeile 0013, APKBUILD-Quelle + pkgrel 56; bauen; pmaports-Commit; Patches exportieren.
- [ ] **Task 4 – Gerät (RAM):** Treiber/Geräte/sysfs/Regler prüfen (Spec 4.1/4.2), Rückschritte (4.4).
- [ ] **Task 5 – lhd-Patch-Download:** Dummy-Richtlinie laden, Chroot mit `vndservicemanager`, `lhd` unter strace; Ergebnis + Treiberlog; ggf. Rulings (CS, Frequenz, Feedback-Delay).
- [ ] **Task 6 – Abschluss:** Logbuch/Ledger/Spec-Status/CLAUDE.md, Flashen nach Freigabe.
