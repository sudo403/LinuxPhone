# Slot-Merker: warum das Handy am 21.12.2026 nicht mehr startete, und der Weg zurück

## Was passiert ist

Für unbeaufsichtigte Nachttests sollte jeder Absturz in Fastboot statt vor der PIN-Abfrage enden. Dafür schrieb
`scripts/slot-fastboot.sh an` (erste Fassung) die Slot-Merker in `devinfo` (Byte 48–55) um:

| | Slot a (Versuche, Merker) | Slot b (Versuche, Merker) |
|---|---|---|
| vorher | 2, `0x02` successful | 2, `0x06` active + successful |
| geschrieben (falsch) | 0, `0x00` | 0, `0x04` active |
| richtig wäre gewesen | 0, `0x00` | 0, `0x0c` active + **fastboot_ok** |

Beim Neustart um 22:07:26 verschwand das Handy vom USB und kam nicht wieder. Der Befund vom 14.10. (`logbuch.md`)
hatte `0x0c` gezeigt; das Bit `fastboot_ok` wurde beim Schreiben des Skripts übersehen.

## Was BL1 tut (gelesen in `bl1` aus `slider-17.0-15681480`, Entscheidung ab 0x1c2c)

BL1 merkt sich seine Entscheidung als Zahl:

| Zahl | Bedingung (aktiver Slot) | Folge |
|---|---|---|
| – | successful und nicht unbootable | normaler Start |
| 1 | nicht successful, aber Versuche übrig | Versuch abziehen, Start |
| 2 | keine Versuche, **fastboot_ok gesetzt**, anderer Slot nicht startbar | Start bis ABL, dort Fastboot |
| 4 | keine Versuche, anderer Slot successful (oder fastboot_ok) | Slot wechseln, Neustart |
| 5 | nichts davon | `SYSIP_DAT0` = 0xfc (Fastboot-Wunsch), Umschalten auf USB: Die nächsten Stufen müssen vom Rechner kommen |

Zweig 5 hat davor eine Abzweigung: Ist Bit 12 von 0x1000b018 (Sicherungsbereich) gesetzt, bleibt BL1 in `wfi` stehen.
Der Wert dieses Bits auf unserem Gerät ist unbekannt.

## Weg zurück

1. Kabel am Handy ab, **nur die Einschalttaste** etwa 30 s halten, Kabel an den Laptop. Mit beiden Lautstärketasten
   verlangt das ROM ein über USB startbares BL1; das gibt es für gs101 nicht öffentlich.
2. Am Laptop läuft `python3 tools/eub/eub-laden.py`. Es beantwortet die Anfragen von „Pixel ROM Recovery“
   (`18d1:4f00`, serielle Schnittstelle) mit den originalen, signierten Stufen aus dem Factory-Image. Alles landet nur
   im RAM. Erwartete erste Anfrage: `DPM` (= BL1 lief vom Speicher).
3. Fastboot erscheint → `fastboot set_active b` → `fastboot reboot` → PIN.

Stufen erzeugen: `bootloader-oriole-*.img` (FBPK v2) in Einzelteile zerlegen und nach `stock/eub/` legen (gitignoriert,
Googles Dateien). Das Programm ordnet sie nach der Kennung bei 0x400 zu.

## Protokoll (nach tensor-usbdl, pixel-eub, pixel-restore)

- Handy → Rechner, Textzeilen: `eub:req:<Kennung>:<Stufe>`, `C` = bereit, `eub:ack:…`, `<Stufe> header fail`,
  `irom_booting_failure:…`.
- Rechner → Handy: `ESC D N W`, Länge + 10 (u32 LE), Daten, `FF FF`.
- Jede Stufe hat 4096 Bytes signierten Kopf. `EPBL` und `GSA1` gehen ganz, die übrigen als Kopf und Rumpf getrennt
  (`ABL`/`ABLB`, `BL2`/`BL2B`, …). Für `DPM` liegt im Factory-Image nichts, gesendet werden 4096 Nullbytes.

## Stand

- 22:07–22:16: Handy meldet sich nicht am USB, auch nicht nach drei PD-Resets vom Laptop aus. Der Laptop liefert 5 V,
  ein PD-Vertrag kommt nicht mehr zustande, es läuft dort also keine Ladelogik.
- `eub-laden.py` ist nur gegen ein nachgestelltes ROM geprüft, **nicht am Gerät**.

Quellen: <https://github.com/JoshuaDoes/tensor-usbdl>, <https://github.com/hurmichov/pixel-eub>,
<https://github.com/hack-different/pixel-restore>.

## Gerettet (2026-12-22 00:10)

Der Weg mit `tools/eub/eub-laden.py` (DPM-Einstieg) griff NICHT: Mit Power+beide Lautstärketasten
zwingt das Boot-ROM (iROM) selbst den EUB-Modus und verlangt **BL1** über USB (nicht DPM). Das iROM
nimmt nur ein USB-bootfähiges, signiertes BL1 an; unser Factory-BL1 (0x410=0x00) lehnt es ab.

Gerettet mit **pixel-eub v1.0.1** (hurmichov), Pack `pixel6_gs101_unbrick.zip`:
- oriole-Profil `metadata.json`: `bootloader_version: slider-17.0-15681480` = **exakt unser Stand**
  (ARB `ap_ar_ns:6 ap_ar_s:3`) → kein `bl1 header fail` (daran scheitern Geräte mit neuerer Firmware
  als der Pack). Das `bl1_recovery.bin` (0x410=0x01, zusätzlich gepatcht, eigener Hash
  `cc17255d…`) übersteht die iROM-Prüfung; das `partitions/bl1.img` ist bitgleich unserem Factory-BL1.
- Das C-Programm `gs101_assets/gs101_usb_revive.c` (gcc + libusb-1.0) sendet BL1+USBStub → DPM → EPBL
  → BL2/ABL/TZSW/LDFW/GSA → **Fastboot**. Es **flasht nichts** (einziger `system()`-Aufruf:
  `fastboot devices`). Gesichert: `stock/eub-recovery/` (Programm, Quelle, oriole-Profil).
- **In Fastboot:** `fastboot --set-active=b` (retry→3), `fastboot reboot`, PIN eingeben. Nach dem Boot
  setzt `oriole-mark-boot-successful` Slot b `flags 4 → 6`. r330, Wurzel entschlüsselt, Akku 94 %.

### Linux-USB-Falle beim eub-Senden (x1)
Nach `BL1+USBStub` scheiterte das USB-init-Handshake wiederholt mit `-7 LIBUSB_ERROR_TIMEOUT`
(einmal `-1 IO`) statt des erwarteten `-9 PIPE`; der erste Lauf nach Programmstart klappte, danach
degradierte der xHCI-Port durch die vielen schnellen Reconnects. **Fix ohne anderen Rechner:**
`sudo sh -c 'echo -n 0000:00:14.0 > /sys/bus/pci/drivers/xhci_hcd/unbind; sleep 3; echo -n …/bind'`
(kompletter Controller-Reset), **danach** USB-Autosuspend aus
(`for d in /sys/bus/usb/devices/*/power/control; do echo on > $d; done`) — der Reset setzt
`power/control` auf `auto` zurück, ohne „aus" brechen die großen Stufen (ABLB/TZSW) mit
`NO_DEVICE` ab. Mit beidem lief das Handshake (`-9`) und alle 11 Stufen durch. Windows soll das
`-7`-Problem gar nicht haben (Erfahrungsberichte).
