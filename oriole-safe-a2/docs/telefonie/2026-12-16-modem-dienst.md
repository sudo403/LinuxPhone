# Modem im Alltag: Dienst mit der Schnittstelle von ModemManager (M.4)

Stand 2026-12-16, Paket `modem-google-oriole` r5, Kernel r313. Das Modem startet mit dem Handy: 48 Sekunden nach dem
Einschalten ist es im Telekom-Netz und online.

## Was geht

| Funktion | Über |
|---|---|
| Netz, Empfang, Netzname in der Oberfläche | `org.freedesktop.ModemManager1` |
| Mobiles Internet (IPv4 und IPv6), Wechsel mit dem WLAN in beide Richtungen | NetworkManager, Profil „Telekom Mobilfunk“ |
| SMS empfangen und senden, Zustellbericht, mehrteilig, Emoji | „Unterhaltungen“ (Chatty) |
| Anrufe über VoLTE (IMS): Wählen, Auflegen und Ton in beide Richtungen; erstes echtes Gespräch am 2026-12-16 (46 s, Hörer und Lautsprecher) | „Anrufe“ (GNOME Calls) bzw. `mmcli` |
| Funk aus und an, Netzart (2G, 4G, beides) | Schalter „Mobile Daten“ bzw. `mmcli` |

SMS gehen auch über LTE (Test 20:52). Die frühere Vermutung „nur über 2G“ war falsch.

## Aufbau

- `oriole-modem-firmware.service`: lädt `cpif`, legt frische Kopien der Modemdaten an und startet Androids `cbd` und `rfsd`
  in der abgeschotteten Umgebung. Was das Modem in die Kopien schreibt, gilt nur bis zum nächsten Start.
- `oriole-modem.service` (`tools/modem/oriole-modem`): spricht SIT mit dem Modem und bietet die D-Bus-Schnittstelle von
  ModemManager an. Dessen eigener Dienst ist durch das Paket maskiert.
- `/etc/nftables.d/02_rmnet.nft`: sperrt alles, was über Mobilfunk von außen kommt.
- Paketquellen: `scripts/export-modem.sh`. Test ohne Handy: `MODEM_XML=… dbus-run-session -- python3
  tools/modem/test_oriole_modem.py` (nachgebildetes Modem, Gegenprobe mit `mmcli`).

## Anrufe

- **Steuerung:** `oriole-modem` baut eine zweite Datenverbindung (APN `ims`) auf und meldet das Modem darüber bei der Telekom
  für Sprache an (`tools/modem/ims.py`, nach dem GPL-Plugin von TheNoswad). Anrufe gehen nur über IMS, einen Rückfall auf 2G
  gibt es nicht. Abschalten: `"ims": false` in `/var/lib/modem/dienst.json`.
- **Ton:** Sprache läuft im AoC, nicht über Linux. `oriole-gespraech.service` (`tools/modem/gespraech.py`) stellt während eines
  Anrufs Androids Wege aus `mixer_paths.xml` ein, hält die Kanäle EP5 (Gerät 4) und EP4 (Gerät 11) offen, verhindert den Schlaf
  und stellt danach alles zurück. Hörer = oberer Verstärker mit Verstärkung 6 am Lautsprecher-DSP vorbei, Lautsprecher = nur unten.
- **Knöpfe:** `oriole-callaudio` ersetzt in der Sitzung `callaudiod` und reicht „Lautsprecher“ und „Stumm“ weiter.
- **Messung 2026-12-16:** zwei Anrufe bei der Mailbox (3311). Vom Netz 15 s Sprache um −20 dBFS, vom Mikrofon −40 bis −70 dBFS
  (`Incall Capture Stream0/1`, Geräte 20 und 21; Puffer 160 ms, mit dem kleinen Vorgabepuffer brach die Aufnahme ab).
- **Lautstärke und Aufbereitung:** seit 2026-12-17 (Paket r7) über Androids Sprachmodul im AoC, Lautstärketasten mit sieben Stufen, Lautsprecher bis zu
  8 dB lauter; mit einem Anruf noch nicht geprüft: [Beschreibung](2026-12-17-gespraechslautstaerke.md).
- **Abbruch vor dem Klingeln, Grund 178 oder 128** (drei Versuche vor dem ersten Gespräch): Das gewählte Ziel nimmt keine Anrufe an.
  Sehr wahrscheinlich also eine Ablehnung durch das Netz, kein Fehler bei uns.
  Was die Zahlen genau bedeuten, ist nicht belegt; Androids RIL (`libsitril`) reicht sie nur weiter.
- **Bildschirm am Ohr:** geht seit 2026-12-17 im Gespräch am Hörer aus, bei Freisprechen nicht (`oriole-ohr`, Paket r6): [Ablauf](../e/2026-12-15-sensoren-usf-protokoll.md#9-näherung-bildschirm-am-ohr-aus-2026-12-17-gerät-r59). Prüfen ohne Anruf: `tools/modem/ohr-probe.py`.
- **Ankommende Anrufe** gehen (Nutzer, 2026-12-17).
- **Noch nicht getestet:** Wecken aus dem Schlaf durch einen Anruf, Lautstärke am
  Hörer und Lautstärketasten, Anklopfen, Bluetooth. **Notrufe sind ungetestet, dafür nicht auf dieses Handy verlassen.**

## Wo SMS liegen

`/var/lib/modem/sms`, bis „Unterhaltungen“ sie abholt. Danach 30 Tage in `archiv/` darunter, nur für root lesbar.
Zurückholen: Datei nach `/var/lib/modem/sms` verschieben, `systemctl restart oriole-modem`.

Am 2026-12-16 ging so eine SMS in der App verloren: Eine erste Instanz von Chatty holte sie ab und wurde 20 Sekunden später
beendet. Verschwindet die App innerhalb von 60 Sekunden nach dem Abholen, bietet der Dienst die SMS jetzt erneut an.

## Abschalten

`systemctl disable --now oriole-modem oriole-modem-firmware` (Funk und Modem aus) oder `pcie_gs101.modem=0` auf der
Kernel-Zeile. Paket entfernen stellt ModemManager wieder her.

## Stolperfallen

- Fehlt in der Umgebung ein Hilfsprogramm aus toybox, scheitert `cbd` still am Replay-Archiv, und das Modem meldet „SIM not
  inserted“. Deshalb enthält das Paket alle Namen (`tools/modem/paket-toybox.txt`).
- Die Datenverbindung muss denselben APN haben wie die Anmeldung, sonst lehnt das Modem mit Grund 2253 ab.
- NetworkManager verlangt für IPv6 ein Gateway; der Dienst nennt `fe80::1`.
- „Anrufe“ (GNOME Calls) wählt erst, wenn nach `CreateCall` das Signal `CallAdded` kommt (bis r4 fehlte es: Knopf ohne Wirkung).
  Beim Start wählt die App außerdem jeden angelegten, noch nicht begonnenen Anruf nach.

- **Neues ModemManager:** `oriole-modem` liest die Schnittstelle aus dessen XML und startet nicht, wenn dort eine unbekannte Eigenschaft steht. Auf dem
  x1 ist es schon so (`IgnoredPorts`), dort scheitert deshalb `test_oriole_modem.py`. Vor einem `apk upgrade` von `modemmanager` auf dem Handy ergänzen.

## Offen

- **Anrufe:** Tests mit dem Nutzer (siehe oben), Bluetooth
- **Schlaf:** Der Dienst schaltet unwichtige Meldungen des Modems vor dem Schlaf ab, das Handy schlief danach 46 und 58
  Sekunden am Stück (geweckt vom WLAN). Verbrauch über eine Nacht mit Funk ist noch nicht gemessen.
- Push-Nachrichten im Schlaf gehen seit 2026-12-17: [Beschreibung](2026-12-17-push-mobilfunk.md).
- MMS: nicht geplant, der Dienst ist in Deutschland sehr wahrscheinlich abgeschaltet ([Untersuchung](2026-12-22-mms.md), #12 geschlossen 2026-12-22).
- SIM mit PIN, Netzwahl von Hand, 5G, Roaming: nicht umgesetzt bzw. nicht getestet.

## Anruf weckt das schlafende Handy (#2, ausgewertet 2026-12-22)

Nachträglich aus dem Journal gelesen, kein Testanruf. `scripts/anrufe-im-schlaf.py` listet jeden ankommenden Anruf und jede SMS mit der
Schlafphase davor.

| Ereignis | Tiefschlaf davor | gemeldet nach dem Aufwachen | danach |
|---|---|---|---|
| Anruf 2026-12-21 17:35, ohne Kabel | 30 s | 0,8 s | klingelt nach weiteren 0,4 s, nach 4,9 s angenommen, Ton an 0,6 s später, Gespräch 19 s, normal beendet |
| SMS über IMS 2026-12-21 08:22, WLAN aus | 702 s | 0,5 s | – |
| SMS über IMS 2026-12-21 09:40, WLAN aus | 731 s | 0,5 s | – |

- Geweckt hat bei Anruf und erster SMS das Modem (`cp2ap_wakeup`, `WAKEUP_STAT` 0x20), nicht das WLAN.
- SMS und Anruf kommen über dieselbe IMS-Verbindung. Dass auch ein Anruf nach langem Schlaf weckt, ist damit sehr wahrscheinlich, aber noch
  nicht gesehen.
- **Abgeschlossen am 2026-12-22:** Der Nutzer hält einen eigenen Test nach langem Schlaf für nicht nötig. Klingelt es doch einmal nicht, zeigt
  das Skript, ob der Anruf das Handy erreicht hat.
- Nicht messbar: die Zeit vom Anwählen bis zum Wecken, und Anrufe, die das Handy gar nicht erreichen.
