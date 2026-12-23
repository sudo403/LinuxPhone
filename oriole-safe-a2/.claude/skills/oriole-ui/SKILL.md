---
name: oriole-ui
description: Phosh-Oberfläche und Touch auf dem Pixel 6 (google-oriole) prüfen und reparieren. Verwenden bei „Bildschirm schwarz“, „Phosh startet nicht“, „Touch geht nicht“, „Touch falsch“, „Tastatur zu klein/gequetscht“, „alles zu klein“, „Oberfläche träge“, „Display geht nicht mehr an“, „SSH weg nach dem Entsperren“, „Sprache Deutsch“.
---

# oriole-ui

Verifiziert am 2026-10-12 (siehe `logbuch.md`, Phase 2). Gerätepaket `device-google-oriole` ab pkgrel 4 enthält die Korrekturen.

## Grundlagen
- Display (ab Kernel r18, 2026-10-13): **gs101-drm** – Anschluss `DSI-1`, 1080×2400@60, GPU (panfrost) rendert, DECON zeigt den Puffer direkt an; Übertragung nur bei Bildänderung; Panel wird bei „Display aus“ wirklich abgeschaltet. Rückfall: simpledrm (`Unknown-1`), siehe „Anzeige (gs101-drm)“.
- simpledrm meldet eine **falsche Panelgröße (285 × 635 mm)**. Folgen und Korrekturen (im Gerätepaket):
  - zu kleine Darstellung → `/etc/phosh/phoc.ini` mit `[output:Unknown-1] scale = 2.5` (und `[output:DSI-1] scale = 2.5` für gs101-drm, Gerätepaket ab pkgrel 7) (phoc liest `/etc/phosh/phoc.ini` statt `/usr/share/phosh/phoc.ini`, siehe `phosh-session`).
  - gequetschte Bildschirmtastatur (Stevia) → `mobi.phosh.osk scaling=[]` per `/usr/share/glib-2.0/schemas/90_google-oriole.gschema.override`.
- Touch: `fts` = `/dev/input/event1`, Koordinaten exakt 0–1079 × 0–2399, keine Kalibrierung nötig.
- Login: greetd + phrog; PIN = Passwort von `user` (= sudo-Passwort).
- Bildschirmtastatur: **Stevia** (`phosh-osk-stevia`), nicht Squeekboard.
- Kein Akkutreiber: Akkuanzeige zeigt 0 % (nur `tcpm-source-psy`) – Handy am Kabel lassen (Roadmap B).

## Zustand prüfen (SSH, siehe Skill `oriole-ssh`)
```
ssh user@172.16.42.1 'uptime; systemctl is-active greetd; pgrep -a phoc; pgrep -a phosh; systemctl --failed --no-legend'
ssh user@172.16.42.1 'journalctl -b --no-pager -t phoc | grep -i "Output .Unknown-1. added"'   # zeigt gemeldete mm
```
Erwartet: `active`, Prozesse `phoc`, `phosh`, `phosh-osk-stevia`. Bekannte harmlose Fehler: `plymouth-start.service`, `systemd-firstboot.service`.

## Benutzer-Einstellungen per SSH lesen/setzen (Sitzung von user)
```
ssh user@172.16.42.1 'export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus; gsettings get mobi.phosh.osk scaling'
```
Gilt nur, wenn die Phosh-Sitzung läuft (nach dem Entsperren bzw. Autologin). Was hilft, dauerhaft ins Gerätepaket (Skill `oriole-flash`).

## SSH weg nach dem Entsperren
Phosh fragt nach dem Entsperren nach dem USB-Modus (`usb-moded-notify`). **Immer „Developer“ wählen** – MTP/Laden schaltet das USB-Netz ab (Log: `usb-signaller … set_mode(mtp_ffs_mode)`). Standard laut `/usr/lib/usb-signaller/usb-signaller.toml`: `developer_mode`.

## Touch prüfen (Nutzer, sudo)
```
ssh user@172.16.42.1 'grep -B1 -A6 "Name=\"fts\"" /proc/bus/input/devices'      # → H: Handlers=… eventN
ssh -t user@172.16.42.1 'sudo timeout 20 evtest /dev/input/event1 | grep -E "ABS_MT_POSITION|Min|Max"'
```
In 20 s oben links und unten rechts tippen. Erwartet ≈ (0,0) und ≈ (1079,2399). Gespiegelt/gedreht → udev-Regel `LIBINPUT_CALIBRATION_MATRIX` im Gerätepaket (bisher nicht nötig).

## Skalierung testen (Nutzer, sudo)
⚠️ `/etc/phosh/phoc.ini` gehört seit pkgrel 3 zum Gerätepaket. Ein Test überschreibt die Paketdatei; bei späteren Paket-Updates legt apk dann nur `phoc.ini.apk-new` ab und die Paketänderung greift nicht. Nach dem Test: gewünschten Wert ins Gerätepaket übernehmen und die Datei zurücksetzen mit `ssh -t user@172.16.42.1 sudo apk fix device-google-oriole`.
```
ssh -t user@172.16.42.1 'sudo mkdir -p /etc/phosh && printf "[output:Unknown-1]\nscale = 2.5\n" | sudo tee /etc/phosh/phoc.ini >/dev/null && sudo systemctl restart greetd'
```
Neustart von greetd beendet die Sitzung → neu entsperren, USB „Developer“ wählen.

## Display wird dunkel
Leerlauf dimmt/schaltet ab; kurz Power drücken → Sperrbildschirm (verifiziert).

## Anzeige (gs101-drm) – verifiziert 2026-10-13 (r18, DSIM-Teil r22, DECON/DPP-Teil r24)
- **Prüfen (ohne root):**
  `ssh user@172.16.42.1 'ls /sys/class/drm; journalctl -k -b --no-pager | grep -E "gs101-drm angemeldet|s6e3fc3.*(an|aus):|DSI-Senden|kein Bildende|DECON-Fehler"'`
  → `cardN-DSI-1`, „gs101-drm angemeldet“, Panel-Zeilen mit `Power-Mode 0x9d`/`0x9f` (an) bzw. `0x08` (Sleep), keine Fehlerzeilen.
- **Bildzähler** (steht im Stillstand): `cat /sys/bus/platform/devices/1c300000.display-controller/frame_count`.
- **Details (Nutzer, sudo):** `sudo cat /sys/kernel/debug/gs101-drm/{decon,dpp,dsim}` – Bildadresse (`RDMA_BASEADDR_Y8`, im CMA-Bereich um 0xf08…–0xf88…), Trigger, Zähler `frame_starts/frame_dones/timeouts`.
- **Helligkeit:** `/sys/class/backlight/s6e3fc3/brightness` (0–2047, Werte 1–3 → 4; HBM gesperrt). Phosh-Regler wirkt direkt.
- **Bildschirm schwarz / Google-Logo bleibt stehen:** zuerst `uname -v` und Journal auf `failed to validate module … BTF` prüfen – Kernel (boot_a) und Module (Rootfs) passen nicht zusammen → Kernel zum installierten Paket flashen bzw. passendes Paket installieren (Skill `oriole-flash`).
- **Display geht nach „aus“ nicht wieder an:** Journal `s6e3fc3` / `DSI-Senden hängt`. Hintergrund: Nach „TE an“ sperrt der DSIM Befehle bis zum ersten Bild; jeder Befehl in diesem Fenster hängt 80 ms. Notschalter LP-Befehle: `echo 1 | sudo tee /sys/module/gs101_drm/parameters/lp_cmds` (umgeht die Sperre NICHT, nur für andere Panel-Probleme).
- **Notbremse** (zurück zu simpledrm, Nutzer): `printf "blacklist gs101_drm\nblacklist panel_samsung_s6e3fc3\n" | sudo tee /etc/modprobe.d/gs101-drm-aus.conf`, Neustart; rückgängig: Datei löschen, Neustart.
- **DSIM/D-PHY (ab r21, Phase 5b):** Bei „Display aus“ stoppt der Treiber DSIM + D-PHY (PLL aus, PHY isoliert), bei „an“ initialisiert er sie selbst. Journal: `Stopp (0): PLL_CON0 0x00000202 PLL_STAT0 0x00000000 MC_GNR_CON0 0x00000000` (nur beim ersten Stopp als Info), `erste eigene Init: PLL_STAT0 0x00000001 …`.
- **Bild schwarz nach Aus/An:** zuerst `sudo cat /sys/kernel/debug/gs101-drm/dsim` – `Zustand fehler`? Dann Journal `Init: Schritt …` (welcher Ablaufschritt scheiterte). Panel-Status: `sudo cat /sys/kernel/debug/dri/gs101-drm/DSI-1/panel/status` (Zustand, ID, Power-Mode 0x9d/0x9f an, 0x08 aus, Helligkeit). Notschalter zur Laufzeit: `echo 1 | sudo tee /sys/module/gs101_drm/parameters/dsim_keep`, dann aus/an (= Verhalten 5a, DSIM bleibt an); dauerhaft `/etc/modprobe.d/gs101-drm.conf` mit `options gs101_drm dsim_keep=1`.
- **Rettung von Hand** (komplettes Aus/An der Anzeige unter einem Sperrsatz; bei Display aus Journal `Rettung übersprungen`): `echo 1 | sudo tee /sys/kernel/debug/gs101-drm/recover`. Automatisch nach `DSI-Senden hängt` (höchstens alle 10 s, höchstens 3 ohne Bild dazwischen; erzwungene zählen nicht).
- **Registervergleich mit dem Bootloader-Dump:** `sudo cat /sys/kernel/debug/gs101-drm/dsim-regs > /tmp/r.txt`, holen, dann
  `awk 'NR == FNR { if ($1 == "DSIM0" || $1 == "DCPHY") d[$2] = $NF; next } ($2 in d) && d[$2] != $NF { printf "%-6s %s %s  Dump %s  jetzt %s\n", $1, $2, $3, d[$2], $NF }' docs/phase5/2026-10-13-regdump-2.txt r.txt`
  Erwartet bei Display an: nur LINK_STATUS1 (+0x0C) und INTSRC (+0x50). Bei Display aus wird die D-PHY nicht gelesen (isoliert).
- **DECON/DSC/DPP (ab r24, Phase 5c):** Bei „Display aus“ werden DECON0, DSC0/1 und DPP L0 gestoppt und zurückgesetzt, bei „an“ selbst initialisiert. Journal (erstes Mal als Info): `gs101-decon … Stopp (0): Zustand aus, GLOBAL_CON 0x00000020 …`, `gs101-dpp … Stopp (0): RDMA_IN_CTRL_0 0x00400000 BASEADDR_Y8 0x00000000 …`, `eigene Init (0): Zustand an …`. Zustand: `sudo head -4 /sys/kernel/debug/gs101-drm/decon` (Inits = Stopps, `Starts ohne RUN 0`), `sudo head -3 /sys/kernel/debug/gs101-drm/dpp`.
- **Bild schwarz/kaputt nach Aus/An (DECON-Teil):** `decon`/`dpp` lesen (Zustand `fehler`/`aus-ohne-reset`? `Starts ohne RUN` > 0?), Journal auf `DECON-Init`, `DECON-Stopp`, `Ebene nicht eingerichtet`, `kein RUN_STATUS`, `DECON-Fehler`. Notschalter `echo 1 | sudo tee /sys/module/gs101_drm/parameters/decon_keep` wirkt erst ab dem nächsten Aus – ist der DECON schon zurückgesetzt, hilft nur ein Neustart (bzw. RAM-Boot) mit gesetztem Schalter (`/etc/modprobe.d/gs101-drm.conf`: `options gs101_drm decon_keep=1`).
- **Registervergleich DECON/DPP:** `sudo sh -c 'cat /sys/kernel/debug/gs101-drm/decon-regs /sys/kernel/debug/gs101-drm/dpp-regs' > /tmp/r.txt`, holen, dann
  `awk 'NR == FNR { if ($1 ~ /^(DECON0|DECON_WIN|DECON0_WINCON|DECON_SUB|DPU_DMA_L0|DPP_L0)$/) d[$2] = $NF; next } ($2 in d) && d[$2] != $NF { printf "%-14s %s %s  Vorlage %s  jetzt %s\n", $1, $2, $3, d[$2], $NF }' docs/phase5/2026-10-13-regdump-2.txt r.txt`
  Erwartet bei Display an (übernommen wie nach eigener Init): nur FRAME_COUNT, GLOBAL_CON 0x133 (IDLE), TRIG_CON 0x3070, HW_TE_CNT, INT_EN 0x3011, OF_LEVEL, RDMA_ENABLE-Bit 2, XRGB-Format (IN_CTRL_0 0xFF400400, SRC_SIZE 0x09600440), BASEADDR (CMA), DMA-Debug +0x304, DPP_IO_CON 0, Schatten. Bei Display aus gegen `docs/phase5/2026-10-13-reset-probe/reset-probe-D-dpp-reset.txt`: nur HW_TE_CNT und DMA-Debug.
- **Nicht** `/dev/mem` auf PMU, SysMMU-DPU oder CMU_DISP – das Gerät hängt sofort (siehe `CLAUDE.md`).

## Deutsch (nach jeder Neuinstallation nötig, Nutzer)
```
ssh -t user@172.16.42.1 'sudo localectl set-locale LANG=de_DE.UTF-8 && sudo localectl set-x11-keymap de && sudo reboot'
```
pmbootstrap 3.12.0 kann `de_DE` bei der Installation nicht (fehlende `/etc/profile.d/10locale-pmos.sh`) – daher Installation mit `en_US.UTF-8`.

## Noch nicht benötigt (aus dem Plan, ungetestet)
- Display schwarz wegen GL/EGL: phoc mit `WLR_RENDERER=pixman` per Drop-in `/etc/systemd/system/greetd.service.d/pixman.conf` – war nicht nötig, phoc rendert mit llvmpipe.
