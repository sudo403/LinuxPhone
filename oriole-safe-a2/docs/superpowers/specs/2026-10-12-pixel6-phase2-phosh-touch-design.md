# Pixel 6 (google-oriole) – Phase 2: Grafische Oberfläche (Phosh) + Touch

Datum: 2026-10-12
Status: Entwurf freigegeben, Spec zur Durchsicht
Roadmap: `docs/roadmap.md` (Teilprojekt A)

## 1. Ziel und Rahmen

**Ziel Phase 2:** Auf dem Pixel 6 läuft die Handy-Oberfläche **Phosh** und lässt sich per **Touch** bedienen.

**Einordnung:** Erster Schritt Richtung Langfristziel „Alltagshandy in einigen Monaten bis etwa einem Jahr“.

**Rahmen (aus Phase 1, unverändert gültig):**
- Privat, nichts upstream.
- Schreibende Gerätebefehle nur nach ausdrücklicher Freigabe.
- Bootloader nie sperren, solange pmOS drauf ist.
- Jeder Versuch ins Logbuch.
- Nie `nmcli device connect`.

**Rahmen neu:** Das Handy bleibt in Phase 2 **am USB-Kabel** – ohne Akkutreiber ist der Ladestand unbekannt, ohne Helligkeitsregelung bleibt das Display eventuell dauerhaft an.

**Nicht Teil von Phase 2:** Akku/Laden, WLAN/Bluetooth, Helligkeit/Display-Abschaltung, GPU-Beschleunigung, Audio, Kamera, Telefonie (Roadmap B–F).

## 2. Ausgangslage (gemessen am 2026-10-12, Console-Image, Kernel 7.0.6-gs101)

- **Display:** `/dev/dri/card0` = **simpledrm** (Treiber `simple-framebuffer`), Anschluss `card0-Unknown-1` connected, Modus 1080×2400; `/dev/fb0` = `simpledrmdrmfb`. Kernel: `CONFIG_DRM=y`, `CONFIG_DRM_SIMPLEDRM=y`. Bildschirm-Aktualisierung wird durch den Initramfs-Hook `soc-google-gs101/00-enable-fb.sh` freigeschaltet (`devmem2 0x1c300030 w 0x3061`).
- **Touch:** Eingabegerät `fts` vorhanden; Kernel `CONFIG_TOUCHSCREEN_STMFTS=y`, `CONFIG_TOUCHSCREEN_ST_FTS_V521_SPI=y`, `CONFIG_INPUT_EVDEV=m`. Port-MR !6728 (2025) meldete „Touchscreen doesn't work“ – aktueller Stand ungeprüft.
- **Tasten:** `gpio-keys`.
- **Kein:** Backlight-Gerät, Akku-Fuel-Gauge, WLAN/BT.
- **pmaports:** `postmarketos-ui-phosh` (pkgver 33) hängt u. a. an `phosh`, `greetd-phrog`, `postmarketos-base-ui-gnome(-mobile)`, `postmarketos-usb-moded`, `xdg-desktop-portal-phosh`; empfohlen `phosh-mobile-settings`, `phosh-tour`.
- **deviceinfo:** `deviceinfo_drm="false"` blendet DRM-UIs nur in `pmbootstrap init` aus; `pmbootstrap config ui phosh` umgeht das. Gerätepaket bleibt unverändert.
- **Locale:** Der pmbootstrap-3.12.0-Fehler bei `de_DE` (fehlende `/etc/profile.d/10locale-pmos.sh`) betrifft jede UI – kein pmaports-Paket liefert die Datei mehr.

## 3. Vorgehen (Weg A)

Neues Image mit `ui = phosh` bauen und flashen. Verworfen:
- **B** – Phosh per `apk add` nachinstallieren: bräuchte Internet über den Host (NAT/Forwarding) → Eingriff ins Host-Netz, nach dem Vorfall aus Phase 1 ausgeschlossen.
- **C** – Touch zuerst isoliert im Console-Image: kostet einen zusätzlichen Build-/Flash-Durchlauf; stattdessen Diagnosewerkzeuge ins Phosh-Image.

## 4. Image und Konfiguration

- `pmbootstrap config ui phosh`
- `pmbootstrap config extra_packages evtest,libinput-tools,mesa-utils`
- Service-Manager systemd (Kanal `systemd-edge`) bleibt.
- Locale bleibt beim Install `en_US.UTF-8`; danach Umstellung auf Deutsch auf dem Gerät (`localectl` bzw. Phosh-Einstellungen) – Zusatzziel, kein Pflichtkriterium.
- Login: `greetd` + `phrog`. Passwort des Benutzers `user` = Entsperr-PIN → beim `pmbootstrap install` eine **reine Ziffern-PIN** wählen.
- Rendering: Software (Mesa llvmpipe) auf simpledrm.

## 5. Flashen

Verifizierter Ablauf aus Phase 1 (Skill `oriole-flash`); wegen neuer Partitions-UUIDs immer **Rootfs und Kernel zusammen**:
1. `scripts/virenscanner-workaround.sh`; Nutzer: `cd ~/Projekte/Pixel6/pmaports && pmbootstrap install` (PIN vergeben).
2. Prüfen: `pmbootstrap export`, `pmos_root_uuid` aus `vendor_boot.img`; `apk info` enthält `postmarketos-ui-phosh`, `phosh`, `greetd-phrog`, `evtest`, `libinput-tools`, `mesa-utils`.
3. Fastboot: Nutzer `ssh -t user@172.16.42.1 sudo systemctl reboot --reboot-argument=bootloader` (Lautstärke-runter halten).
4. `fastboot getvar current-slot` = `a`; mit Freigabe `pmbootstrap flasher flash_rootfs` + `pmbootstrap flasher flash_kernel`; `fastboot reboot`. `vbmeta-noverify` und leeres `dtbo` bleiben.
5. Host: `ssh-keygen -R 172.16.42.1`; Schnittstelle per USB-ID `18d1:d001`, `nmcli device set <if> managed no`, `sudo ip addr add 172.16.42.2/16 dev <if>` (Skill `oriole-ssh`).

**Fallback:** Display schwarz und per SSH nicht reparierbar → Console-Image zurück (`pmbootstrap config ui console`, install, Rootfs + Kernel flashen).

## 6. Fehlersuche

SSH ist immer Notzugang.

| Symptom | Prüfen | Abhilfe |
|---|---|---|
| Display schwarz / nur Boot-Bild | `systemctl status greetd`, `journalctl -b -u greetd`, phoc-Log | phoc mit `WLR_RENDERER=pixman` (systemd-Drop-in für greetd) |
| Bild friert ein | `/sys/class/drm/card0-*/status`, Dienst neu starten | Bildschirm-Aktualisierung (DECON/devmem-Hook) gezielt untersuchen |
| Touch reagiert nicht | `evtest` auf `fts`-Gerät beim Tippen | keine Ereignisse = Treiber/Firmware → dokumentieren, **eigene Phase**, Phase 2 nicht aufblähen |
| Touch trifft falsch | `evtest`-Koordinaten vs. 1080×2400 | udev-Regel `LIBINPUT_CALIBRATION_MATRIX` als lokaler Commit im Gerätepaket |
| Keine Bildschirmtastatur | Phosh-OSK-Einstellung, `squeekboard` | per `gsettings` aktivieren |
| Zu träge | `top` | Animationen aus, Skalierung, GTK-Renderer |

**Regeln:**
- Dauerhafte Änderungen nur als lokaler Commit im pmaports-Klon (pkgrel+1, checksum, `build --lax`, install, Rootfs + Kernel flashen).
- `gsettings`/Dateien direkt auf dem Gerät nur zum Ausprobieren; was wirkt, wandert ins Paket.
- Maximal drei gescheiterte Lösungsversuche pro Problem, dann Grundsatzbesprechung mit dem Nutzer.

## 7. Erfolgskriterien Phase 2

| # | Kriterium | Nachweis |
|---|---|---|
| 1 | Phosh startet (Sperrbildschirm sichtbar) | Nutzer bestätigt; `systemctl is-active greetd` = active, Prozess `phosh` läuft |
| 2 | Touch trifft richtig, Wischen funktioniert | `evtest` liefert Ereignisse; Tippen oben links ≈ (0,0), unten rechts ≈ (1079,2399); Wischen öffnet Schnelleinstellungen |
| 3 | Entsperren per PIN über Bildschirmtastatur | Nutzer entsperrt in phrog |
| 4 | Apps starten (Terminal, Einstellungen, Dateien) | Nutzer startet; Prozesse per SSH sichtbar |
| 5 | Tippen per Squeekboard | Nutzer tippt im Terminal `echo hallo`, Ausgabe erscheint |
| 6 | SSH bleibt verfügbar | `ssh … uptime` während Phosh läuft und nach einem Neustart |

Zusatz (kein Muss): Oberfläche auf Deutsch.

## 8. Dokumentation

- Branch `phase2`; nach jedem Task Commit + Push auf das private Remote.
- `docs/roadmap.md` (neu) und `CLAUDE.md` (Status Phase 2, Roadmap-Verweis, neue Fakten) aktuell halten.
- Logbuch wie in Phase 1.
- Skills nur aus verifizierten Befehlen ergänzen; neuer Skill `oriole-ui` (Phosh-Fehlersuche, Touch-Kalibrierung), falls genug zusammenkommt.
