---
name: oriole-flash
description: postmarketOS (Nura) für das Pixel 6 (google-oriole) bauen, installieren, im RAM booten oder dauerhaft flashen. Verwenden bei „neu bauen“, „flashen“, „Kernel testen“, „Image aktualisieren“, „Paket ändern“, „debug-shell einschalten“, „bootet nicht / springt zurück in Fastboot“.
---

# oriole-flash

Alle Befehle wurden am 2026-10-12 auf dem Gerät verifiziert (siehe `logbuch.md`).

## Regeln
- **Nichts upstream:** Commits im pmaports-Klon bleiben lokal (Branch `local/oriole`). Nie nach `origin` pushen, keine MRs/Patches/Issues – postmarketOS verbietet KI-generierte Beiträge.
- Schreibende Gerätebefehle (`pmbootstrap flasher flash_*`, `fastboot flash/erase`) nur nach ausdrücklicher Freigabe durch den Nutzer – exakten Befehl vorher zeigen.
- Jeder Versuch → `logbuch.md` (Befehl, Ergebnis, Boot-Stufe).
- pmbootstrap-Befehle außerhalb der Claude-Sandbox ausführen (`dangerouslyDisableSandbox`), sonst scheitern Chroot/sudo.
- Lange Beobachtungsschleifen vermeiden: Befehle kurz halten, dann den Nutzer fragen, was das Display zeigt. Schreibt der Nutzer während eines laufenden Befehls, wird dieser abgebrochen – Teile können trotzdem schon gelaufen sein.

## Voraussetzungen – nach jedem `flash-all.sh`/Android-Flash erneut herstellen
`flash-all.sh` schreibt Original-`vbmeta` und -`dtbo` zurück. Danach (mit Freigabe):
```
cd ~/Projekte/Pixel6
fastboot flash vbmeta stock/vbmeta-noverify.img
fastboot erase dtbo
```
- **Ohne `vbmeta-noverify` lehnt der Bootloader jedes pmOS-Image ab** und springt mit `enter-reason: reboot bootloader` zurück. `fastboot flash --disable-verification …` ist in fastboot 37 kaputt („Failed to find AVB_MAGIC“).
- `vbmeta-noverify.img` (neu) erzeugen, z. B. aus einem neueren Factory-Image:
  ```
  cp <entpacktes-image>/vbmeta.img stock/vbmeta-noverify.img
  printf '\000\000\000\003' | dd of=stock/vbmeta-noverify.img bs=1 seek=120 count=4 conv=notrunc
  xxd -s 120 -l 4 stock/vbmeta-noverify.img     # erwartet: 00000078: 0000 0003
  cmp -l <entpacktes-image>/vbmeta.img stock/vbmeta-noverify.img   # genau eine Zeile: 124 0 3
  ```
  Danach sha256 in `stock/SHA256SUMS` aktualisieren.
- Ob `dtbo` leer sein MUSS, ist unbelegt (DTBO allein war nicht die Ursache) – der verifizierte Zustand ist „leer“.

## Ablauf
1. **Virenscanner-Workaround** (nach jedem `pmbootstrap zap` und vor `install`):
   `~/Projekte/Pixel6/scripts/virenscanner-workaround.sh`
2. **Paket ändern** (im pmaports-Klon, Branch `local/oriole`): Datei ändern, `pkgrel` auf (aktuell + 1) setzen, dann
   ```
   pmbootstrap checksum device-google-oriole
   git -C ~/Projekte/Pixel6/pmaports commit -am "local: …"
   pmbootstrap build --lax device-google-oriole
   ```
   **Immer `--lax`** – strikte Builds löschen den native-Chroot samt Virenscanner-Wrapper.
3. **Installieren** – der Nutzer im eigenen Terminal (Passwortabfrage = Entsperr-PIN, nur Ziffern; UI ist `phosh`, siehe Skill `oriole-ui`). Läuft ein Backup-Backup (`pgrep -a Backup`), erst warten. Scheitert `install` an `mkfs.ext4 … No such device or address` (Timing) oder `umount … wird gerade benutzt`: `pmbootstrap shutdown`, dann erneut:
   `cd ~/Projekte/Pixel6/pmaports && pmbootstrap install`
   ⚠️ **Jedes `install` erzeugt neue Partitions-UUIDs.** Die neue `pmos_root_uuid` steht in `vendor_boot.img`. Darum gehören Rootfs und Kernel nach jedem `install` **immer zusammen** aufs Gerät: `flash_rootfs` UND (`flasher boot` oder `flash_kernel`). Nur Kernel mit altem `userdata` → Root wird nicht gefunden (sieht aus wie Stufe-2/4-Fehler).
4. **Prüfen:**
   ```
   pmbootstrap export
   grep -a -c "pmos.debug-shell" /tmp/postmarketOS-export/boot.img /tmp/postmarketOS-export/vendor_boot.img
   pmbootstrap chroot -r -- apk info -v | grep -E "^(linux-postmarketos-gs101|device-google-oriole)-"
   unpack_bootimg --boot_img /tmp/postmarketOS-export/vendor_boot.img --out /tmp/vb --format mkbootimg | grep -o "pmos_root_uuid=[^ ']*"
   ```
   Die Kernel-cmdline steht in `vendor_boot.img` (`vendor_cmdline`), `boot.img` enthält nur den Kernel. Auf dem laufenden Gerät zum Vergleich: `cat /proc/cmdline`.
5. **Slot prüfen:** `fastboot getvar current-slot` → muss `a` sein (Slot b ist `unbootable`). Alle Flash-Befehle schreiben in den aktiven Slot.
6. **Rootfs:** `pmbootstrap flasher flash_rootfs` → `userdata` (sparse, ~18 s).
7. **RAM-Boot (Kernel nicht geschrieben):** `pmbootstrap flasher boot`
   (= `fastboot stage vendor_boot.img` + `fastboot boot boot.img`; `--cmdline` wirkt dabei NICHT → Kernel-Parameter über `kernel-cmdline.conf` im Gerätepaket.)
8. **Kernel dauerhaft:** `pmbootstrap flasher flash_kernel` → `boot_a` + `vendor_boot_a`, dann `fastboot reboot`.
9. **Nur Kernelpaket ändern, ohne Neuinstallation** (verifiziert 2026-10-12, Einstellungen bleiben):
   - Paket bauen (Baurechner), `.apk` per `scp` nach `/tmp` aufs Handy.
   - Nutzer: `ssh -t user@172.16.42.1 sudo apk add --no-network --allow-untrusted /tmp/<paket>.apk` (ohne `--no-network` bricht apk ohne Internet ab; `--allow-untrusted`, weil mit dem Schlüssel des Bau-Rechners signiert).
   - Das Handy erzeugt per `boot-deploy` neue `/boot/boot.img` + `/boot/vendor_boot.img` (richtige UUID). Per `scp` holen, `sha256sum` vergleichen.
   - Testen ohne Schreiben: `fastboot stage vendor_boot.img && fastboot boot boot.img`; danach mit Freigabe `fastboot flash boot_a boot.img && fastboot flash vendor_boot_a vendor_boot.img && fastboot reboot`.
   - Hängt apk an „Unable to lock database“: `pkill gnome-software; sudo pkill -f "[a]pk-polkit-server"` – die eckigen Klammern sind Pflicht, sonst trifft `pkill -f` die eigene SSH-Shell.
   - **Nicht** nur den Kernel in ein altes `boot.img` tauschen (mkbootimg): Die Module auf dem Rootfs gehören dann zu einem anderen Build → `failed to validate module … BTF`, USB-Gadget fehlt, Handy erscheint gar nicht am USB (verifiziert 2026-10-13).
   - Pixelgenaue Screenshots (z. B. für Darstellungsfehler): `gdbus call --session --dest org.gnome.Shell.Screenshot --object-path /org/gnome/Shell/Screenshot --method org.gnome.Shell.Screenshot.Screenshot false false /tmp/x.png` (mit `DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus`); `grim` funktioniert mit phoc nicht.
   `pmbootstrap flasher flash_vbmeta` NICHT verwenden (schreibt leeres vbmeta; vbmeta-noverify reicht).

## In den Fastboot-Modus kommen
- Aus laufendem pmOS (Nutzer, wegen sudo-Passwort), dabei Lautstärke-runter halten:
  `ssh -t user@172.16.42.1 sudo systemctl reboot --reboot-argument=bootloader`
- Aus der Initramfs-Debug-Shell: Nutzer hält Lautstärke-runter, dann
  `{ sleep 2; echo 'reboot -f'; sleep 2; } | telnet 172.16.42.1`
- Hardware: Power + Lautstärke-runter gedrückt halten.

## Debug-Shell ein-/ausschalten
- **Ein** (konfliktfrei, kein cherry-pick – der alte Commit `3ecafa9992` passt nicht mehr auf den aktuellen pkgrel):
  ```
  cd ~/Projekte/Pixel6/pmaports/device/testing/device-google-oriole
  echo "pmos.debug-shell" >> kernel-cmdline.conf
  # pkgrel in APKBUILD auf (aktuell + 1) setzen
  pmbootstrap checksum device-google-oriole
  git -C ~/Projekte/Pixel6/pmaports commit -am "local: device-google-oriole: pmos.debug-shell"
  ```
  Dann bauen (`--lax`), installieren, Rootfs + Kernel flashen (siehe UUID-Hinweis). Shell per `telnet 172.16.42.1` (Root ohne Passwort, nur über USB – nach Gebrauch wieder ausschalten).
- **Aus:** Zeile `pmos.debug-shell` aus `kernel-cmdline.conf` entfernen, `pkgrel` erneut auf (aktuell + 1) – muss höher sein als die installierte Version –, checksum, committen, bauen, installieren. Prüfen: `grep -a -c pmos.debug-shell …` → 0.
- In der Debug-Shell: `pmos_continue_boot` bootet weiter, `cat /pmOS_init.log` zeigt das Initramfs-Log.

## Diagnose „springt zurück in Fastboot“
1. **Direkt nach dem fehlgeschlagenen Boot** `fastboot getvar enter-reason` abfragen. `reboot bootloader` = Bootloader hat abgelehnt (bisher immer AVB/vbmeta), nicht der Kernel. (Achtung: denselben Wert erzeugt auch ein gewollter Neustart in den Bootloader.)
2. **Abhilfe:** prüfen, ob `vbmeta_a` = vbmeta-noverify ist (nach `flash-all.sh` nicht mehr!) → mit Freigabe `fastboot flash vbmeta stock/vbmeta-noverify.img`; `dtbo` leer?
3. Gegenprobe ohne Schreiben: Original-`boot.img`/`vendor_boot.img` (liegen entpackt in `stock/oriole-cp3a.261005.002.a1/` bzw. im `image-oriole-*.zip`) per `fastboot stage`/`fastboot boot` starten und mit den pmOS-Images kreuzen.
4. Schon widerlegt (Logbuch 2026-10-12): „nur `dtbo` leeren“ und „`soc_id` im DTB fehlt“ – nicht erneut testen.
