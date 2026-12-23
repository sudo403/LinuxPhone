# Pixel 6 Phase 2 (Phosh + Touch) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Auf dem Pixel 6 läuft Phosh auf simpledrm und lässt sich per Touch bedienen (6 Erfolgskriterien der Spec), SSH bleibt Notzugang.

**Architecture:** Neues postmarketOS-Image mit `ui = phosh` plus Diagnosepaketen, gebaut mit pmbootstrap 3.12.0 aus dem lokalen pmaports-Klon (Branch `local/oriole`, Gerätepaket unverändert). Rootfs und Kernel werden zusammen geflasht (neue Partitions-UUIDs). Verifikation je Kriterium per Nutzerbeobachtung + SSH-Befehle; Abweichungen werden nach der Fehlersuch-Tabelle der Spec behandelt.

**Tech Stack:** pmbootstrap 3.12.0, postmarketOS/Nura systemd-edge, Phosh (postmarketos-ui-phosh 33), greetd + phrog, phoc (wlroots), Mesa llvmpipe, simpledrm, evtest, libinput-tools, fastboot 37.

**Spec:** `docs/superpowers/specs/2026-10-12-pixel6-phase2-phosh-touch-design.md`

## Global Constraints

- Nichts upstream; im pmaports-Klon nie `git push`.
- Schreibende Gerätebefehle (`pmbootstrap flasher flash_*`, `fastboot flash/erase`) nur nach ausdrücklicher Freigabe; exakten Befehl vorher zeigen.
- Bootloader nie sperren, solange pmOS drauf ist.
- **Nie `nmcli device connect`.** Host-Netz zum Handy nur per `nmcli device set <if> managed no` + `sudo ip addr add 172.16.42.2/16 dev <if>`; Schnittstelle per USB-ID `18d1:d001` (Skill `oriole-ssh`).
- Jeder Geräteversuch ins `logbuch.md` (Befehl, Ergebnis, Boot-Stufe/Kriterium).
- pmbootstrap außerhalb der Claude-Sandbox; vorher `scripts/virenscanner-workaround.sh`; Builds nur mit `--lax`.
- `pmbootstrap install` und alle `sudo`-Befehle auf dem Gerät führt der Nutzer aus (Passwort/PIN).
- Nach jedem `pmbootstrap install`: Rootfs UND Kernel flashen.
- Handy bleibt in Phase 2 am USB-Kabel.
- Kurze Befehle, keine langen Beobachtungsschleifen; Display-Beobachtung beim Nutzer erfragen.
- Max. drei gescheiterte Lösungsversuche pro Problem, dann Grundsatzbesprechung.
- Branch `phase2`; nach jedem Task Commit + Push; Commit-Nachrichten mit den Attributionszeilen `Co-Authored-By: Claude Opus 5.5 (1M context) <noreply@anthropic.com>` und `Claude-Session: (entfernt)

## Review Focus

1. **Display wird nach Leerlauf schwarz und wacht nicht mehr auf** (Phosh-Blanking auf simpledrm ohne Backlight) – erwartet: Power-Taste weckt wieder auf; geprüft in Task 5 Step 4.
2. **USB-Netz verschwindet unter Phosh**, weil `postmarketos-usb-moded` das Gadget-Profil wechselt – erwartet: SSH bleibt erreichbar; geprüft in Task 2 Step 6 und Task 6.
3. **Phosh erscheint erst sehr spät** (Software-Rendering) – erwartet: Sperrbildschirm innerhalb von 3 min nach `fastboot reboot`; Zeit in Task 3 Step 1 festhalten.
4. **Touch liefert Ereignisse, aber gespiegelt/gedreht** – erwartet: Ecken-Test deckt es auf; Task 4 Step 3–4.
5. **Neue Session findet sich nicht zurecht**, weil CLAUDE.md/Roadmap veraltet – erwartet: Status nach jedem Task aktuell; geprüft in jedem Commit-Schritt.

---

## Dateistruktur

| Pfad | Zweck |
|---|---|
| `CLAUDE.md` | Status Phase 2, neue Fakten |
| `docs/roadmap.md` | Status Teilprojekt A |
| `logbuch.md` | Versuchsprotokoll |
| `.claude/skills/oriole-ui/SKILL.md` | neu (Task 7): Phosh-Start, Touch-Prüfung, Fehlersuche – nur verifizierte Befehle |
| `pmaports/device/testing/device-google-oriole/` | nur falls nötig: Kalibrier-udev-Regel / greetd-Drop-in als lokaler Commit |

---

### Task 1: Phosh-Image konfigurieren, bauen, prüfen

**Files:** Modify: `logbuch.md`, `CLAUDE.md`

**Interfaces:**
- Produces: `/tmp/postmarketOS-export/{boot.img,vendor_boot.img,google-oriole.img}` mit Phosh; neue `pmos_root_uuid` (im Logbuch).

- [ ] **Step 1: Ausgangszustand festhalten**

Run: `pmbootstrap config ui; pmbootstrap config extra_packages`
Expected: `console`, `none`.

- [ ] **Step 2: Konfiguration setzen**

```bash
pmbootstrap config ui phosh
pmbootstrap config extra_packages evtest,libinput-tools,mesa-utils
pmbootstrap config ui; pmbootstrap config extra_packages; pmbootstrap config locale
```
Expected: `phosh`, `evtest,libinput-tools,mesa-utils`, `en_US.UTF-8`.

- [ ] **Step 3: Virenscanner-Workaround, Nutzer installiert**

Run: `~/Projekte/Pixel6/scripts/virenscanner-workaround.sh`
Nutzer (eigenes Terminal): `cd ~/Projekte/Pixel6/pmaports && pmbootstrap install` – Passwort = reine Ziffern-PIN.
Expected: endet mit `DONE!`.

- [ ] **Step 4: Image prüfen**

```bash
cd ~/Projekte/Pixel6/pmaports && pmbootstrap export
ls -laL /tmp/postmarketOS-export/ | grep img
pmbootstrap chroot -r -- apk info -e postmarketos-ui-phosh phosh greetd-phrog evtest libinput-tools mesa-utils squeekboard
unpack_bootimg --boot_img /tmp/postmarketOS-export/vendor_boot.img --out /tmp/vb --format mkbootimg | grep -o "pmos_root_uuid=[^ ']*"
pmbootstrap chroot -r -- systemctl is-enabled greetd
```
Expected: drei `.img`; alle sieben Paketnamen ausgegeben (fehlt `squeekboard`, Ruling: Ersatz-OSK aus `postmarketos-ui-phosh-default-osk` prüfen mit `apk info -R postmarketos-ui-phosh-default-osk`); eine neue `pmos_root_uuid`; `enabled`.

- [ ] **Step 5: Logbuch + CLAUDE.md (Status „Task 1 erledigt, nächster Schritt Task 2“), Commit + Push**

```bash
git add -A . && git commit -m "chore: Phosh-Image gebaut und geprüft" && git push
```

---

### Task 2: Flashen und Notzugang SSH

**Files:** Modify: `logbuch.md`, `CLAUDE.md`

**Interfaces:**
- Consumes: Images aus Task 1.
- Produces: Gerät bootet Phosh-Image; SSH erreichbar (Kriterium 6, Teil 1).

- [ ] **Step 1: Nutzer bringt Handy in Fastboot**

Nutzer hält Lautstärke-runter und führt aus: `ssh -t user@172.16.42.1 sudo systemctl reboot --reboot-argument=bootloader`
Run: `fastboot devices; fastboot getvar current-slot 2>&1 | head -1`
Expected: `SERIENNUMMER	 fastboot`, `current-slot: a`.

- [ ] **Step 2: Flashen (FREIGABE ERFORDERLICH)**

Befehle zeigen, Freigabe abwarten, dann:
```bash
cd ~/Projekte/Pixel6/pmaports && pmbootstrap flasher flash_rootfs && pmbootstrap flasher flash_kernel
```
Expected: `userdata` sparse alle Teile OKAY; `boot_a` und `vendor_boot_a` OKAY.

- [ ] **Step 3: Neustart, Zeit merken**

Run: `date +%T; fastboot reboot`
Expected: `Finished`. Uhrzeit für Review Focus 3 notieren.

- [ ] **Step 4: Host-Key entfernen**

Run: `ssh-keygen -R 172.16.42.1`

- [ ] **Step 5: USB-Netz herstellen (Skill `oriole-ssh`)**

```bash
IFS_FOUND=$(for i in /sys/class/net/*; do [ "$(cat $i/device/../idVendor 2>/dev/null):$(cat $i/device/../idProduct 2>/dev/null)" = "18d1:d001" ] && basename $i; done)
[ "$(echo "$IFS_FOUND" | grep -c .)" = 1 ] || { echo "Abbruch: $(echo "$IFS_FOUND" | grep -c .) Treffer: $IFS_FOUND"; false; } && IF=$IFS_FOUND
nmcli device set "$IF" managed no
ip -br addr show "$IF" | grep -q "172.16.42.2/16" || sudo -n ip addr add 172.16.42.2/16 dev "$IF"
ping -c 2 -W 2 172.16.42.1
```
Expected: genau ein Treffer, Ping 0 % Verlust. Kein Treffer nach 3 min → `lsusb | grep 18d1` (USB-Gadget-Profil, Review Focus 2) und mit dem Nutzer klären.

- [ ] **Step 6: SSH + Grundzustand**

```bash
ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new user@172.16.42.1 'uname -r; uptime; systemctl is-active greetd; pgrep -a phosh; pgrep -a phoc; systemctl --failed --no-legend'
```
Expected: `7.0.6-gs101`; `active`; je ein Prozess `phosh` und `phoc`. Fehlschläge in `--failed` ins Logbuch.

- [ ] **Step 7: Logbuch + CLAUDE.md, Commit + Push**

```bash
git add -A . && git commit -m "chore: Phosh-Image geflasht, SSH erreichbar" && git push
```

---

### Task 3: Phosh-Anzeige (Kriterium 1)

**Files:** Modify: `logbuch.md`, `CLAUDE.md`; nur bei Bedarf `pmaports/device/testing/device-google-oriole/` (greetd-Drop-in)

**Interfaces:**
- Consumes: laufendes Gerät aus Task 2.
- Produces: sichtbarer Phosh-Sperrbildschirm.

- [ ] **Step 1: Nutzer beobachtet Display**

Frage an den Nutzer: Sperrbildschirm mit Uhrzeit sichtbar? Uhrzeit des ersten Erscheinens? Expected: ja, < 3 min nach Task 2 Step 3.

- [ ] **Step 2: Wenn schwarz/Boot-Bild – Logs lesen**

```bash
ssh user@172.16.42.1 'journalctl -b -u greetd --no-pager | tail -60; ls -la /dev/dri; cat /sys/class/drm/card0-*/status'
```
Fehlerzeile wörtlich ins Logbuch.

- [ ] **Step 3: Wenn phoc an GL/EGL scheitert – pixman testen (Gerät, flüchtig)**

Nutzer: `ssh -t user@172.16.42.1 'sudo mkdir -p /etc/systemd/system/greetd.service.d && printf "[Service]\nEnvironment=WLR_RENDERER=pixman\n" | sudo tee /etc/systemd/system/greetd.service.d/pixman.conf && sudo systemctl daemon-reload && sudo systemctl restart greetd'`
Expected: Sperrbildschirm erscheint. Wenn ja: Drop-in dauerhaft als lokaler Commit ins Gerätepaket (APKBUILD `source` + `package()` installiert `greetd.service.d/pixman.conf` nach `/usr/lib/systemd/system/greetd.service.d/`), pkgrel+1, checksum, `build --lax`, install, Rootfs + Kernel flashen.

- [ ] **Step 4: Fallback (Spec Abschnitt 5)**

Bleibt der Bildschirm nach drei Lösungsversuchen schwarz: mit dem Nutzer besprechen; auf dessen Wunsch zurück zum Console-Image: `pmbootstrap config ui console`, `pmbootstrap config extra_packages none`, Nutzer `pmbootstrap install`, Rootfs + Kernel flashen (Freigabe). Befund ins Logbuch, Roadmap-Eintrag für Teilprojekt A ergänzen.

- [ ] **Step 5: Logbuch + CLAUDE.md, Commit + Push**

---

### Task 4: Touch (Kriterium 2)

**Files:** Modify: `logbuch.md`, `CLAUDE.md`; bei Bedarf `pmaports/device/testing/device-google-oriole/` (udev-Kalibrierregel)

**Interfaces:**
- Produces: Touch-Ereignisse mit Koordinaten passend zu 1080×2400.

- [ ] **Step 1: Event-Gerät bestimmen**

```bash
ssh user@172.16.42.1 'grep -B1 -A6 "Name=\"fts\"" /proc/bus/input/devices'
```
Expected: Zeile `H: Handlers=… eventN`; N notieren.

- [ ] **Step 2: Ereignisse prüfen (Nutzer, sudo)**

Nutzer: `ssh -t user@172.16.42.1 sudo evtest /dev/input/eventN` und tippt einmal oben links, einmal unten rechts, dann Strg+C. Ausgabe (Zeilen mit `ABS_MT_POSITION_X/Y`) an Claude geben.
Expected: Ereignisse vorhanden. Keine Ereignisse → Spec: dokumentieren, eigene Phase anlegen (Roadmap ergänzen), Phase 2 bei Kriterium 2 als „nicht erreicht – ausgelagert“ führen.

- [ ] **Step 3: Ecken auswerten**

Expected: oben links X≈0..100, Y≈0..100; unten rechts X≈980..1079, Y≈2300..2399 (bzw. Wertebereich aus `evtest`-Kopf `Min/Max`, proportional).

- [ ] **Step 4: Falls gespiegelt/gedreht – Kalibrierung**

Matrix wählen (X gespiegelt: `-1 0 1 0 1 0`; Y gespiegelt: `1 0 0 0 -1 1`; beide: `-1 0 1 0 -1 1`; X/Y vertauscht: `0 1 0 1 0 0`). Datei `pmaports/device/testing/device-google-oriole/90-oriole-touch.rules`:
```
ACTION=="add|change", KERNEL=="event*", ATTRS{name}=="fts", ENV{LIBINPUT_CALIBRATION_MATRIX}="<gewählte Matrix>"
```
In APKBUILD `source` aufnehmen und in `package()` nach `/usr/lib/udev/rules.d/90-oriole-touch.rules` installieren; pkgrel+1, `pmbootstrap checksum device-google-oriole`, lokaler Commit, `build --lax`, Nutzer install, Rootfs + Kernel flashen (Freigabe), Step 2–3 wiederholen.

- [ ] **Step 5: Wischen**

Nutzer wischt von oben nach unten. Expected: Schnelleinstellungen öffnen sich.

- [ ] **Step 6: Logbuch + CLAUDE.md, Commit + Push**

---

### Task 5: Entsperren, Apps, Bildschirmtastatur, Leerlauf (Kriterien 3–5)

**Files:** Modify: `logbuch.md`, `CLAUDE.md`

- [ ] **Step 1: PIN-Entsperren (Kriterium 3)**

Nutzer entsperrt im Sperrbildschirm per Bildschirmtastatur. Expected: Startseite erscheint. Keine Tastatur → `ssh user@172.16.42.1 'export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus; gsettings get org.gnome.desktop.a11y.applications screen-keyboard-enabled; pgrep -a squeekboard'`; einschalten: `ssh user@172.16.42.1 'export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus; gsettings set org.gnome.desktop.a11y.applications screen-keyboard-enabled true'` (wirkt nur, wenn die Phosh-Sitzung als `user` läuft; vor dem Entsperren läuft phrog als greeter-Benutzer).

- [ ] **Step 2: Apps (Kriterium 4)**

Nutzer startet Terminal (King's Cross), Einstellungen, Dateien.
Run: `ssh user@172.16.42.1 'pgrep -a -f "kgx|gnome-control-center|nautilus|phosh-mobile-settings"'`
Expected: Prozesse sichtbar.

- [ ] **Step 3: Tippen (Kriterium 5)**

Nutzer tippt im Terminal `echo hallo` + Enter. Expected: `hallo` erscheint.

- [ ] **Step 4: Leerlauf (Review Focus 1)**

Nutzer lässt das Handy unberührt, bis das Display dunkel wird (Standard ~5 min), drückt dann kurz Power. Expected: Sperrbildschirm erscheint wieder. Wenn nicht: `ssh user@172.16.42.1 'journalctl -b --no-pager | grep -iE "phoc|dpms|blank" | tail -20'`; als Abhilfe Blanking abschalten: `ssh user@172.16.42.1 'export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus; gsettings set org.gnome.desktop.session idle-delay 0'` – dauerhaft per gschema-Override im Gerätepaket.

- [ ] **Step 5: Leistung**

Run: `ssh user@172.16.42.1 'top -bn1 | head -15'` während der Nutzer eine App öffnet. Ergebnis + Nutzer-Eindruck ([…]) ins Logbuch.

- [ ] **Step 6: Logbuch + CLAUDE.md, Commit + Push**

---

### Task 6: Neustart-Test, SSH, Deutsch (Kriterium 6 + Zusatz)

**Files:** Modify: `logbuch.md`, `CLAUDE.md`

- [ ] **Step 1: Neustart (Nutzer)**

Nutzer: `ssh -t user@172.16.42.1 sudo reboot`. Danach Task 2 Step 5 (USB-Netz) erneut.
Run: `ssh user@172.16.42.1 'uptime; systemctl is-active greetd; pgrep -c phosh'`
Expected: uptime < 5 min, `active`, ≥ 1; Nutzer sieht wieder den Sperrbildschirm.

- [ ] **Step 2: Deutsch (Zusatz, Nutzer)**

Nutzer: `ssh -t user@172.16.42.1 'sudo localectl set-locale LANG=de_DE.UTF-8 && sudo localectl set-x11-keymap de'`, danach `ssh -t user@172.16.42.1 sudo reboot`.
Run nach Neustart: `ssh user@172.16.42.1 'localectl status'`
Expected: `LANG=de_DE.UTF-8`; Nutzer sieht deutsche Oberfläche. Fehlt die Locale-Unterstützung, ins Logbuch und als offener Punkt in die Roadmap.

- [ ] **Step 3: Logbuch + CLAUDE.md, Commit + Push**

---

### Task 7: Skill, Roadmap, Abschluss

**Files:**
- Create: `.claude/skills/oriole-ui/SKILL.md`
- Modify: `docs/roadmap.md`, `CLAUDE.md`, `.claude/skills/oriole-flash/SKILL.md` (Hinweis auf `ui phosh`)

- [ ] **Step 1: Skill `oriole-ui` schreiben**

Frontmatter:
```markdown
---
name: oriole-ui
description: Phosh-Oberfläche und Touch auf dem Pixel 6 (google-oriole) prüfen und reparieren. Verwenden bei „Bildschirm schwarz“, „Phosh startet nicht“, „Touch geht nicht“, „Touch falsch“, „keine Tastatur“, „Oberfläche träge“, „Display geht nicht mehr an“.
---
```
Inhalt ausschließlich aus Logbuch-verifizierten Befehlen von Task 2–6: Zustandsprüfung (greetd/phosh/phoc), Event-Gerät + evtest, ggf. Kalibrierregel, ggf. pixman-Drop-in, OSK-Schalter, Leerlauf-Verhalten, Locale.

- [ ] **Step 2: Verifizieren**

Run: `grep -n '<[^>]*>' .claude/skills/oriole-ui/SKILL.md; head -4 .claude/skills/oriole-ui/SKILL.md`
Expected: nur echte Befehls-Platzhalter wie `<if>`; Frontmatter vorhanden.

- [ ] **Step 3: Roadmap + CLAUDE.md**

`docs/roadmap.md`: Phase 2 auf ✅ (oder mit Liste der nicht erreichten Kriterien), nächster Kandidat. `CLAUDE.md`: Status, neue Fakten (UI phosh, Touch-Stand, Rendering, ggf. Drop-ins), Skill-Wegweiser.

- [ ] **Step 4: Commit + Push**

```bash
git add -A . && git commit -m "feat: Skill oriole-ui, Roadmap und Status Phase 2" && git push
```
