# Vollverschlüsselung (Issue #10) – Plan

Stand 2026-12-19. Ziel: Wer das Handy ausgeschaltet findet, kann nichts lesen, auch wenn der Startcode nur eine kurze PIN ist. Vorbild ist
Android. Abweichungen stehen unten begründet.

## Entscheidungen des Nutzers (2026-12-19)

- **Schlüsselschutz wie Android über den Sicherheitschip Titan M2** (Weaver): kurze PIN beim Start, der Chip bremst Rateversuche.
- **Verschlüsselung im UFS-Controller (FMP)** wie Android, nicht auf der CPU.
- **Neu aufsetzen:** Auf dem Handy sind keine Daten, die mitmüssen.
- **Testschlüssel für RAM-Starts:** ja (zweiter Schlüsselplatz, Datei nur auf x1/zweitrechner, nur in RAM-Abbildern).
- Die Android-Partition `super` wird **nicht** als Testbereich benutzt.

## Wie Android es macht

1. **Metadaten-Verschlüsselung** des ganzen `userdata` (`dm-default-key`): AES-256-XTS, gerechnet im UFS-Controller (FMP, „Flash Memory
   Protector“). Der Schlüssel ist hardwaregebunden (KeyMint, GSA); der Bootloader setzt dazu `ufs_pixel_fips140.use_hw_keys=true`.
2. **Dateiweise Verschlüsselung** (FBE): Die Schlüssel der Benutzerdaten hängen am „synthetischen Passwort“. Das gibt es nur mit der
   Bildschirm-PIN **und** einem Wert aus dem **Titan M2**: Die PIN wird gestreckt (scrypt), daraus ein Weaver-Schlüssel; der Chip liefert den
   zugehörigen Weaver-Wert nur bei passendem Schlüssel und lässt nach Fehlversuchen immer länger warten. Ohne den Chip nützt ein ausgelesener
   Speicher nichts, und am Chip lässt sich eine PIN nicht in brauchbarer Zeit erraten.
3. **Weg zum Titan M2 beim gs101:** nicht direkt per SPI, sondern über den Sicherheitskern **GSA** im SoC. Androids Bibliothek
   `libnos_datagram_citadel` öffnet `/dev/gsc0` und schickt per `ioctl(GSC_IOC_GSA_NOS_CALL)` App-Nummer, Parameter und Daten. Der Treiber
   `gsa_gsc.c` (GPL, `quellen/soc-gs/drivers/soc/google/gsa/`) reicht das als **GSA-Mailbox-Befehl 65** mit einem DMA-Puffer weiter.
   Die Weaver-App (`nos_app_weaver.so`) kennt `GetConfig`, `Write`, `Read`, `WarmUp`, `GetTimeout` mit Protobuf-Nachrichten (AOSP
   `external/nos/host/generic`, quelloffen).

## Was wir übernehmen, was nicht

| Teil | Android | Hier | Grund |
|---|---|---|---|
| Rechenweg | FMP im UFS-Controller | FMP über `dm-inlinecrypt` (Rückfall `dm-crypt`, gleiche Daten) | Kernel 7.3 hat Googles FMP-Treiber für gs101 (`ufs-exynos.c`) und `dm-inlinecrypt` |
| PIN-Schutz | Weaver im Titan M2 | **Weaver im Titan M2**, über GSA wie Android | Entscheidung des Nutzers |
| Schlüsselkette | PIN → scrypt → Weaver → synthetisches Passwort → FBE-Schlüssel | PIN → Streckung → Weaver → LUKS2-Schlüsselplatz → Datenträgerschlüssel | LUKS2 verwaltet Schlüsselplätze (Weaver, Notfall, Test) |
| Schlüsselart im FMP | hardwaregebunden | Rohschlüssel | Der Mainline-FMP-Treiber kennt nur Rohschlüssel; hardwaregebunden bräuchte KeyMint in Trusty – später möglich |
| Umfang | Metadaten + Dateien | ganze Wurzel-Partition | entspricht Schicht 1; mit Weaver-Bindung am Datenträgerschlüssel ist der Schutz gegen Auslesen derselbe |
| Entsperren | nach dem Start im System | im Initramfs vor dem Einhängen | Anders geht es mit einer verschlüsselten Wurzel nicht |

**Schlüsselkette (Entwurf, nach Androids `SyntheticPasswordManager`):**

1. `t = scrypt(PIN, salt)` mit Androids Werten (`scryptLogN 11, LogR 3, LogP 1`); `salt` (16 Bytes, zufällig) steht im LUKS2-Kopf (Token
   `oriole-weaver`, zusammen mit der Platznummer).
2. Weaver-Schlüssel `k = HMAC-SHA256(t, "oriole weaver key")[0..16]`; der Titan M2 gibt den beim Einrichten zufällig erzeugten Weaver-Wert
   `w` (16 Bytes) nur gegen `k` heraus und bremst Fehlversuche (`ReadResponse.throttle_msec`).
3. LUKS2-Passwort `p = hex(HMAC-SHA256(t, "oriole luks" ‖ w))`. Weil `w` 128 Bit Zufall trägt, braucht der Schlüsselplatz keine teure
   Streckung mehr (Android streckt dort ebenfalls nur einmal, mit scrypt).

Ohne den Titan M2 hilft also weder ein ausgelesener Speicher noch beliebig viel Rechenzeit; am Chip selbst ist die Zahl der Versuche begrenzt.
Gerechnet wird mit OpenSSL (`EVP_KDF` scrypt, HMAC), das cryptsetup ohnehin ins Initramfs bringt.

**Notfall-Schlüssel:** Fällt der Titan M2 aus oder wird sein Weaver-Platz gelöscht, ist die PIN wertlos. Darum ein zweiter LUKS2-Platz mit
einem langen Notfall-Passwort, das der Nutzer aufschreibt (Android hat stattdessen keinen Rückweg: Daten weg).

## Befunde (2026-12-19)

- **Aufteilung:** `userdata` (sda27, 110 GB) enthält eine eigene Partitionstabelle: p1 `/boot` (480 MB, ext2, bleibt unverschlüsselt, daraus
  schreibt `oriole-kernel-update` die Slots), p2 Wurzel (109,8 GB ext4). Das Initramfs hängt beide heute über `loop0` ein. **Für FMP darf
  zwischen Verschlüsselung und UFS kein Loop-Gerät liegen** (Loop reicht den Krypto-Kontext nicht weiter): Das Entsperrprogramm legt
  `inlinecrypt` direkt auf `sda27` mit dem Versatz von p2 an.
- **Kernel r326:** `DM_CRYPT=y`, AES mit ARMv8-Krypto-Befehlen da. Für FMP fehlen `BLK_INLINE_ENCRYPTION`, `SCSI_UFS_CRYPTO`,
  `DM_INLINECRYPT`. FMP wird per SMC eingeschaltet (`SMC_CMD_FMP_SECURITY`, `SMU_INIT`) und nach dem Aufwachen erneut
  (`SMC_CMD_FMP_SMU_RESUME`), Dateneinheit 4096 Bytes, nur AES-256-XTS.
- **Formatfrage:** `dm-inlinecrypt` mit 4096-Byte-Sektoren verlangt `iv_large_sectors`. `cryptsetup open` setzt das bei LUKS2 nie. Darum: LUKS2-Kopf nur
  für PIN-Ableitung und Schlüsselplätze, die Abbildung legt unser Entsperrprogramm an (`inlinecrypt` bzw. als Rückfall `crypt` mit
  `sector_size:4096 iv_large_sectors`, beide liefern dieselben Daten). Gefahr: Ein bloßes `cryptsetup open` zeigt Datenmüll, ein `fsck` darauf
  würde zerstören. Schutz: eigenes LUKS2-Label/Subsystem `oriole-inline`, das Entsperrprogramm prüft es, Warnung in CLAUDE.md.
- **GSA:** Unser Kerneltreiber `gsa-aoc` spricht die GSA-Mailbox (0x17c90000) schon an (Befehl 90, AoC-Firmware laden, mit DRAM-Adresse).
  Für den Titan M2 fehlen Befehl 65 und die Gerätedatei `/dev/gsc0`; der Android-Gerätebaum hat dazu den Knoten `gsa_gsc@0`
  (`google,gs101-gsa-gsc-v1`, Interrupt gpa9-5, `ctdl_ap_irq` gpa9-1).
- **postmarketOS:** Das Initramfs prüft `cryptsetup isLuks` und ruft `fde-unlock` (Paket `postmarketos-buffybox-unl0kr`: `unl0kr | cryptsetup open`)
  so lange, bis `root` steht. Ein eigener Anbieter von `postmarketos-fde-unlocker` ersetzt nur dieses Skript. Auf dem Handy: cryptsetup 2.8.8.
- **Anzeige und Touch kommen heute erst nach dem Wurzel-Einhängen:** simpledrm bei 15,0 s, Touch (`fts`) bei 16,5 s, das Initramfs ist bei
  13,7 s fertig. Für die PIN-Eingabe müssen die fehlenden Lieferanten (Takt, Regler, SPI) ins Initramfs.
- **Lademodus** (`oriole-charging-mode`, Python + cairo) läuft aus der Wurzel; mit Verschlüsselung muss er vor dem Entsperren laufen.
- **Rettung bei Tests:** `oriole-test-boot` und `kaltstart-rettung` laufen aus der Wurzel; der Testschlüssel (V6) hält sie nutzbar.

## Stand

| Schritt | Ergebnis |
|---|---|
| V1 | ✅ 2026-12-19 13:00: Titan M2 „Dauntless D2“, Nugget 0.3.2; Weaver 64 Plätze, 16/16 Bytes |
| V2 | ✅ 2026-12-19 13:49: Kernel r327 in Slot a (`/dev/gsc0`, FMP), Kaltstart in Ordnung |
| V3 | ✅ `tools/titan/oriole-weaver`: schreiben, lesen, falscher Schlüssel abgewiesen (Testplatz 63) |
| V4 | ✅ FMP = dm-crypt in beiden Richtungen, auch über 5 deep-Zyklen; FMP etwa doppelt so schnell |
| V8 | ✅ 2026-12-19 18:00: neu aufgesetzt, Wurzel verschlüsselt, Start mit PIN <PIN> über Weaver und FMP; keine `crypttab` (siehe Status) |
| V5 | weitgehend: Testpaket `oriole-fde` 0.1.0-r3 (Hook `hooks-extra/50-oriole-fde.sh`). Im echten Initramfs (RAM-Start, Probe-Container) geprüft: PIN-Eingabe mit unl0kr → Weaver → FMP, Notfall-Passwort und Testschlüssel; normaler Start ohne Container unverändert. Lehren: Module im Initramfs nie von udev laden lassen (`00-enable-fb.sh` schreibt per devmem in DECON → Hänger, wenn `gs101_drm` schon geladen ist), `exynos_mailbox` mitnehmen (sonst keine PMIC-Regler → weder Anzeige noch Touch), vor unl0kr `udevadm settle` (sonst doppelte Tipps). Offen: Anzeige von Wartezeiten, eigenes Repo |
| V9 | ✅ bis auf einen Punkt (2026-12-19 21:07): deep 10/10 mit Datenprüfung (`scripts/fde-deep.sh`), Kernel-Update r327→r328 über Slot b mit PIN, Lademodus (Ladeanzeige → 2 s → PIN, Marke gesetzt), Notfall-Passwort des Nutzers im echten Start, Initramfs-Update über Slot a (`oriole-system` 1.4.0), `oriole-fde` 0.1.2 (Notfall-Passwort nie an den Titan). **Offen: der Titan drosselt falsche Schlüssel nicht** (18× ohne Wartezeit, Testplatz 62) – laut REA ein Testfehler: derselbe falsche Schlüssel zählt nur einmal (`2026-12-19-titan-weaver-drosselung.md`), Bestätigung am Handy offen; ein ungeklärter Abbruch beim ersten Start aus Slot b (20:26); Testschlüssel vor dem Alltag entfernen |

## Schritte

Reihenfolge nach Risiko: zuerst klären, ob Titan M2 und FMP überhaupt antworten.

| Schritt | Inhalt | Fertig, wenn |
|---|---|---|
| V1 Titan M2 erreichen | Probemodul: GSA-Befehl 65 an die Nugget-App 0 (nur Version lesen) | Versionstext des Titan M2 im Kernelprotokoll |
| V2 Kernel r327 | FMP-Optionen an; `/dev/gsc0` im GSA-Treiber (Befehl 65 wie `gsa_gsc.c`, nur NOS-Aufrufe, kein Reset, kein TPM) | `/sys/block/sda/queue/crypto/` zeigt AES-256-XTS/4096; `/dev/gsc0` antwortet; deep wie bisher |
| V3 Weaver | kleines C-Programm (`oriole-weaver`): Protobuf-Nachrichten von Hand, `GetConfig`, `Read`, `Write`, `GetTimeout`; nur ein eigener Platz | Schreiben/Lesen, falscher Schlüssel → Wartezeit wie Android |
| V4 FMP-Probe | Testbereich innerhalb der heutigen Wurzel: vorbelegte Datei, ihre Blöcke per `dm-linear` direkt auf `sda27` (vorher Muster über die Datei schreiben und über die Abbildung zurücklesen, erst dann benutzen); gleicher Schlüssel über `inlinecrypt` und `crypt` → identische Rohdaten; 50 deep-Zyklen mit Schreiben/Prüfen; Durchsatz und Strom | keine Abweichung, sonst Rückfall `crypt` |
| V5 Entsperren | Paket `oriole-fde`: PIN-Eingabe (unl0kr), Weaver, LUKS2, `inlinecrypt` direkt auf `sda27`; Module für Anzeige, Touch und GSA ins Initramfs | RAM-Start mit Probe-Container: PIN, Touch, Entsperren; falsche PIN → Wartezeit angezeigt |
| V6 Testschlüssel | zweiter Platz mit Schlüsseldatei nur auf x1/zweitrechner; `ram-boot.sh` legt sie nur ins RAM-Abbild (`cryptkey=`) | RAM-Tests laufen ohne Nutzer |
| V7 Lademodus im Initramfs | Ladeanzeige ohne Python vor dem Entsperren; 2 s Einschalttaste → PIN | Ausschalten am Kabel wie heute |
| V8 Neu aufsetzen | `pmbootstrap install` mit unserem Paketstand, Wurzel verschlüsselt (Format, Abbild über USB in den Container), PIN und Notfall-Passwort einrichten | Handy startet mit PIN, alle Dienste laufen, Einstellungen von Hand in Pakete übernommen |
| V9 Abnahme | Kaltstart, deep 20 Zyklen, Strom, Kernel-Update über die Slots, Lademodus, Notfall-Passwort, Rückweg | Nutzer bestätigt |

## V8 Neuaufsetzen – Ablauf (Entwurf 2026-12-19)

Grundsatz: Das verschlüsselte Abbild entsteht vollständig auf zweitrechner. Dort rechnet `oriole-fde open` mangels FMP über
`dm-crypt` (gleiches Datenformat wie FMP, am Gerät geprüft). Das Handy bekommt es wie bisher per `fastboot flash userdata`.

1. **Abbild bauen (Nutzer, interaktiv):** `pmbootstrap install` mit unserem Paketstand (alle `@oriole`-Pakete samt `oriole-fde`),
   unverschlüsselt. Ergebnis: `userdata`-Abbild mit p1 `/boot` und p2 Wurzel (ext4).
2. **Verschlüsseln (Skript, sudo auf zweitrechner):** neues Abbild mit derselben Partitionstabelle, aber p2 über die ganze Größe
   von `userdata` (110 GB, dünn belegt). `oriole-fde format` mit dem **Notfall-Passwort** (Platz 0) und der **UUID der bisherigen
   Wurzel**; ext4 der Wurzel bekommt eine neue UUID; ext4 per `dm-crypt` hineinschreiben und auf volle Größe bringen;
   Testschlüssel (Platz 2, Datei nur auf x1/zweitrechner). In der Wurzel `/etc/crypttab` (`root UUID=… none noauto`), damit
   boot-deploy die UUID des Containers auf die Kernel-Zeile schreibt, `/etc/fstab` auf die neue ext4-UUID. Grund für die
   gleiche UUID: die geflashten Boot-Abbilder suchen genau diese.
3. **Vorher am Handy sichern:** `~/kt`-Rückwege werden mit gelöscht; Modem-/EFS-Partitionen und `persist` liegen außerhalb von
   `userdata` und bleiben unberührt. Fingerabdrücke müssen neu angelernt werden.
4. **Flashen (mit ausdrücklicher Zustimmung):** `fastboot flash userdata` (Sparse-Abbild) und die zum Abbild gehörenden
   `boot`/`vendor_boot` in den aktiven Slot.
5. **Erster Start:** Notfall-Passwort in unl0kr; danach am Handy `oriole-fde enroll` → **PIN** an einen Weaver-Platz (nicht die
   Testplätze 62/63). Nächster Start mit PIN.
6. **Abnahme:** V9.

Rückweg: unverschlüsseltes Abbild aus Schritt 1 flashen (löscht ebenfalls `userdata`).

## Vorsicht beim Titan M2

- Nur die Weaver-App und die Versionsabfrage benutzen. Nie Firmware-Aktualisierung, Reset, `oemlock`/AVB (Bootloader-Sperre!) oder
  KeyMint-Aufrufe ohne eigene Prüfung.
- Weaver-Plätze nur schreiben, die wir selbst vergeben (Android ist gelöscht, seine Plätze sind wertlos, bleiben aber unberührt).
- Fehlversuche verlängern die Wartezeit im Chip dauerhaft: Tests mit falschem Schlüssel nur auf einem eigenen Testplatz.

## Rückweg

Bis V8 ändert sich am laufenden System nichts Dauerhaftes (Kernel r327 nur mit neuen Optionen und `/dev/gsc0`). V8 löscht die Wurzel; zurück
per `pmbootstrap install` ohne Verschlüsselung und `fastboot flash userdata` (nur mit Zustimmung).

## Notschalter (geplant)

- FMP aus, Software-Rückfall: Kernel-Zeile `oriole_fde.inline=0` (Entsperrprogramm nimmt `crypt`, gleiche Daten).
- Titan M2 nicht erreichbar: Notfall-Passwort (unl0kr bietet es nach der PIN-Eingabe an).
