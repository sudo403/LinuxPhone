# Pixel 6 (google-oriole) – postmarketOS, Phase 1: Booten + SSH

Datum: 2026-10-12
Status: Entwurf freigegeben, Spec zur Durchsicht

## 1. Ziel und Rahmen

**Ziel Phase 1:** Ein Google Pixel 6 (`google-oriole`) bootet postmarketOS und ist per SSH über USB-Netzwerk erreichbar. Keine grafische Oberfläche.

**Rahmen:**
- Rein privates Projekt. Grundlage ist ein lokaler Klon des bestehenden Ports aus pmaports; daran wird lokal weitergearbeitet.
- **Nichts wird veröffentlicht oder upstream eingereicht.** postmarketOS verbietet seit Februar 2026 Beiträge, die ganz oder teilweise mit generativer KI erstellt wurden (<https://docs.postmarketos.org/policies-and-processes/development/ai-policy.html>). Möchte der Nutzer später selbst beitragen, muss das eigene Arbeit sein.
- Gerät: Pixel 6 mit Stock-Android, Bootloader entsperrbar, darf komplett gelöscht werden.
- Host: CachyOS (Arch-basiert), x86_64.

**Nicht Teil von Phase 1:** Display-/DRM-Treiber, Touch, WLAN, Modem, Akku/Laden, UI (Phosh/Plasma Mobile). Jede spätere Stufe bekommt eine eigene Spec.

## 2. Ausgangslage (Stand 2026-10-12, aus pmaports `main`)

- Gerätepaket: `device/testing/device-google-oriole` (Maintainer: Ingo Reitz, seit 2025-09-27).
  - `deviceinfo`: `flash_method="fastboot"`, `header_version="4"`, `flash_pagesize="4096"`, `generate_bootimg="true"`, `flash_fastboot_partition_vbmeta="vbmeta"`, `drm="false"`, dtb `exynos/google/gs101-oriole`, `rootfs_image_sector_size="4096"`.
  - `kernel-cmdline.conf`: `clk_ignore_unused regulator_ignore_unused`.
  - `modules-initfs`: `ufs-exynos`, `dm-mod`, `simplefb`.
  - Abhängigkeiten: `linux-postmarketos-gs101`, `soc-google-gs101`, `android-tools`.
- Kernel: `device/testing/linux-postmarketos-gs101`, Version 7.0.6, Quelle `github.com/gs101-mainline/linux`, Build mit LLVM.
- Offener MR !9733: „Fix multiple issues and update to 7.3 on new repositorium“ – nicht gemerged.
- Anzeige nur per `simplefb` (vom Bootloader übernommener Framebuffer), kein Touch.

## 3. Vorgehen

**Weg A (Hauptweg):** `pmbootstrap` mit lokalem pmaports-Klon, Kanal `edge`, Gerätepaket unverändert, **vorgebauter Kernel** aus dem edge-Binär-Repo.

**Weg B (Ausweichweg):** Stand aus MR !9733 in lokalem Branch `local/mr9733`, Kernel lokal bauen.

**Umstiegskriterium A → B:** Nur wenn Boot-Stufe 1 oder 2 (siehe Abschnitt 6) mit Weg A nachweislich am Kernel/DTB scheitert – nicht bei Host- oder Setup-Problemen.

Verworfen: Weg C (eigenes Rootfs ohne `pmbootstrap`) – baut nach, was `pmbootstrap` schon liefert.

## 4. Projektstruktur und Host-Setup

```
~/Projekte/Pixel6/            (lokales Git-Repo, kein Remote)
├── CLAUDE.md                 Projektkontext für neue Sessions
├── logbuch.md                Chronik aller Versuche und Ergebnisse
├── .claude/skills/           Projekt-Skills (erst nach verifiziertem Ablauf)
├── docs/superpowers/specs/   Specs
├── docs/superpowers/plans/   Implementierungspläne
├── pmaports/                 Klon von pmaports, Branch local/oriole  (gitignored, eigenes Repo)
└── stock/                    Factory-Image für den Rückweg            (gitignored)
```

**Werkzeuge:**
- `android-tools` (adb, fastboot) aus den Arch-Repos; udev-Regeln/Gruppe für USB-Zugriff.
- `pmbootstrap` aus den Arch-Repos, sofern aktuell genug; sonst per `pipx` aus Git. Wird im Plan geprüft.

**`pmbootstrap init`:**
- Kanal `edge`, pmaports-Pfad `~/Projekte/Pixel6/pmaports`, Gerät `google-oriole`, UI `console`, SSH-Server an, Benutzer/Passwort wählt der Nutzer.
- Arbeitsverzeichnis: Standard (`~/.local/var/pmbootstrap`).

**Wissen für neue Sessions:**
- `CLAUDE.md` enthält: Ziel und aktuelle Phase mit Status (nach jedem Arbeitsschritt aktualisiert), feste Fakten (Gerät, Kernel, Pfade, `pmbootstrap`-Einstellungen, Firmware-Stand), feste Regeln (siehe Abschnitt 7), Wegweiser zu Logbuch, Specs, Plänen und Skills.
- Projekt-Skills `oriole-flash`, `oriole-ssh`, `oriole-recovery` werden **erst geschrieben, wenn der jeweilige Ablauf auf dem Gerät funktioniert hat**, mit den tatsächlich verifizierten Befehlen.

## 5. Gerätevorbereitung

1. Stock-Android auf den neuesten verfügbaren Stand updaten. Build-Nummer ins Logbuch.
2. **Rückweg sichern, bevor irgendetwas geschrieben wird:** passendes Factory-Image für die Build-Nummer nach `stock/` laden. Wiederherstellung per `flash-all.sh` oder Android Flash Tool.
3. Daten sichern (Entsperren löscht alles).
4. Entwickleroptionen → OEM-Entsperrung + USB-Debugging aktivieren.
5. `adb reboot bootloader`, `fastboot getvar version-bootloader` ins Logbuch, `fastboot flashing unlock`, am Gerät bestätigen.
6. Android einmal einrichten, Funktion prüfen, zurück in den Bootloader.

**Schrittweise Eskalation:**
1. `fastboot boot` – Boot-Image nur in den RAM, nichts geflasht. Neustart → wieder Android.
2. Erst nach Erfolg von 1: Rootfs auf `userdata`.
3. Erst danach `boot` + `vbmeta` dauerhaft flashen.

**Im Plan zu klären (nicht annehmen):** benötigte Mindest-Firmware/Bootloader-Version für den Port; Umgang mit `vendor_boot`, `dtbo`, `init_boot` und A/B-Slots; ob `fastboot boot` mit Header v4 auf dem Pixel 6 funktioniert; exakte `pmbootstrap flasher`-Aufrufe.

## 6. Boot, SSH und Fehlersuche

- `pmbootstrap install` → Rootfs. `pmbootstrap flasher boot` → `fastboot boot`. `pmbootstrap flasher flash_rootfs` → dauerhaftes Rootfs.
- USB-Netzwerk: Gerät `172.16.42.1`, Host erhält `172.16.42.2` per DHCP; `ssh <user>@172.16.42.1`.

**Boot-Stufen zur Diagnose:**

| Stufe | Erkennungsmerkmal | Bei Hänger hier |
|---|---|---|
| 1. Kernel startet | Bildänderung (simplefb) bzw. kein sofortiger Rückfall in den Bootloader | Kernel/DTB → Kandidat für Weg B |
| 2. Initramfs läuft | Host sieht neues USB-Gerät (`dmesg -w`, `lsusb`) | USB-/Gadget-Modul fehlt in `modules-initfs` |
| 3. Netzwerk | neue Schnittstelle in `ip link`, `ping 172.16.42.1` | DHCP/NetworkManager am Host |
| 4. Rootfs bootet | SSH-Login | Rootfs nicht gefunden: Partition oder UFS-Treiber |

- Zentrales Diagnosewerkzeug: Kernel-Parameter `pmos.debug-shell` → Initramfs-Shell per `telnet 172.16.42.1`.
- Optional, im Plan zu prüfen: pstore/ramoops für Kernel-Logs nach Absturz; serielle Konsole über USB-C.

## 7. Feste Regeln

- Nichts upstream (Abschnitt 1).
- Schreibende Gerätebefehle (`fastboot flash`, `fastboot erase`, `fastboot flashing unlock/lock`, `flash_rootfs`) nur nach ausdrücklicher Bestätigung des Nutzers.
- **Bootloader nie wieder sperren, solange nicht Stock-Android installiert ist.**
- Jeder Versuch (Befehl, Ergebnis, Boot-Stufe) kommt ins Logbuch.

## 8. Erfolgskriterien Phase 1

- SSH-Login funktioniert; `uname -a` zeigt den gs101-Kernel.
- postmarketOS übersteht nach dauerhaftem Flashen einen Neustart.
- Factory-Image liegt in `stock/`, Rückweg ist dokumentiert.
- `logbuch.md` und `CLAUDE.md` sind aktuell; Skills `oriole-flash`, `oriole-ssh`, `oriole-recovery` sind aus verifizierten Befehlen geschrieben.
