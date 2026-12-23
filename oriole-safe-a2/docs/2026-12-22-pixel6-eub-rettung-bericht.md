# Ein Pixel 6 (google-oriole) aus dem Boot-ROM zurückholen – ohne Datenverlust

**Erfahrungsbericht, 21./22. Dezember 2026.** Ein Google Pixel 6 unter postmarketOS startete
nach einem Fehler beim Setzen der A/B-Slot-Merker nicht mehr und ging auch nicht in Fastboot. Es
ließ sich vollständig und ohne Datenverlust über den USB-Rettungsmodus des Boot-ROM zurückholen.
Dieser Bericht hält Ursache, Weg und die Stolperfallen fest – besonders eine Linux-USB-Hürde, an der
mehrere öffentliche Berichte bisher hängen blieben.

> Zusammenfassung für Eilige: Kein startbarer A/B-Slot **und** fehlendes `fastboot_ok`-Bit in
> `devinfo` → das Gerät landet im Boot-ROM-USB-Modus (`18d1:4f00`, „Pixel ROM Recovery") statt in
> Fastboot. Rettung über das signierte, USB-bootfähige BL1 aus **pixel-eub** (Profil muss zum
> Bootloader-Stand des Geräts passen), dann `fastboot --set-active=b`, Neustart. Auf Linux scheitert
> das USB-Init-Handshake oft mit `LIBUSB_ERROR_TIMEOUT (-7)`; Abhilfe: xHCI-Controller neu binden und
> danach USB-Autosuspend abschalten.

---

## Ausgangslage

- **Gerät:** Google Pixel 6 (Codename `google-oriole`, SoC Google Tensor GS101), Bootloader entsperrt.
- **System:** postmarketOS mit eigenem Mainline-Kernel, Wurzel-Dateisystem verschlüsselt (LUKS2-Kopf,
  Daten per inline-crypt / FMP), beide A/B-Slots mit demselben System belegt.
- **Rechner:** ein Linux-Laptop (Arch-Abkömmling) mit `fastboot`, `gcc` und `libusb-1.0`.

Das Gerät nutzt – wie alle Pixel – eine A/B-Partitionierung. Welcher Slot startet, steht in der
Partition `devinfo`: je Slot ein Satz Bits (`active`, `successful`, `unbootable`) und ein
`retry_count`. Ein Dienst setzt nach jedem erfolgreichen Start das `successful`-Bit des laufenden
Slots.

## Was schiefging

Für unbeaufsichtigte Nachttests sollte jeder Absturz in Fastboot enden statt vor der
PIN-Abfrage. Ein kleines Skript schrieb dafür die Slot-Merker in `devinfo` um. Dabei wurde **das
Bit `fastboot_ok` (0x08) vergessen.** Geschrieben wurde:

| | Slot A | Slot B (aktiv) |
|---|---|---|
| vorher | retry 2, `successful` | retry 2, `active` + `successful` |
| geschrieben (falsch) | retry 0, keine Bits | retry 0, nur `active` |
| richtig wäre gewesen | retry 0 | retry 0, `active` + **`fastboot_ok`** |

Beim nächsten Neustart verschwand das Gerät vom USB und kam nicht wieder – kein Fastboot, kein SSH,
kein Bild.

## Warum kein Fastboot? Ein Blick ins BL1

Das BL1 (erste von Google signierte Bootstufe, aus dem Flash geladen) entscheidet anhand von
`devinfo`. Vereinfacht:

| Lage des aktiven Slots | Folge |
|---|---|
| `successful`, nicht `unbootable` | normaler Start |
| nicht `successful`, aber `retry_count` > 0 | ein Versuch abziehen, starten |
| keine Versuche, **`fastboot_ok` gesetzt** | bis zum Bootloader starten, dort **Fastboot** |
| keine Versuche, anderer Slot startbar | Slot wechseln, Neustart |
| nichts davon | **USB-Rettung** anfordern: die nächsten Stufen müssen vom PC kommen |

Genau die letzte Zeile trat ein: beide Slots ohne Versuche, keiner `successful`, und ohne
`fastboot_ok` fehlte der Weg in Fastboot. Das Gerät fiel in den USB-Rettungszweig.

## Das Symptom am PC

Das Gerät meldete sich wiederholt als USB-Gerät `18d1:4f00` mit dem Produktnamen **„Pixel ROM
Recovery"**, trennte sich nach Sekunden wieder und tauchte erneut auf. Dieser Modus ist der
**EUB-Modus (Exynos USB Boot)** des Boot-ROM (iROM) im SoC – die allererste Stufe in Silizium, noch
vor BL1.

Wichtig und anfangs irreführend: Hält man beim Einschalten **Power + Lauter + Leiser**, erzwingt das
iROM diesen EUB-Modus selbst und verlangt dann die Stufe **`bl1`** über USB. Ohne Tasten dagegen
kann BL1 schon aus dem Flash laufen und erst eine spätere Stufe anfordern. Das ist ein wesentlicher
Unterschied, siehe unten.

## Erster Rettungsversuch – und warum er scheiterte

Ein selbstgeschriebenes Werkzeug (serielle CDC-ACM-Schnittstelle) ging davon aus, BL1 laufe bereits
aus dem Flash und fordere als Erstes die Stufe `DPM` an. Tatsächlich verlangte das iROM aber `bl1`,
weil der Rettungsmodus über die Tastenkombination betreten wurde. Das iROM nimmt für `bl1` nur ein
**signiertes, als USB-bootfähig markiertes BL1** an. Das normale Flash-BL1 (Kopfbyte `0x410 = 0x00`)
wird mit `bl1 header fail` abgelehnt; ein bloßes Umklappen dieses Bytes bricht die RSA-Signatur und
führt zu `irom_booting_failure`. Eigenbau reichte hier also nicht.

## Die Lösung: pixel-eub mit passendem Profil

Die Rettung gelang mit **[pixel-eub](https://github.com/hurmichov/pixel-eub)** (Projekt von
hurmichov; verwandt mit [tensor-usbdl](https://github.com/JoshuaDoes/tensor-usbdl) und
[pixel-restore](https://github.com/hack-different/pixel-restore)). Dessen GS101-Paket enthält ein
**speziell präpariertes, signiert akzeptiertes USB-BL1** (`bl1_recovery.bin`, Kopfbyte `0x410 = 0x01`
plus weitere Patches) und ein C-Programm, das über libusb die vollständige Bootkette schickt:

```
BL1+USBStub → DPM → EPBL → BL2 → ABL → TZSW → LDFW → GSA → Fastboot
```

Das Programm **flasht nichts** – es lädt die Stufen nur in den Arbeitsspeicher und bringt das Gerät
nach Fastboot. (Vor dem Ausführen wurde der C-Quelltext gelesen und bestätigt, dass er außer
`fastboot devices` keinen Schreib- oder Systemzugriff ausführt.)

### Der entscheidende Punkt: Anti-Rollback

Viele öffentliche Rettungsversuche an GS101 scheitern an `bl1 header fail`, weil das Recovery-BL1
aus den verbreiteten Paketen älter ist als der Anti-Rollback-Stand (ARB) des Geräts. **Das iROM
lehnt ein BL1 unterhalb seines ARB-Fuse-Standes ab.**

Hier passte es: Das `oriole`-Profil des Pakets trug in seiner `metadata.json` **genau den
Bootloader-Stand des Geräts** (`bootloader_version: slider-17.0-…`, passende `ap_ar_ns`/`ap_ar_s`).
Dadurch wurde das Recovery-BL1 angenommen – der sonst häufigste Stolperstein entfiel. **Lektion:
das Recovery-Paket muss zum Firmware-/Bootloader-Stand des konkreten Geräts passen, nicht nur zum
Modell.**

## Die Linux-USB-Hürde (und der Fix)

Nach dem Senden von `BL1+USBStub` folgt ein USB-Steuertransfer, der das Gerät in den USB-Boot-Handler
umschaltet. Dieser Transfer **soll** mit `LIBUSB_ERROR_PIPE (-9)` abbrechen – das ist der Erfolgsfall.
Auf diesem Laptop kam er aber meist als `LIBUSB_ERROR_TIMEOUT (-7)` (gelegentlich `-1 / IO`) zurück,
und die Rettung drehte sich im Kreis. Genau an dieser Stelle hängen auch mehrere offene
Fehlerberichte der Projekte; ein Nutzer kam nur unter Windows weiter.

Der erste Lauf direkt nach Programmstart gelang (er kam bis zur großen TZSW-Stufe), danach
verschlechterte sich der Zustand des USB-Controllers durch die vielen schnellen Reconnects. **Zwei
Eingriffe am Host lösten das Problem zuverlässig – ohne anderen Rechner:**

1. **Den xHCI-Controller komplett neu binden** (hier der PCI-Pfad des internen Controllers):
   ```sh
   sudo sh -c 'echo -n 0000:00:14.0 > /sys/bus/pci/drivers/xhci_hcd/unbind; \
               sleep 3; \
               echo -n 0000:00:14.0 > /sys/bus/pci/drivers/xhci_hcd/bind'
   ```
   Interne USB-Geräte (Touchscreen, Kamera usw.) sind dabei ein, zwei Sekunden weg und kommen von
   selbst zurück. Danach klappte das Handshake sofort (`-9`).

2. **USB-Autosuspend abschalten – und zwar NACH dem Reset**, denn das Neubinden setzt
   `power/control` wieder auf `auto`:
   ```sh
   sudo sh -c 'for d in /sys/bus/usb/devices/*/power/control; do echo on > $d; done'
   ```
   Ohne diesen Schritt brachen die großen Stufen (ABL-Body ~1,9 MB, TZSW ~4,9 MB, LDFW ~4 MB) mitten
   im Transfer mit `LIBUSB_ERROR_NO_DEVICE` ab – der Port schlief während der langen Übertragung ein.

Mit beidem liefen alle Stufen durch, und das Gerät meldete `FASTBOOT MODE ONLINE (18d1:4ee0)`.

Praktische Hinweise, die halfen:
- Beim Tasten-Zyklus **Power + Lauter + Leiser durchgehend halten**, bis die großen Stufen durch sind
  (zusammen ~15–20 s ununterbrochene Verbindung); zu frühes Loslassen trennt das Gerät.
- Kabel und Gerät während der Übertragung ruhig liegen lassen; ein stabiler, direkter Port hilft.
- Windows zeigt das `-7`-Problem offenbar nicht – ein zuverlässiger Plan B, falls der Host-Reset
  nicht greift.

## Abschluss

In Fastboot war der Rest einfach und zerstörungsfrei:

```sh
fastboot getvar current-slot      # b, aber retry 0 / successful no  → der kaputte Zustand
fastboot --set-active=b           # setzt Slot B wieder startbar (retry_count 3)
fastboot reboot
```

Nach dem Neustart kam die PIN-Abfrage der verschlüsselten Wurzel, das System fuhr vollständig hoch,
und der Dienst zum Markieren des Slots setzte `successful` wieder (`flags 4 → 6`). Damit sind die
Merker dauerhaft repariert. **Kernel wie zuvor, verschlüsselte Wurzel entsperrt, keine Daten
verloren.**

## Lehren

1. **`fastboot_ok` nicht vergessen.** Wer `devinfo`-Merker für automatische Fastboot-Tests
   umschreibt, muss beim aktiven Slot das Bit `fastboot_ok` setzen – sonst gibt es keinen Rückweg in
   Fastboot, nur den Boot-ROM-USB-Modus. Besser: nur **einen** Slot manipulieren und den anderen
   startbar lassen.
2. **„Pixel ROM Recovery" ist kein Hardware-Tod.** `18d1:4f00` heißt nur, dass die nächste
   Bootstufe über USB kommen muss. Mit dem richtigen signierten BL1 ist das Gerät zerstörungsfrei
   erreichbar.
3. **Recovery-Profil muss zum ARB-Stand passen.** Der häufigste GS101-Fehlschlag (`bl1 header fail`)
   kommt von einem zu alten Recovery-BL1.
4. **Der `-7`-Handshake-Fehler ist ein Host-Problem**, kein Geräteproblem: xHCI neu binden,
   danach Autosuspend aus – oder einen anderen Rechner nehmen.
5. **Zerstörungsfreier Weg zuerst.** Der ganze Vorgang bringt das Gerät nur bis Fastboot; erst dort
   genügt ein `set_active`. Kein Flashen, kein `erase`, kein Datenverlust nötig.

## Dank

An die Autoren von pixel-eub, tensor-usbdl und pixel-restore, deren Reverse-Engineering des
GS101-Boot-ROM diese Rettung überhaupt möglich gemacht hat.

---

*Dieser Bericht beschreibt die Rettung eines eigenen, mit entsperrtem Bootloader betriebenen Geräts.
Er nennt bewusst keine gerätegebundenen Geheimnisse (Seriennummer, Chip-ID, Entsperr-PIN). Das
Recovery-BL1 und die Google-Bootstufen selbst sind nicht Teil dieses Repositories.*
