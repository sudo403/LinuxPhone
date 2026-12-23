# Pixel 6 postmarketOS Phase 1 (Booten + SSH) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ein Google Pixel 6 (`google-oriole`) bootet postmarketOS aus einem lokalen pmaports-Klon und ist per SSH über USB-Netzwerk erreichbar – auch nach einem Neustart.

**Architecture:** `pmbootstrap` 3.12.0 auf CachyOS, lokaler pmaports-Klon mit Branch `local/oriole`, Kanal edge, vorgebauter Kernel `linux-postmarketos-gs101` 7.0.6 aus dem edge-Binär-Repo (Weg A). Eskalation am Gerät: erst `fastboot boot` (RAM), dann Rootfs auf `userdata`, dann `boot`/`vendor_boot`/`vbmeta` dauerhaft. Weg B (MR !9733, Kernel 7.3, lokal gebaut) nur bei nachgewiesenem Kernel-Problem.

**Tech Stack:** pmbootstrap 3.12.0, android-tools 37.0.0 (adb/fastboot), android-udev, git, NetworkManager (Host), postmarketOS edge (Alpine-basiert), Boot-Image-Header v4 (GKI: `boot.img` + `vendor_boot.img`).

**Spec:** `docs/superpowers/specs/2026-10-12-pixel6-pmos-phase1-design.md`

## Global Constraints

- **Nichts upstream.** Keine MRs, Patches, Issues oder Texte an pmaports, tensor-exynos/linux oder postmarketOS (pmOS-KI-Richtlinie, seit Feb. 2026).
- **Schreibende Gerätebefehle nur nach ausdrücklicher Bestätigung des Nutzers:** `fastboot flashing unlock|lock`, `fastboot flash …`, `fastboot erase …`, `pmbootstrap flasher flash_rootfs|flash_kernel|flash_vbmeta|flash_dtbo`, `flash-all.sh`. Vor dem Ausführen den exakten Befehl zeigen und auf „ja“ warten.
- **Bootloader nie wieder sperren, solange nicht Stock-Android installiert ist.**
- **Jeder Geräteversuch kommt in `logbuch.md`:** Datum/Uhrzeit, exakter Befehl, beobachtetes Ergebnis, erreichte Boot-Stufe (1–4).
- Interaktive Befehle (Passwortabfragen, `sudo`, `pmbootstrap init`, `pmbootstrap install`) führt der Nutzer selbst mit `! <befehl>` im Prompt aus; der Agent nennt den exakten Befehl und die erwarteten Antworten.
- pmbootstrap-Einstellungen: Kanal `edge`, pmaports `~/Projekte/Pixel6/pmaports`, Gerät `google-oriole`, UI `console`, SSH-Server an, Arbeitsverzeichnis Standard (`~/.local/var/pmbootstrap`).
- USB-Netz: Gerät `172.16.42.1`, Host `172.16.42.2` (DHCP vom Gerät).
- Skills `oriole-flash`, `oriole-ssh`, `oriole-recovery` erst schreiben, wenn der Ablauf am Gerät verifiziert ist; nur verifizierte Befehle übernehmen.
- Projekt-Repo: `~/Projekte/Pixel6` (lokal, kein Remote). `pmaports/` und `stock/` sind gitignored.
- Jede Commit-Nachricht (Projekt-Repo und lokaler pmaports-Branch) endet mit den Attributionszeilen `Co-Authored-By: Claude Opus 5.5 (1M context) <noreply@anthropic.com>` und `Claude-Session: (entfernt) – das markiert die Arbeit zusätzlich als KI-unterstützt und nicht upstream-fähig.

## Review Focus

1. **Host-NetworkManager vergibt keine IP an die USB-Schnittstelle** (Profil „verbindet…“ oder ignoriert) – erwartet: Diagnoseweg in Task 6 / `oriole-ssh` führt zu einer funktionierenden 172.16.42.2-Adresse.
2. **`fastboot stage` + `fastboot boot` wird vom Pixel-Bootloader abgelehnt oder bootet stumm nicht** – erwartet: klarer Fehlertext im Logbuch und definierter Ausweg (Task 5, Schritt „Wenn `fastboot boot` scheitert“), kein Raten.
3. **Gerät hängt nach Flash im Bootloop** – erwartet: Rückweg per Factory-Image funktioniert offline; Image und Prüfsumme liegen vor dem ersten Schreibbefehl in `stock/` (Task 4 Gate).
4. **`pmos.debug-shell` blockiert den normalen Boot** – erwartet: Task 6 entfernt den Parameter vor dem Rootfs-Boot und verifiziert per `grep -a` im Boot-Image.
5. **Neue Session ohne Kontext** – erwartet: `CLAUDE.md` nennt nach jedem Task die aktuelle Phase/den nächsten Task; geprüft in jedem Commit-Schritt.

---

## Dateistruktur

| Pfad | Zweck |
|---|---|
| `CLAUDE.md` | Projektkontext für neue Sessions: Ziel, Status, Fakten, Regeln, Wegweiser |
| `logbuch.md` | Chronologisches Protokoll aller Versuche |
| `.gitignore` | schließt `pmaports/`, `stock/` aus (existiert) |
| `pmaports/` | eigenes Git-Repo, Branch `local/oriole`; lokale Änderungen nur hier |
| `stock/` | Factory-Image + `SHA256SUMS` |
| `.claude/skills/oriole-flash/SKILL.md` | Bauen/Booten/Flashen (Task 8) |
| `.claude/skills/oriole-ssh/SKILL.md` | USB-Netz + SSH + Diagnose (Task 8) |
| `.claude/skills/oriole-recovery/SKILL.md` | Rückweg zu Stock-Android (Task 8) |

---

### Task 1: Host-Werkzeuge, CLAUDE.md und Logbuch

**Files:**
- Create: `CLAUDE.md`, `logbuch.md`

**Interfaces:**
- Produces: Befehle `pmbootstrap`, `adb`, `fastboot` im PATH; `CLAUDE.md` mit Abschnitten `## Status`, `## Fakten`, `## Regeln`, `## Wegweiser`; `logbuch.md` mit Eintragsformat (siehe Schritt 4).

- [ ] **Step 1: Prüfen, dass die Werkzeuge fehlen (Ausgangszustand)**

Run: `which pmbootstrap adb fastboot`
Expected: drei Mal „not found“.

- [ ] **Step 2: Nutzer installiert Pakete**

Nutzer führt aus: `! sudo pacman -S --needed pmbootstrap android-tools android-udev`
Danach: `! sudo usermod -aG adbusers $USER` – nur falls `getent group adbusers` die Gruppe zeigt. Danach neu anmelden (oder `newgrp adbusers` in der Shell, in der fastboot läuft).

- [ ] **Step 3: Installation verifizieren**

Run: `pmbootstrap --version; adb --version | head -1; fastboot --version | head -1; ls /usr/lib/udev/rules.d/ | grep -i android`
Expected: `3.12.0` (oder neuer), adb/fastboot `37.0.0`, eine Regeldatei mit „android“ im Namen.

- [ ] **Step 4: `logbuch.md` anlegen**

```markdown
# Logbuch – Pixel 6 postmarketOS

Format je Eintrag:

## JJJJ-MM-TT HH:MM – <Kurztitel>
- **Befehl:** `<exakter Befehl>`
- **Ergebnis:** <was passiert ist, Fehlermeldungen wörtlich>
- **Boot-Stufe:** <– | 1 Kernel | 2 Initramfs | 3 Netzwerk | 4 Rootfs/SSH>
- **Nächster Schritt:** <…>

---

## 2026-10-12 – Projektstart
- **Befehl:** `pacman -S pmbootstrap android-tools android-udev`
- **Ergebnis:** <Versionen aus Task 1 Step 3 eintragen>
- **Boot-Stufe:** –
- **Nächster Schritt:** Task 2 (pmaports klonen, pmbootstrap init)
```

- [ ] **Step 5: `CLAUDE.md` anlegen**

```markdown
# Pixel 6 (google-oriole) – postmarketOS, privates Projekt

## Status
- Phase: 1 – Booten + SSH über USB
- Erledigt: Task 1 (Host-Werkzeuge)
- Nächster Schritt: Task 2 im Plan `docs/superpowers/plans/2026-10-12-pixel6-pmos-phase1.md`

## Fakten
- Gerät: Google Pixel 6, Codename `google-oriole`, SoC Google Tensor gs101
- Gerätepaket: `pmaports/device/testing/device-google-oriole` (deviceinfo: fastboot, header_version 4 → boot.img + vendor_boot.img, vbmeta wird mit disable-verification geflasht)
- Kernel: `linux-postmarketos-gs101` (7.0.6 aus edge; Quelle inzwischen https://gitlab.postmarketos.org/soc/tensor-exynos/linux)
- Ausweichweg B: pmaports MR !9733 (Kernel 7.3) → lokaler Branch `local/mr9733`
- Anzeige nur simplefb, kein DRM, kein Touch
- pmbootstrap 3.12.0, Kanal edge, UI console, Arbeitsverzeichnis `~/.local/var/pmbootstrap`
- USB-Netz: Gerät 172.16.42.1, Host 172.16.42.2
- Firmware/Build-Nummer des Handys: (wird in Task 4 eingetragen)

## Regeln
- NICHTS upstream einreichen (postmarketOS verbietet KI-generierte Beiträge). Will der Nutzer beitragen, muss es seine eigene Arbeit sein.
- Schreibende Gerätebefehle (`fastboot flash/erase/flashing`, `pmbootstrap flasher flash_*`, `flash-all.sh`) nur nach ausdrücklicher Bestätigung.
- Bootloader NIE sperren, solange nicht Stock-Android installiert ist.
- Jeden Geräteversuch in `logbuch.md` eintragen.
- Interaktive Befehle führt der Nutzer mit `! <befehl>` selbst aus.
- Nach jedem Arbeitsschritt den Abschnitt „Status“ aktualisieren.

## Wegweiser
- Spec: `docs/superpowers/specs/2026-10-12-pixel6-pmos-phase1-design.md`
- Plan: `docs/superpowers/plans/2026-10-12-pixel6-pmos-phase1.md`
- Logbuch: `logbuch.md`
- Skills (sobald verifiziert): `.claude/skills/oriole-flash`, `oriole-ssh`, `oriole-recovery`
```

- [ ] **Step 6: Commit**

```bash
git add CLAUDE.md logbuch.md
git commit -m "chore: CLAUDE.md und Logbuch anlegen, Host-Werkzeuge installiert"
```

---

### Task 2: pmaports klonen und pmbootstrap initialisieren

**Files:**
- Create: `pmaports/` (Git-Klon, gitignored)
- Modify: `CLAUDE.md` (Status), `logbuch.md`

**Interfaces:**
- Consumes: `pmbootstrap`, `git` aus Task 1
- Produces: pmaports-Branch `local/oriole`; pmbootstrap-Konfiguration mit `device = google-oriole`, `aports = ~/Projekte/Pixel6/pmaports`

- [ ] **Step 1: pmaports klonen und Branch anlegen**

```bash
git clone https://gitlab.postmarketos.org/postmarketOS/pmaports.git ~/Projekte/Pixel6/pmaports
git -C ~/Projekte/Pixel6/pmaports switch -c local/oriole origin/main
```

- [ ] **Step 2: Gerätepaket im Klon verifizieren**

Run: `ls ~/Projekte/Pixel6/pmaports/device/testing/device-google-oriole && grep -E 'header_version|flash_method' ~/Projekte/Pixel6/pmaports/device/testing/device-google-oriole/deviceinfo`
Expected: `APKBUILD deviceinfo kernel-cmdline.conf modules-initfs` und `header_version="4"`, `flash_method="fastboot"`.

- [ ] **Step 3: Nutzer führt `pmbootstrap init` aus**

Nutzer: `! pmbootstrap --aports ~/Projekte/Pixel6/pmaports init`
Antworten: Work path → Standard (Enter); Channel → `edge`; Vendor → `google`; Device → `oriole`; „Enable testing“/Testing-Gerät bestätigen → ja; Username → frei wählbar (merken); User interface → `console`; Additional packages → leer; Hostname → Standard; SSH-Keys einbinden → ja, falls `~/.ssh/id_*.pub` existiert; Locale/Timezone → `de_DE.UTF-8` / `Europe/Berlin`; Build-Optionen → Standard.

- [ ] **Step 4: Konfiguration verifizieren**

Run: `pmbootstrap config device; pmbootstrap config aports; pmbootstrap config ui; pmbootstrap config user`
Expected: `google-oriole`, `/home/user/Projekte/Pixel6/pmaports`, `console`, gewählter Benutzername.

Falls `aports` nicht stimmt: `pmbootstrap config aports /home/user/Projekte/Pixel6/pmaports`.

- [ ] **Step 5: Logbuch + CLAUDE.md-Status aktualisieren, Commit**

Logbuch-Eintrag „pmbootstrap init“ mit gewählten Werten (ohne Passwort). Status: „Erledigt: Task 1–2; Nächster Schritt: Task 3“. Benutzername unter „Fakten“ ergänzen.

```bash
git add CLAUDE.md logbuch.md
git commit -m "chore: pmaports geklont, pmbootstrap für google-oriole initialisiert"
```

---

### Task 3: Debug-Shell-Variante bauen und Images prüfen

Für den ersten Boot gibt es noch kein Rootfs auf dem Gerät. Die Initramfs-Debug-Shell (`pmos.debug-shell`, per `telnet 172.16.42.1`) beweist dann Stufe 2+3. Da `pmbootstrap flasher boot` bei header_version ≥ 3 `boot_gki` nutzt (`fastboot stage vendor_boot.img` + `fastboot boot boot.img`) und dabei **kein** `--cmdline` übergibt, wird der Parameter lokal in `kernel-cmdline.conf` eingetragen.

**Files:**
- Modify: `pmaports/device/testing/device-google-oriole/kernel-cmdline.conf`
- Modify: `pmaports/device/testing/device-google-oriole/APKBUILD` (sha512sums, pkgrel)
- Modify: `CLAUDE.md`, `logbuch.md`

**Interfaces:**
- Consumes: Branch `local/oriole`, pmbootstrap-Konfiguration aus Task 2
- Produces: pmaports-Commit „debug-shell“ (Task 6 macht ihn per `git revert` rückgängig); exportierte Images unter `/tmp/postmarketOS-export/` (`boot.img`, `vendor_boot.img`, `google-oriole.img`)

- [ ] **Step 1: Prüfen, dass der Parameter fehlt**

Run: `grep -c debug-shell ~/Projekte/Pixel6/pmaports/device/testing/device-google-oriole/kernel-cmdline.conf`
Expected: `0`

- [ ] **Step 2: Parameter eintragen, pkgrel erhöhen, Prüfsummen neu**

```bash
cd ~/Projekte/Pixel6/pmaports/device/testing/device-google-oriole
echo "pmos.debug-shell" >> kernel-cmdline.conf
sed -i 's/^pkgrel=0$/pkgrel=1/' APKBUILD
pmbootstrap checksum device-google-oriole
```

- [ ] **Step 3: Lokal committen (nur pmaports-Branch)**

```bash
git -C ~/Projekte/Pixel6/pmaports add device/testing/device-google-oriole
git -C ~/Projekte/Pixel6/pmaports commit -m "local: device-google-oriole: pmos.debug-shell für ersten Boot"
```

- [ ] **Step 4: Gerätepaket bauen**

Run: `pmbootstrap build device-google-oriole`
Expected: endet ohne Fehler; Kernel wird NICHT gebaut (kommt als Binärpaket).

- [ ] **Step 5: Nutzer führt Installation aus**

Nutzer: `! pmbootstrap install`
Fragt das Benutzerpasswort ab. Dauert mehrere Minuten (lädt edge-Pakete).
Expected: Abschluss mit Hinweis auf `pmbootstrap flasher`.

- [ ] **Step 6: Images exportieren und prüfen**

```bash
pmbootstrap export
ls -la /tmp/postmarketOS-export/
grep -a -c "pmos.debug-shell" /tmp/postmarketOS-export/boot.img /tmp/postmarketOS-export/vendor_boot.img
pmbootstrap chroot -r -- apk info -v linux-postmarketos-gs101 device-google-oriole
```

Expected: `boot.img`, `vendor_boot.img`, `google-oriole.img` vorhanden; mindestens eine der beiden Bilddateien hat Trefferzahl ≥ 1; Paketliste zeigt `linux-postmarketos-gs101-7.0.6-r0` und `device-google-oriole-6-r1`.

Wenn `vendor_boot.img` fehlt oder `grep` überall `0` liefert: STOP, Befund ins Logbuch, mit dem Nutzer klären (nicht weiter zu Task 5).

- [ ] **Step 7: Logbuch + CLAUDE.md, Commit**

Logbuch: Paketversionen, Image-Größen, grep-Ergebnis. CLAUDE.md-Status: „Erledigt: Task 1–3; Images mit debug-shell gebaut; Nächster Schritt: Task 4“.

```bash
git add CLAUDE.md logbuch.md
git commit -m "chore: Images mit pmos.debug-shell gebaut und geprüft"
```

---

### Task 4: Gerät vorbereiten – Rückweg sichern, Bootloader entsperren

**Files:**
- Create: `stock/<factory-image>.zip`, `stock/SHA256SUMS`
- Modify: `CLAUDE.md` (Fakten: Build-Nummer, Bootloader-Version, Slot), `logbuch.md`

**Interfaces:**
- Produces: entsperrtes Gerät im fastboot-Modus; verifiziertes Factory-Image in `stock/`; Werte `version-bootloader`, `current-slot` in CLAUDE.md

- [ ] **Step 1: Nutzer aktualisiert Android**

Am Handy: Einstellungen → System → Softwareupdates, bis „Ihr System ist auf dem neuesten Stand“. Dann Einstellungen → Über das Telefon → Build-Nummer notieren (z. B. `BP1A.xxxxxx.xxx`).

- [ ] **Step 2: Factory-Image herunterladen und prüfen**

Nutzer öffnet https://developers.google.com/android/images#oriole, akzeptiert die Bedingungen und lädt das Image zur notierten Build-Nummer nach `~/Projekte/Pixel6/stock/`. Die SHA-256 von der Seite in `stock/SHA256SUMS` eintragen (Format: `<hash>  <dateiname>`).

Run: `cd ~/Projekte/Pixel6/stock && sha256sum -c SHA256SUMS && unzip -l *.zip | grep -E 'flash-all.sh|image-oriole'`
Expected: `OK`; `flash-all.sh` und `image-oriole-*.zip` sind enthalten.

**Gate:** Ohne `OK` hier kein `flashing unlock`.

- [ ] **Step 3: Nutzer sichert Daten, aktiviert OEM-Entsperrung + USB-Debugging**

Einstellungen → Über das Telefon → 7× auf Build-Nummer tippen → System → Entwickleroptionen → „OEM-Entsperrung“ an (Handy muss online sein), „USB-Debugging“ an. USB-Kabel anschließen, Debugging-Dialog am Handy erlauben.

Run: `adb devices`
Expected: eine Seriennummer mit Status `device`.

- [ ] **Step 4: In den Bootloader, Werte festhalten**

```bash
adb reboot bootloader
fastboot devices
fastboot getvar version-bootloader 2>&1 | head -1
fastboot getvar current-slot 2>&1 | head -1
fastboot getvar unlocked 2>&1 | head -1
```

Expected: Gerät gelistet; Bootloader-Version (z. B. `slider-…`), Slot `a` oder `b`, `unlocked: no`.

- [ ] **Step 5: Entsperren (BESTÄTIGUNG ERFORDERLICH)**

Dem Nutzer den Befehl zeigen, Datenlöschung nennen, auf „ja“ warten. Dann:
`fastboot flashing unlock` → Nutzer bestätigt am Handy mit Lautstärketasten + Power.

- [ ] **Step 6: Entsperrung verifizieren**

Gerät startet Android neu (Werkszustand). Nutzer richtet kurz ein (ohne Konto), aktiviert erneut USB-Debugging, dann:

```bash
adb reboot bootloader
fastboot getvar unlocked 2>&1 | head -1
```

Expected: `unlocked: yes`.

- [ ] **Step 7: CLAUDE.md-Fakten + Logbuch, Commit**

Build-Nummer, Bootloader-Version, aktueller Slot in CLAUDE.md „Fakten“. Status: „Erledigt: Task 1–4; Gerät entsperrt; Nächster Schritt: Task 5“.

```bash
git add CLAUDE.md logbuch.md
git commit -m "chore: Gerät entsperrt, Factory-Image gesichert"
```

---

### Task 5: Erster Boot nur im RAM (Stufe 1–3)

**Files:**
- Modify: `logbuch.md`, `CLAUDE.md`

**Interfaces:**
- Consumes: Images aus Task 3, entsperrtes Gerät im fastboot-Modus aus Task 4
- Produces: Nachweis Stufe 1–3 (Telnet in Initramfs-Debug-Shell) oder dokumentierter Abbruchpunkt

- [ ] **Step 1: Host-Beobachtung starten (zweites Terminal des Nutzers)**

Nutzer: `! sudo dmesg -w` in einem separaten Terminal laufen lassen (oder nach dem Boot `sudo dmesg | tail -50`).
Vorher Baseline: `ip -br link` → Liste notieren.

- [ ] **Step 2: Booten ohne Flashen**

Gerät im fastboot-Modus. Run: `pmbootstrap flasher boot`
Expected: pmbootstrap führt `fastboot stage …/vendor_boot.img` und `fastboot boot …/boot.img` aus, beide mit `OKAY`. Kein Schreiben auf Partitionen.

- [ ] **Step 3: Stufe 1 beobachten (Kernel)**

Nutzer beobachtet das Display 60 s: Bildwechsel/Logo/Text = Stufe 1 erreicht. Sofortiger Rückfall in den Bootloader oder „no valid slot“ = Stufe 1 gescheitert.

- [ ] **Step 4: Stufe 2 + 3 prüfen (Initramfs, Netzwerk)**

```bash
lsusb | grep -iE "netchip|linux foundation|postmarketos|18d1|1d6b|0525"
ip -br link
ip -br addr | grep 172.16.42
ping -c 3 172.16.42.1
```

Expected: neues USB-Gerät (RNDIS/NCM), neue Schnittstelle (`enp…u…` / `usb0`), Adresse `172.16.42.2/…`, Ping-Antworten.

Wenn Schnittstelle da, aber keine IP: `nmcli device set <schnittstelle> managed no` und `sudo ip addr add 172.16.42.2/16 dev <schnittstelle>`. **Nie `nmcli device connect`** (Vorfall 2026-10-12: hat das ungebundene Kabel-Profil des Nutzers gekapert). Siehe Skill `oriole-ssh`.

- [ ] **Step 5: Debug-Shell erreichen**

Run: `telnet 172.16.42.1` (falls `telnet` fehlt: `! sudo pacman -S inetutils`)
In der Shell: `uname -a; cat /proc/cmdline; ls /dev/block/ /dev/sd* 2>/dev/null; dmesg | tail -40`
Expected: Kernel `7.0.6…`, cmdline mit `pmos.debug-shell`, UFS-Blockgeräte sichtbar (`sda`…). Ausgabe vollständig ins Logbuch.

Optional (Spec: pstore prüfen): `ls /sys/fs/pstore 2>&1` in der Debug-Shell und am Host `grep -E 'CONFIG_PSTORE|CONFIG_PSTORE_RAM' ~/Projekte/Pixel6/pmaports/device/testing/linux-postmarketos-gs101/config-postmarketos-gs101.aarch64` → Ergebnis ins Logbuch (nur dokumentieren, nichts ändern). Serielle Konsole über USB-C wird in Phase 1 nicht verfolgt.

- [ ] **Step 6: Wenn `fastboot boot` scheitert**

Fehlermeldung wörtlich ins Logbuch. Bekannte Unterscheidung:
- `fastboot stage`/`boot` mit `FAILED (remote: …)` → Bootloader lehnt RAM-Boot ab. Mit dem Nutzer klären, ob direkt Task 7 Schritt 2 (Kernel flashen) vorgezogen wird; dabei bleibt Android über das Factory-Image wiederherstellbar.
- Befehle `OKAY`, aber Stufe 1 nicht erreicht → Kernel/DTB-Problem → Kandidat für Task 9 (Weg B). Vorher einmal neu booten in den Bootloader und Schritt 2 wiederholen, um Zufall auszuschließen.
- Stufe 1 ja, Stufe 2 nein → USB-Gadget fehlt; `pmaports/device/testing/device-google-oriole/modules-initfs` und Kernel-Config (`CONFIG_USB_DWC3`, `CONFIG_USB_CONFIGFS_NCM`/`RNDIS`) prüfen: `pmbootstrap kconfig check linux-postmarketos-gs101` und `grep -E 'DWC3|CONFIGFS_(NCM|RNDIS|ECM)' ~/Projekte/Pixel6/pmaports/device/testing/linux-postmarketos-gs101/config-postmarketos-gs101.aarch64`. Befund mit Nutzer besprechen, bevor geändert wird.

- [ ] **Step 7: Zurück in den Bootloader**

Gerät per Power + Lautstärke-runter (lang) in den Bootloader neu starten. Run: `fastboot devices` → Gerät gelistet.

- [ ] **Step 8: Logbuch + CLAUDE.md, Commit**

Erreichte Stufe, alle Ausgaben. Status: „Erledigt: Task 1–5; RAM-Boot Stufe <n>; Nächster Schritt: Task 6“ (bzw. „Task 9, weil …“).

```bash
git add CLAUDE.md logbuch.md
git commit -m "docs: erster RAM-Boot, Stufe <n> erreicht"
```

---

### Task 6: Rootfs auf `userdata`, Boot bis SSH (Stufe 4)

**Files:**
- Modify: `pmaports/device/testing/device-google-oriole/{kernel-cmdline.conf,APKBUILD}` (per `git revert`)
- Modify: `logbuch.md`, `CLAUDE.md`

**Interfaces:**
- Consumes: Task-5-Nachweis Stufe 3; pmaports-Commit „debug-shell“ aus Task 3
- Produces: Rootfs auf `userdata`; SSH-Login per RAM-Boot

- [ ] **Step 1: Debug-Shell zurücknehmen**

```bash
git -C ~/Projekte/Pixel6/pmaports revert --no-edit HEAD
cd ~/Projekte/Pixel6/pmaports/device/testing/device-google-oriole
sed -i 's/^pkgrel=0$/pkgrel=2/' APKBUILD
pmbootstrap checksum device-google-oriole
git -C ~/Projekte/Pixel6/pmaports commit -am "local: device-google-oriole: pkgrel=2 nach Entfernen von pmos.debug-shell"
pmbootstrap build device-google-oriole
```

(`revert` setzt pkgrel auf 0 zurück; pkgrel=2 erzwingt, dass das neue Paket das r1 im Rootfs ersetzt. Verifizieren: `grep ^pkgrel APKBUILD` → `pkgrel=2`, `grep -c debug-shell kernel-cmdline.conf` → `0`.)

- [ ] **Step 2: Neu installieren und prüfen**

Nutzer: `! pmbootstrap install` (Passwort erneut).
Run: `pmbootstrap export && grep -a -c "pmos.debug-shell" /tmp/postmarketOS-export/boot.img /tmp/postmarketOS-export/vendor_boot.img`
Expected: beide `0`.

- [ ] **Step 3: Rootfs flashen (BESTÄTIGUNG ERFORDERLICH)**

Befehl zeigen, Nutzer bestätigt. Gerät im fastboot-Modus:
`pmbootstrap flasher flash_rootfs`
Expected: `fastboot flash userdata …google-oriole.img` mit `OKAY` (Sparse-Upload in mehreren Teilen).

- [ ] **Step 4: RAM-Boot mit Rootfs**

Run: `pmbootstrap flasher boot`
Dann warten (bis 2 min) und:

```bash
ping -c 3 172.16.42.1
ssh <user>@172.16.42.1 'uname -a; cat /etc/os-release | head -3; df -h /; ip -br addr'
```

Expected: SSH-Login klappt; `uname` zeigt `7.0.6`/`gs101`; `/` ist das Rootfs (mehrere GB).

Wenn Ping geht, SSH aber nicht: `ssh -v …` ins Logbuch; Host-Key-Konflikt → `ssh-keygen -R 172.16.42.1`.
Wenn kein Ping: Debug-Shell-Commit per `git -C ~/Projekte/Pixel6/pmaports cherry-pick <hash aus Task 3>` + pkgrel auf `3` setzen (`sed -i 's/^pkgrel=.*/pkgrel=3/' APKBUILD`) + `pmbootstrap checksum device-google-oriole` + commit + `pmbootstrap build device-google-oriole` + `! pmbootstrap install` wieder aktivieren, dann Task 5 Step 5 – Initramfs-Log zeigt, warum Root nicht gefunden wurde.

- [ ] **Step 5: Logbuch + CLAUDE.md, Commit**

Status: „Erledigt: Task 1–6; SSH per RAM-Boot; Nächster Schritt: Task 7“.

```bash
git add CLAUDE.md logbuch.md
git commit -m "docs: Rootfs auf userdata, SSH per RAM-Boot erreicht"
```

---

### Task 7: Dauerhaft flashen und Neustart-Test

**Files:**
- Modify: `logbuch.md`, `CLAUDE.md`

**Interfaces:**
- Consumes: funktionierender RAM-Boot aus Task 6
- Produces: Gerät bootet postmarketOS ohne Host; Slot und geflashte Partitionen dokumentiert

- [ ] **Step 1: Slot festhalten**

Gerät im fastboot-Modus. Run: `fastboot getvar current-slot 2>&1 | head -1` → Logbuch.

- [ ] **Step 2: Kernel + vendor_boot flashen (BESTÄTIGUNG ERFORDERLICH)**

Befehl zeigen, Nutzer bestätigt:
`pmbootstrap flasher flash_kernel`
Expected: `fastboot flash boot …boot.img` und `fastboot flash vendor_boot …vendor_boot.img`, jeweils `OKAY`.

- [ ] **Step 3: vbmeta flashen (BESTÄTIGUNG ERFORDERLICH)**

Befehl zeigen, Nutzer bestätigt:
`pmbootstrap flasher flash_vbmeta`
Expected: avbtool erzeugt vbmeta mit disable-verification, `fastboot flash vbmeta …` `OKAY`.

- [ ] **Step 4: Neustart ohne Host-Eingriff**

Run: `fastboot reboot`
Expected: Gerät bootet; ggf. erscheint der Bootloader-Warnbildschirm „bootloader is unlocked“ (normal, nach einigen Sekunden weiter).

- [ ] **Step 5: SSH nach Kaltstart verifizieren**

```bash
ssh <user>@172.16.42.1 'uname -a; uptime; cat /proc/cmdline'
ssh <user>@172.16.42.1 'sudo reboot' ; sleep 90
ssh <user>@172.16.42.1 'uptime'
```

Expected: SSH vor und nach dem Reboot erfolgreich; `uptime` nach Reboot < 3 min.

Wenn Gerät nach Flash nicht bootet (Bootloop/„no valid slot“): in den Bootloader (Power + Lautstärke runter), Befund ins Logbuch, Rückweg per `oriole-recovery`-Ablauf (Task 8 Step 3 Inhalt) mit dem Nutzer besprechen; vor `flash-all.sh` Bestätigung einholen.

- [ ] **Step 6: Logbuch + CLAUDE.md, Commit**

Status: „Phase 1 Ziel erreicht (SSH nach Neustart); Nächster Schritt: Task 8 (Skills)“.

```bash
git add CLAUDE.md logbuch.md
git commit -m "docs: postmarketOS dauerhaft geflasht, SSH nach Neustart verifiziert"
```

---

### Task 8: Skills aus verifizierten Abläufen schreiben

**Files:**
- Create: `.claude/skills/oriole-flash/SKILL.md`, `.claude/skills/oriole-ssh/SKILL.md`, `.claude/skills/oriole-recovery/SKILL.md`
- Modify: `CLAUDE.md` (Wegweiser, Status)

**Interfaces:**
- Consumes: im Logbuch dokumentierte, tatsächlich funktionierende Befehle aus Task 2–7
- Produces: drei Skills mit Frontmatter `name`/`description`

- [ ] **Step 1: `oriole-flash` schreiben**

Inhalt nur aus Logbuch-verifizierten Befehlen. Gerüst:

```markdown
---
name: oriole-flash
description: postmarketOS-Image für das Pixel 6 (google-oriole) bauen, im RAM booten oder dauerhaft flashen. Verwenden bei „neu bauen“, „flashen“, „Kernel testen“, „Image aktualisieren“, „debug-shell einschalten“.
---

# oriole-flash

## Regeln
- Schreibende Befehle (`flasher flash_*`) nur nach Bestätigung durch den Nutzer.
- Jeder Versuch → logbuch.md.

## Ablauf
1. Paket ändern/bauen: <verifizierte Befehle aus Task 3/6>
2. Installieren: `! pmbootstrap install` (Nutzer)
3. Prüfen: <export + grep aus Task 3 Step 6>
4. RAM-Boot: `pmbootstrap flasher boot` (header v4 → stage vendor_boot + boot; `--cmdline` wirkt NICHT)
5. Dauerhaft: <flash_kernel, flash_vbmeta aus Task 7>

## Debug-Shell ein-/ausschalten
<cherry-pick/revert-Ablauf aus Task 3/6 mit pkgrel-Hinweis>
```

Die `<…>`-Stellen werden beim Ausführen mit den exakten Befehlen aus dem Logbuch ersetzt; ein Skill mit verbleibenden `<…>` gilt als nicht fertig.

- [ ] **Step 2: `oriole-ssh` schreiben**

Inhalt: Adressen 172.16.42.1/.2, Prüfkette `lsusb` → `ip -br link` → `ip -br addr` → `ping` → `ssh`, Host-IP ohne NetworkManager-Profil (`nmcli device set <if> managed no` + `ip addr add`; **nie `nmcli device connect`** – hat am 2026-10-12 die Kabelverbindung des Nutzers gekapert), Host-Key-Reset, telnet zur Debug-Shell – jeweils mit den in Task 5–7 tatsächlich benötigten Befehlen und Schnittstellennamen.

- [ ] **Step 3: `oriole-recovery` schreiben**

Inhalt: Factory-Image-Pfad und Prüfung (`sha256sum -c stock/SHA256SUMS`), Bootloader-Modus per Tastenkombination, `flash-all.sh` aus dem entpackten Image (Bestätigung erforderlich), Alternative Android Flash Tool (https://flash.android.com, Chrome/Chromium), **Bootloader erst nach erfolgreichem Stock-Boot sperren**. Als „nicht ausgeführt, nur vorbereitet“ kennzeichnen, solange der Rückweg nicht real getestet wurde.

- [ ] **Step 4: Verifizieren**

Run: `grep -n '<[^>]*>' .claude/skills/*/SKILL.md; head -4 .claude/skills/*/SKILL.md`
Expected: `grep` zeigt nur echte Platzhalter-freie Treffer wie `<user>` in Befehlen – jede Zeile mit `<verifizierte …>`, `<…>` oder `<Inhalt …>` muss ersetzt sein; jede Datei beginnt mit Frontmatter `name`/`description`.

- [ ] **Step 5: CLAUDE.md-Wegweiser + Status, Commit**

Wegweiser: Skills als verfügbar markieren. Status: „Phase 1 abgeschlossen; nächste Phase per Brainstorming planen (Kandidaten: Display-Konsole, Touch, WLAN, Akku)“.

```bash
git add .claude/skills CLAUDE.md
git commit -m "feat: Skills oriole-flash, oriole-ssh, oriole-recovery aus verifizierten Abläufen"
```

---

### Task 9 (nur bei Bedarf): Weg B – MR !9733, Kernel 7.3

**Auslöser:** Task 5 Step 6 ergibt „Befehle OKAY, Stufe 1 nicht erreicht“ (zweimal reproduziert) oder Stufe 2 scheitert nachweislich am Kernel. Vor Start mit dem Nutzer bestätigen.

**Files:**
- Modify: pmaports-Branch `local/mr9733`
- Modify: `logbuch.md`, `CLAUDE.md`

**Interfaces:**
- Consumes: debug-shell-Commit aus Task 3
- Produces: lokal gebauter `linux-postmarketos-gs101-7.3-r0`; danach Wiederholung Task 3 Step 5–6 und Task 5

- [ ] **Step 1: MR-Stand holen**

```bash
git -C ~/Projekte/Pixel6/pmaports fetch origin merge-requests/9733/head:local/mr9733
git -C ~/Projekte/Pixel6/pmaports switch local/mr9733
grep -E '^pkgver|^_commit' ~/Projekte/Pixel6/pmaports/device/testing/linux-postmarketos-gs101/APKBUILD
```

Expected: `pkgver=7.3`, `_commit="8b9af595477edb733be1dc911d3e704135d1b656"` oder neuer.

- [ ] **Step 2: Debug-Shell übernehmen**

```bash
git -C ~/Projekte/Pixel6/pmaports cherry-pick <hash des Task-3-Commits>
```

Bei Konflikt in `APKBUILD`: pkgrel auf (aktuell installierte + 1) setzen, `pmbootstrap checksum device-google-oriole`, `git add`, `git cherry-pick --continue`.

- [ ] **Step 3: Kernel lokal bauen**

Run: `pmbootstrap build --force linux-postmarketos-gs101 && pmbootstrap build device-google-oriole`
Expected: Build endet ohne Fehler (dauert lange, LLVM-Cross-Build).

- [ ] **Step 4: Installieren, exportieren, prüfen**

Nutzer: `! pmbootstrap install`. Dann Task 3 Step 6 ausführen; Expected dort: Kernel `7.3-r0`.

- [ ] **Step 5: Task 5 wiederholen, Logbuch + CLAUDE.md, Commit**

CLAUDE.md-Fakten: „Aktiver Weg: B (local/mr9733, Kernel 7.3)“.

```bash
git add CLAUDE.md logbuch.md
git commit -m "docs: auf Weg B (MR !9733, Kernel 7.3) gewechselt"
```
