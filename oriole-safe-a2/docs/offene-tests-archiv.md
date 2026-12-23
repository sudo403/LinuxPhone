# Archiv: offene Tests bis 2026-12-17

> Alte Fassung, wird nicht mehr gepflegt. Gültig ist [offene-tests.md](offene-tests.md).

Stand 2026-12-15 (Überblick: [README](../README.md)). Erledigte Punkte abhaken (`[x]`) und das Ergebnis mit Datum dahinterschreiben; Geräteversuche zusätzlich ins `logbuch.md`.
Befehle auf dem Handy: per SSH (`ssh user@172.16.42.1`) oder im Phosh-Terminal; `sudo` fragt die Geräte-PIN.

## Schlafstrom S.2.3 / Touch (Kernel r266, Gerät r34 – deep ist Vorgabe) – Stand 2026-11-25 12:55

- [ ] **Touch nach Display aus/an** – Power-Taste aus, ~20 s warten, Power-Taste an, entsperren, tippen und wischen.
  - Erwartet: Touch reagiert sofort; `journalctl -k | grep -E "Sense (ON|OFF)"` zeigt je Display-Wechsel eine Zeile, keine Zeile „SPI transfer failed“.
- [ ] **Touch nach deep** – `sudo /var/tmp/hsi0-strom.sh 300 deep-aus` (Kabel bleibt dran, Lader wird kurz ausgeschaltet), danach Display an, tippen.
  - Erwartet: Touch reagiert; `sudo python3 /var/tmp/peric-teiler.py | grep ABWEICHUNG` gibt nichts aus.
- [x] **Wecken per Power-Taste aus deep** – im Alltag bestätigt (Wochenende 2026-11-28/30, r278 + Gerät r38): 4 Tastendrücke aus deep, jedes Mal `WAKEUP_STAT 0x10` (EINT/PMIC) und „Power key pressed short“, Display an. (deep ist seit Gerät r34 Vorgabe; Taste ist als Weckquelle belegt scharfgeschaltet, Druck noch ungeprüft) – Kabel ab, Display aus, ~2 min warten (der Einschlafdienst schläft ab Gerät r38 nach etwa 5–10 s ein), dann die Power-Taste kurz drücken.
  - Erwartet: Display geht an, `journalctl -k | grep "gs101-sleep: aufgewacht"` zeigt einen WAKEUP_STAT ≠ 0x10 (nicht RTC). Kommt das Handy nicht: Kabel anstecken (USB-Wecken steht in der Weckmaske, ungeprüft) bzw. Power ~30 s halten; dann deep abschalten mit `printf '[Sleep]\nMemorySleepMode=s2idle\n' | sudo tee /etc/systemd/sleep.conf.d/99-s2idle.conf` und Bescheid geben.
- [x] **SysMMU-Übersetzung ansehen (5e.3 Schritt 8, Kernel r293 geflasht)** – Claude startet das Abbild `stock/haupt-r293-ue/` im RAM (`samsung_iommu.durchlass=0`). Dann normal bedienen: Entsperren, Scrollen, mehrere Apps öffnen/schließen, ein Video, Display aus/an. Erwartet: Bild wie bisher, keine Streifen/Standbilder; danach `journalctl -k | grep -c swiotlb` = 0. Bestanden → Gerätepaket r45 (enthält `durchlass=0` und neue `oriole-testboot`) installieren, vendor_boot flashen.
- [x] **90 Hz ansehen (5e.1, Kernel r296 nur RAM)** – Claude startet r296 im RAM und stellt phoc auf `mode = 1080x2400@90Hz`. Scrollen wirkt flüssiger? Flackern oder Helligkeitssprung beim Wechsel 90 ↔ 60 Hz (passiert 1,5 s nach dem letzten Bild), hell und bei niedrigster Helligkeit? Danach Entscheidung: 90 Hz als Vorgabe (Strom bei Dauerbewegung +10…25 mA, bei stehendem Bild ±0). – Erledigt 2026-12-14 08:50: „Alles passt, flüssiger, ohne Fehler“; Vorgabe ab r296/Gerät r46.
- [ ] **Benachrichtigungen bei kurzer Wachzeit (Gerät r38)** – Der Einschlafdienst schläft jetzt 2–8 s nach einem Hintergrund-Wecken wieder ein (vorher fest 20 s), sobald nichts mehr rechnet oder funkt. Im Alltag ohne Kabel prüfen: Kommen Nachrichten (Chatty/Matrix, ntfy o. ä.) bei ausgeschaltetem Display weiter an und wird die Benachrichtigung angezeigt bzw. vibriert es? (Ab Gerät r41 rechnet `scripts/schlafbilanz.sh` danach den Verbrauch des Tages aus dem Journal; dafür nur das Handy einen Tag ohne Kabel nutzen.)
- [x] **Anzeige-Hibernation ansehen (Kernel ab r281)** – erledigt 2026-12-13, „sieht gut aus“, Vorgabe ab Gerät r43. – Display an, dann per SSH `echo 1 | sudo tee /sys/module/gs101_drm/parameters/hibernation`. Danach normal bedienen: Bleibt das Bild bei Stillstand ruhig (kein Flackern, keine Streifen)? Reagiert Touch sofort? Helligkeit ändern, scrollen, ein Video abspielen. Display aus/an. Am Ende `echo 0 | sudo tee …/hibernation`. Im RAM-Test liefen 100 Ein-/Austritte ohne Fehler, angesehen hat das Bild aber noch niemand. **Lohnt sich:** unter Kernel r284 bei Display an 143–151 mA mit gegen 162–214 mA ohne Hibernation (Android ≈ 137 mA) – nach bestandener Sichtprüfung wird sie Vorgabe.
  - Erwartet: wie bisher. `journalctl -u oriole-einschlafen | tail` zeigt „aufgewacht“ und wenige Sekunden später „schlafe ein (… Kern höchstens … %, WLAN-Pakete …)“. Fehlt etwas: in `/etc/oriole-s2idle.conf` `SCHLAF_NACH_WECKEN=20` setzen (wirkt sofort) und Bescheid geben.
- [ ] **rmmod bcmdhd4389 + deep** (Fix seit r259) – `sudo rmmod bcmdhd4389; sudo /var/tmp/hsi0-strom.sh 300 deep-aus`, danach `sudo modprobe bcmdhd4389`.
  - Erwartet: Handy kommt nach 300 s von selbst zurück (früher hing es, Power ~30 s nötig). Kommt es nicht: Power ~30 s halten, danach Bescheid geben.
  - Kommt es zurück, gleich danach einmal länger für den **Vergleich mit Android** (Googles `power_profile.xml`: `cpu.suspend` 10 mA ohne Funk): `sudo rmmod bcmdhd4389; sudo /var/tmp/hsi0-strom.sh 1800 deep-aus; sudo modprobe bcmdhd4389`, Zeile aus `/var/tmp/hsi0-strom.log` notieren (mit WLAN verbunden sind es 15–17 mA).
- [x] (2026-12-16: entfallen, siehe Abschnitt „Laden“) **BC1.2 E0**
- [x] (2026-12-17: der Nutzer bestätigt, dass GPS funktioniert) **Draußen-Test** – freier Himmel, WLAN aus, Kabel ab.
  1. Karten-App öffnen, Zeit bis zur Position stoppen.
  2. App schließen, ~1 min warten.
  - Erwartet: Position nach ≲ 30 s mit kleinem Genauigkeitskreis; danach läuft nichts mehr (`systemctl is-active gnss-oriole.service` → `inactive`).
- [ ] **Zeitvergleich mit/ohne SUPL** – bei gutem Empfang (draußen), WLAN **an**, Handy liegt still.
  1. Je Lauf vorher `sudo rm /var/lib/gnss-oriole/letzte-position` (Kaltstart mit nur LTO bzw. SUPL).
  2. Mit SUPL: `sudo python3 /var/tmp/gnss-zaehl.py 180` → „erster Fix nach … s“ notieren.
  3. Ohne SUPL: `sudo mkdir -p /run/systemd/system/gnss-oriole.service.d && printf '[Service]\nEnvironment=GNSS_SUPL=aus\n' | sudo tee /run/systemd/system/gnss-oriole.service.d/supl.conf && sudo systemctl daemon-reload`, dann wie 2.; danach `sudo rm -r /run/systemd/system/gnss-oriole.service.d && sudo systemctl daemon-reload`.
  4. 2–3 Runden abwechselnd (Empfang schwankt mit der Zeit).
  - Erwartet: mit SUPL schnellerer erster Fix. (`gnss-zaehl.py` liegt in `scripts/`, nach einem Neustart neu nach `/var/tmp/` kopieren.)
- [ ] **GeoClue-Hänger beim Start** – bei Gelegenheit beobachten: Karten-App findet keine Position und `systemctl status geoclue` steht auf „activating“. Dann sofort Backtrace ziehen: `sudo gdb -q -p $(systemctl show -p MainPID --value geoclue) -batch -ex "thread apply all bt" > /var/tmp/geoclue-bt.txt` (gdb ist installiert). Bisher 2× am 2026-10-15, nicht reproduzierbar.

## WLAN (C.2, Task 7 aus dem Plan)

- [ ] **Touch nach r255/r256 (2026-11-24)** – kurz bedienen (Wischen, Tippen, nach einem Aufwachen); bei `fts spi1.0: SPI transfer failed` im Journal nicht neu starten, sondern Bescheid geben (Daten laut `docs/suspend/2026-11-24-touch-spi-quellenanalyse.md` sichern).
- [ ] **WLAN-Modul entladen + deep (r254, 2026-11-24)** – nur am Handy: `sudo rmmod bcmdhd4389`, dann `sudo systemd-run /var/tmp/hsi0-strom.sh 300 deep-aus`. Erwartet: nach ~6 min wieder per USB da (`/var/tmp/hsi0-strom.log`), danach `sudo modprobe bcmdhd4389`. Hängt es (kein USB nach 10 min): Power ~30 s, Bescheid geben.
- [ ] **PCIe-L1ss und Leerlauf-Abschaltung des WLAN-Busses im Alltag (r253, Gerät r32, geflasht 2026-11-24; fühlt sich WLAN träger an, bricht etwas ab?)** – WLAN über einen Tag nutzen (Streaming, Downloads, Schlaf, Wecken per ntfy). Erwartet: bleibt verbunden; `dmesg | grep -ciE "PCIE Link down|Invalid cfg"` = 0. Bei Problemen: `echo 0 | sudo tee /sys/module/pcie_gs101/parameters/l1ss`, dann `rmmod bcmdhd4389; modprobe bcmdhd4389`.
- [ ] **Aus/An über Phosh** – WLAN im Schnellmenü 5× aus- und einschalten. Erwartet: verbindet jedes Mal wieder mit dem bekannten Netz, `dmesg` ohne Oops.
- [ ] **Treiber entladen/laden** – `sudo modprobe -r bcmdhd4389 && sudo modprobe bcmdhd4389`. Erwartet: `wlan0` kommt wieder, verbindet sich.
- [ ] **WPA3 und 802.1X** – mit einem WPA3-Netz bzw. einem Firmen-/Eduroam-Netz (802.1X) verbinden. Erwartet: Verbindung kommt zustande.
- [ ] **Strom** – Display aus, Kabel ab, 10 min mit verbundenem WLAN im Leerlauf vs. WLAN aus (Skript wie `scripts/gnss-strom.sh`, Phasen anpassen). Erwartet: Mehrverbrauch notieren.
- [ ] **Rückschritte** – nach WLAN-Last: Display an/aus, Bluetooth, GPS funktionieren weiter.

## Bluetooth (C.3)

- [ ] **A2DP** – Kopfhörer/Lautsprecher koppeln, Musik abspielen. Erwartet: Ton ohne Aussetzer.
- [ ] **HID** – Bluetooth-Tastatur oder -Maus koppeln. Erwartet: Eingaben kommen an.
- [ ] **BLE** – z. B. `bluetoothctl scan le` bzw. eine BLE-Uhr/-Sensor. Erwartet: Geräte werden gefunden/verbinden.
- [ ] **Strom** – Display aus, Kabel ab: Bluetooth an (ungekoppelt) vs. `bluetoothctl power off`. Bekannt: `power off` lässt BT_REG_ON an – Mehrverbrauch notieren.

## Suspend (S.1, s2idle) – Stand 2026-10-17

- [ ] **Echter Kaltstart für die PMIC-Signalwahl (PCTRLSEL, Wachstrom)** – Kabel abziehen, Handy ausschalten (Power lang → Ausschalten), ein paar Sekunden warten, wieder einschalten. Danach liest Claude `dmesg | grep PCTRLSEL` (Kernel ab r273): die Werte des PMIC vor dem ersten Schreiben. Gegenprobe, ob die IO-Schienen L3M/L4M (~180 mW) ab Werk an einem anderen Signal hängen als im Port. Seit 30.11. weniger wahrscheinlich (im SICD fällt weder PWREN noch AP_ACTIVE_N ab), aber mit einem Handgriff zu klären.
- [x] (2026-12-17: Ladeanzeige wie Android, Kernel r315) **Ausschalten am Kabel** – nach `systemctl poweroff` mit eingestecktem USB-Kabel ging das Handy aus und startete ~30 s später **von selbst** wieder (vermutlich Lademodus des Bootloaders, den postmarketOS nicht kennt). Prüfen: ohne Kabel ausschalten → bleibt aus? Mit Kabel ohne vorherigen Schlaf → auch Selbststart?
- [ ] **Unklarer Weckgrund** – Test S5 (2026-10-17 08:26) wachte ohne RTC/Taste auf; Kandidat Bluetooth `host_wake`. Bei Gelegenheit mit `s1-test.sh` (IRQ-Differenz im Log) beobachten.
- [x] **UFS beim Aufwachen** (✅ 2026-11-10: Ursache `spm_lvl` 3 statt 5 wie Android, behoben in Kernel r167, 6 Suspends ohne Fehler) – bei jedem Aufwachen `hibern8 exit failed` + Host-Reset.
- [ ] **Kernel r167 im Alltag** (S.3, geflasht 2026-11-10 16:27, normaler Start ok) – Kamera in Snapshot (alle drei, mehrfach öffnen/schließen), Suspend über Nacht.
- [ ] **Kernel r176 + Gerät r24 ohne `pd_keep`** (S.3, geflasht 2026-11-11 11:28; 97 Schlafzyklen im RAM + 8 geflasht ohne Hänger) – im Alltag: Schlaf über Nacht, Aufwecken per Taste, Kamera nach dem Aufwachen. Notschalter bei Hängern: `gs101_drm.pd_keep=1`.
- [x] **Meldungen beim Aufwachen** (✅ 2026-11-11: Ursachen geklärt, behoben in Kernel r179 – Patches 0087/0088, 12/12 Schlafzyklen im RAM) – `exynos-ufshc: dme-set: attr-id 0x4021 val 0x1 failed` und `pcieh … Unable to change power state from D3hot to D0` bei jedem Aufwachen.
- [ ] **Kamera-Reset bei Display aus:** behoben in Kernel r191 (CAM-Stufe über ACPM, im RAM 92 von 92 bei Display aus ohne `pd_keep`; `docs/kamera/2026-11-12-kamera-reset-cam-dvfs.md`). r191 geflasht 2026-11-12 16:29 (danach 20 von 20). Offen: Ton auf r191, Kamera in Snapshot im Alltag, auch direkt nach dem Aufwecken.
- [ ] **Speichertakt-Regler `gs101-mif` (Kernel r190, geflasht 2026-11-12)** – Alltagstest: Akku über einen Tag gegen r180, Hörprobe Ton, Flüssigkeit der Oberfläche; bei Auffälligkeiten `echo 0 > /sys/module/gs101_mif/parameters/cpu`.
- [ ] **S.2.3 „deep“ (Kernel r188, nur RAM)** – Reset bei `cam -c 3` nach einem deep-Versuch auf r192 weg (2026-11-12, war der CAM-DVFS-Fehler); GPU nach echtem deep auf r195 behoben (G3D-Domäne wie Android, nur RAM); offen: r196 glmark2/Durchsatz/Ruhestrom/Ton, r196 geflasht 2026-11-12 20:57; PCIe0-Regler nach deep ab r196 wieder aus; deep-Schleife 5/5 (r196); Strom im deep neu messen; Reststrom 126 mA (MIF schaltet nie ab: der AoC hält es, ohne AoC setzt deep sofort zurück – `docs/suspend/2026-11-11-s2-3-naechste-schritte.md` Punkt 2); Wecken per WLAN-Daten aus deep geht (r196, 3 von 3, `WAKEUP_STAT 0x20`); offen: Wecken per Power-Taste aus dem deep; Bluetooth, GPS, Audio, Kamera nach echtem deep; Messung ohne USB-Kabel; `panfrost gpu sched timeout` nach dem Aufwachen.
- [ ] **Kernel r179/r180 im Alltag** (S.3, r179 geflasht 2026-11-11 12:52, r180 13:45, 12 Schlafzyklen im RAM + 8 geflasht ohne die Aufwach-Meldungen) – Schlaf über Nacht, **Wecken durch WLAN-Daten** (ntfy-Nachricht im Schlaf, erwartet Aufwachen in 1–2 s), WLAN nach dem Aufwachen verbunden.
- [x] **Root-Port-Meldungen beim Aufwachen** (✅ 2026-11-11 per Code-Vergleich: Android-gleich, keine Änderung) – `pcieport 0000:00:00.0: Unable to change power state from D3cold to D0` je Aufwachen, einmal je Start `D0 to D3hot` und die Warnung `State of device not saved by dhdpcie_pci_suspend`. Samsung isoliert den PHY beim Link-Aus und liefert für den Root-Port dann ebenfalls ~0; bcmdhd setzt `state_saved` selbst zurück.
- [ ] **GPS aktiv beim Einschlafen** (Plan Review-Punkt 3) – Karten-App mit GPS offen lassen, Display aus, Kabel ab, 15 min warten (Schlaf), Power. Erwartet: kein Hänger, GPS liefert danach wieder Positionen.
- [x] **Aufwachen per USB-Kabel** (✅ 2026-10-18: Einstecken weckte nach 10 min Schlaf) (Plan Review-Punkt 4) – im Schlaf (Akkubetrieb) Kabel einstecken. Erwartet: Handy wacht auf (sonst: Ladegerät/tcpm ist keine Weckquelle).

## Suspend im Alltag (S.1b/S.1c, WLAN im Schlaf, dunkles Aufwachen) – Stand 2026-10-17 abends
- [x] **Nachttest mit `oriole-einschlafen`** (✅ 2026-10-19, aber **ohne WLAN** – WLAN blieb aus: 13 h 37 min, 95 → 36 %, Ø 166 mA, 98,4 % Schlaf, 30 Zyklen ohne Fehler, Weckung alle 2 % durch den Akku-Gauge; `docs/suspend/2026-10-17-s2-messungen.md`) (ab 2026-10-18 mit S.2.2: Kernel r78 + Gerät r21 geflasht, CPD/SICD im Schlaf; Logger `scripts/akku-nacht.sh` → `/var/tmp/akku-nacht.log` läuft seit 18:20, nach einem Neustart neu starten: `sudo systemd-run --unit=akku-nacht /var/tmp/akku-nacht.sh`) – **WLAN vorher im Schnellmenü einschalten** (war seit 17:58 aus), Kabel ab, Display per Power aus; erwartet: nach ~60 s Schlaf, Hintergrund-Wecken (WLAN) bleibt dunkel und schläft nach ~20 s wieder ein, Power weckt mit Display an. Messen: Prozent/Stunde (Ziel: Schlaf ~159 mA statt 202), Schlafanteil (`/sys/power/suspend_stats/success`, Journal `oriole-einschlafen`), CPD/SICD-Zähler im Log.
- [ ] **Nachttest mit WLAN an** – wie oben, aber WLAN vorher im Schnellmenü einschalten (verbunden). Logger nach jedem Neustart neu starten: `sudo systemd-run --unit=akku-nacht /var/tmp/akku-nacht.sh`. Vergleich mit der Nacht ohne WLAN (Ø 166 mA, 4,3 %/h): wie oft weckt WLAN, wie viel kostet es?
- [ ] **Benachrichtigung im Schlaf** – Chat/ntfy-Nachricht bei Display aus: kommt sie an, geht das Display dafür an (nur bei Dringlichkeit „critical“, Phosh `wakeup-screen-urgency`)?
- [ ] **Medien/SSH halten wach** – Musik bei Display aus läuft weiter (Sperre über gnome-session?), offene SSH-Sitzung verhindert den Schlaf (logind-Sperre „Active PAM session“).
- [ ] **Nachtlicht mit automatischem Zeitplan** – einschalten; erwartet: GeoClue-Client kommt wieder (gsd-Fork), ausschalten → Client weg.
- [ ] **WLAN nach AP-Ausfall** (Gerät r20, `autoconnect-retries=0`) – WLAN kurz weg (AP aus/Abstand), danach verbindet NM von selbst wieder.
- [ ] **Notschalter** – `GSD_POWER_RESUME_UNBLANK=1` (gsd-Umgebung) → Display geht nach dem Aufwachen wieder an; `systemctl mask --now oriole-einschlafen.service` → nur noch 15-min-Leerlauf.

## Vibration (E.1, Kernel r82 + Gerät r23) – Stand 2026-10-19
- [ ] **Vibration im Alltag** – Anruf/Wecker/Benachrichtigung in Phosh (z. B. Uhr-App: Wecker in 1 min), Bildschirmtastatur mit Tasten-Haptik (falls im Profil „full“ aktiv). Erwartet: vibriert spürbar, aber nicht zu laut (−10 dB).
- [ ] **Vibration nach langem Schlaf** – nach einer Nacht mit `oriole-einschlafen`: `fbcli -E message-new-instant` (Sitzung) vibriert noch, keine `cs40l2x`-Fehler in `dmesg`.
- [ ] **Stärke passend?** – falls zu schwach/stark: zur Laufzeit `echo <n> | sudo tee /sys/class/leds/vibrator/device/dig_scale` (0 = voll, 48 = −6 dB, 80 = −10 dB, 112 = −14 dB), dauerhaft in `71-oriole-haptik.rules` (Gerätepaket).

## Kamera K.1 (IMX355-Frontsensor, Kernel r113) – Stand 2026-10-20

- [x] **Nach dem Flashen von r113: normaler Neustart** – 2026-10-20 08:48: ok (kein `nfc: disabling`, slg51000/imx355 gebunden, nur `plymouth-start` failed). – `sudo dmesg | grep -iE "slg51000|imx355|nfc"` → erwartet: keine `-110`/`-6`, kein `nfc: disabling`; `ls -l /sys/bus/i2c/devices/0-001a/driver` zeigt `imx355`.
- [ ] **Nach Suspend (s2idle)** – einmal schlafen lassen, aufwecken, dann `echo 0-001a | sudo tee /sys/bus/i2c/drivers/imx355/unbind; echo 0-001a | sudo tee /sys/bus/i2c/drivers/imx355/bind` → erwartet: bindet ohne Fehler (SLG51000 nach dem Schlaf noch ansprechbar).
- [ ] **NFC-Schiene dauerhaft an** – Strom mit Display aus kurz vergleichen (`ldo31m` ist jetzt immer an; unter Android ebenso).

## Telefonie (Kernel r313) – Stand 2026-12-16

- [x] 2026-12-16 **Gespräch führen** (Paket r5; geht, Lautsprecher zu leise): mit „Anrufe“ eine bekannte Nummer wählen. Hört ihr euch beide? Lautstärke am Ohr angenehm? Dann Lautsprecher und Stumm ausprobieren.
- [ ] **Bildschirm am Ohr im echten Gespräch (Gerät r59):** geht er am Ohr aus und danach wieder an, auch nach dem Auflegen durch die Gegenseite? (2026-12-17 mit vorgetäuschtem Gespräch: 7 von 7.)
- [x] (2026-12-17: ankommende Anrufe gehen, Nutzer) **Angerufen werden**
- [ ] **Anruf bei schlafendem Handy** (Display seit einigen Minuten aus, kein Kabel). Klingelt es, lässt es sich annehmen, geht der Ton?
- [ ] **Keine Notrufe zum Testen wählen.** Notrufe sind ungetestet.
- [x] (2026-12-16) **eSIM geladen** (Telekom).
- [x] (2026-12-16) **eSIM und Funk eingeschaltet** – angemeldet über LTE.
- [x] (2026-12-16) **SMS-Test** – gesendet, empfangen, Zustellbericht.
- [ ] **SMS von einem anderen Handy** an die eigene Nummer schicken: erscheint sie in „Unterhaltungen“ mit Hinweis?
- [ ] **Unterwegs ohne WLAN:** mobiles Internet, Wechsel zurück zu Hause.
- [ ] **Eine Nacht mit Funk an** (Modem r9), ohne Kabel: Akkuverbrauch, am besten ohne WLAN.
- [ ] **Klingeln stumm (Modem r9):** anrufen lassen, beim Klingeln eine Lautstärketaste drücken. Erwartet: Ton aus, Anruf läuft weiter; nächster Anruf klingelt wieder.
- [ ] **Nachricht unterwegs ohne WLAN** bei dunklem Display. Erwartet: kommt in wenigen Sekunden an.
- [ ] **Alltag mit r313:** WLAN, Schlaf und Akku wie bisher? Das Modem ist dabei aus.

## USB-C-Geräte und Lademodus (Kernel r315, Gerät r63) – Stand 2026-12-17

- [ ] **USB-C-Kopfhörer oder Adapter** anstecken, Musik abspielen. Erwartet: Ton im Kopfhörer. Rein analoge Adapter gehen am Pixel 6 nicht.
- [ ] **USB-Stick oder Tastatur** (mit Adapter) anstecken. Erwartet: wird erkannt; abziehen, danach lädt das Handy normal.
- [ ] **Ausschalten am Kabel:** Akkusymbol mit Prozent, sauber ohne Überlagerung; nach 12 s dunkel; Einschalttaste kurz = an/aus, 2 s halten = Start.
- [ ] **Ausgeschaltet ans Netzteil stecken:** dieselbe Anzeige. Kabel ab: nach 10 s ganz aus.

## Laden (Kernel r307) – Stand 2026-12-16
Je Netzteil etwa 1 Minute stecken lassen, dazwischen 10 Sekunden abziehen. Auswertung danach im Kernelprotokoll (Zeilen „Laden:“ und „BC1.2:“) oder mit `scripts/lade-mitschnitt.py`.
- [ ] **Altes USB-A-Netzteil mit USB-A-auf-C-Kabel** – erwartet: lädt, nach 3 s bis 1500 mA (bis r303 gar nicht).
- [ ] **Rechner mit USB-A-auf-C-Kabel** – erwartet: lädt mit bis zu 500 mA, an USB 3 bis 900 mA.
- [ ] **USB-C-Netzteil mit Power Delivery** – erwartet: 9 V, bis 2200 mA.
- [ ] **Powerbank oder Auto**, falls zur Hand.
- [ ] **Voller Lade- und Entladezyklus im Alltag** – Ladestand läuft ohne Sprünge bis „voll“ und wieder herunter.

## Sensoren am AoC (E.4) – Stand 2026-12-16 (Gerät r55)
- [x] (2026-12-16: alle vier Lagen richtig, vom Nutzer bestätigt; Phosh nicht geprüft) **Bildschirmdrehung** – Plasma Mobile, entsperrt, automatische Drehung in den Schnelleinstellungen an. Handy aufrecht halten, dann links quer, aufrecht, rechts quer, kopfüber, je etwa 3 Sekunden.
  - Erwartet: Das Bild dreht jedes Mal richtig herum mit, Touch trifft weiter. Dasselbe am Anmeldebildschirm und unter Phosh, falls benutzt.
- [x] (2026-12-16: dunkler nach 4 s, heller nach 2–3 s, „passt“; Helligkeitsregler und Sonne draußen nicht geprüft) **Automatische Helligkeit (Gerät r56)** – Plasma Mobile, entsperrt. Lichtsensor oben am Display etwa 10 Sekunden zuhalten, loslassen, dann mit einer Lampe anleuchten. Danach den Helligkeitsregler verstellen.
  - Erwartet: zugehalten wird es nach etwa 4 s dunkler, angeleuchtet nach etwa 2 s heller, ohne Flackern. Der verstellte Wert bleibt. Draußen in der Sonne: volle Helligkeit, aber kein Sonnenmodus.
- [ ] **Sonnenmodus (Kernel r307, Gerät r57)** – draußen in praller Sonne, automatische Helligkeit an. Erwartet: deutlich heller als bisher, nach spätestens 5 Minuten zurück auf normal.
- [ ] **Nacht ohne Kabel** mit geladenen Sensoren – Schlafstrom wie vorher (`scripts/schlafbilanz.sh`, zuletzt etwa 12 mA).
- [x] (2026-12-16: 37 Sensoren, Werte plausibel, deep 11 mA) **Erster Versuch mit `usf.py`** (zusammen mit Claude, Kabel steckt) – Ablauf in `docs/e/2026-12-15-sensoren-usf-protokoll.md`, Abschnitt 5.
  - Erwartet: Sensorliste mit Beschleunigung, Licht und Näherung; flach auf dem Tisch zeigt eine Achse etwa 9,8. Touch, Ton und WLAN funktionieren weiter. Der Dienst `oriole-aoc-registry` ist ab Gerät r55 durch `oriole-sensoren` ersetzt.

## Audio und Akku – Stand 2026-12-15 (Kernel r303, Gerät r54)
- [ ] **Lautsprecher mit Waves-Abstimmung und rechtem Kanal (Gerät r58, 2026-12-17)** – Musik, Video und Sprache anhören, auch leise.
  - Erwartet: deutlich lauter und voller als bis r57, Stereo (oben links, unten rechts), kein Kratzen. Details `docs/e/2026-12-17-lautsprecher-waves.md`.
- [ ] **Gespräch mit Lautstärketasten (Modem r7, 2026-12-17)** – jemanden anrufen, etwa eine Minute. Am Ohr und auf Lautsprecher lauter und leiser drücken (7 Stufen), einmal die Einschalttaste.
  - Erwartet: Balken auf dem Bildschirm, Lautstärke ändert sich, Lautsprecher deutlich lauter als am 2026-12-16, Gegenseite hört kein Echo; danach ist die Musiklautstärke unverändert. Geht etwas nicht: Rückweg in `docs/telefonie/2026-12-17-gespraechslautstaerke.md`.
- [x] (2026-12-17: abgelöst durch den Punkt darüber) **Lautsprecher mit Werkskalibrierung und Verstärkung 17** – Musik, Video und Sprache bei mittlerer und voller Lautstärke anhören.
  - Erwartet: lauter als bis r302, kein Kratzen; im Journal von `oriole-audio` steht „Werkskalibrierung übernommen, Verstärkung 17“. Details `docs/e/2026-12-15-mikrofon-plan.md` (Nachtrag 20:03).
- [ ] **Mikrofon aus einer App** – nach einem normalen Neustart in einer App aufnehmen (Sprachaufnahme, Video in Snapshot) und am Rechner anhören.
  - Erwartet: Stimme klar, kein Stottern. Bekannt: am Anfang fehlen etwa 0,1 s.
- [ ] **Voller Lade- und Entladezyklus (Akkumodell ab r299)** – im Alltag einmal bis fast leer und wieder auf 100 %, Ladestand gegen die Spannung notieren.
  - Erwartet: keine Sprünge, kein Ausschalten bei angezeigtem Restladestand. Details `docs/e/2026-12-14-akkumodell-portierungsplan.md` (Plan-Schritt 8).

## Audio (E.2) – Lautsprecher rauscht/kratzt beim Kabelabziehen – Stand 2026-10-20
- [ ] **Mit r180 (geflasht 2026-11-11 13:45) prüfen:** Rauschen/Kratzen beim Abziehen des USB-Kabels noch da? Die Interrupt-Ursache ist behoben (2026-11-11, Kernel r180: DT `cirrus,gpio2-src-select`/`-output-enable`, aktiv High – Zähler 0, keine −13-Flut, kein `nobody cared`); ob das Rauschen daran hing, ist ungeprüft.
- [x] **Ursache beheben** (✅ 2026-11-11, Kernel r180, siehe Zeile darüber): Seit Kernel #87 (2026-10-19 15:00, E.2 Phase D: CS35L41 im DT) bei **jedem** Start ~500–1500×
  `cs35l41 spi2.x: pm_runtime_resume_and_get failed in cs35l41_irq: -13`, danach `irq … nobody cared` → Kernel schaltet
  IRQ 156/157 (gpa6-3 / gpa9-6, je 100001 Interrupts) ab. Starts mit #83–#86 (ohne CS35L41) fehlerfrei; **nicht von der
  Kamera-Arbeit verursacht**. Nutzer 2026-10-20: Rauschen/Kratzen aus den Lautsprechern beim Abziehen des USB-Kabels
  (Akkuwechsel). Verdacht: Verstärker-IRQ-Leitung steht beim Boot an (Runtime-PM des Amps noch aus → -13), danach
  bleiben Fehler (z. B. Boost/Brownout beim Versorgungswechsel) unbedient.

## Kamera K.2 (CSIS-Empfänger, Kernel r120) – Stand 2026-10-20
- [ ] **Leerlaufstrom** mit Display aus gegen r113 vergleichen (`scripts/s2-mess.sh`, Lader aus) – erwartet gleich
  (Domäne `csis` off-0 ohne Stream).
- [x] **Rahmungsfehler** (LOST_FS/H-/VRESOL_MISMATCH/ECC/ID/OVER) – K.3: Ursache CSIS-Takt (CMU_CSIS-Mux auf OSCCLK), behoben in r128/r129.
- [ ] **s2idle mehrfach mit geladenem `gs101_csis` ohne Stream** (30 Zyklen bzw. Nachttest): `pd_csis` hat seit K.2 einen
  Verbraucher, genpd schaltet die Domäne beim Aufwachen kurz an (TZPC-SMC) und wieder aus – nur 1 Zyklus geprüft.
- Hinweis Notbremse K.2: `blacklist gs101_csis` lässt `pd_csis` **an** (sync_state wartet auf den Verbraucher);
  stattdessen am DT-Knoten `csis@1a440000` `status = "disabled"` setzen (Neubau).

## Kamera K.3 (RAW-Bild per CSIS-DMA, Kernel r134) – Stand 2026-10-20
- [x] **r134 flashen** – geflasht 2026-10-20 12:52, normaler Start ok.
- [ ] **ERR_WRONG_CONFIG 1×/Bild** (vermutlich Embedded-Data-Zeilen, DT 0x12, ohne passenden Kanal) – harmlos, später Kanal 1 für Embedded Data.
- [ ] **PHY-Fenster Link 3:** HAL-Tabelle `m1_dphy_s3c` = 0x2800, Treiber 0x2600 – vor Nutzung von Link 3 prüfen.
- [ ] **Foto im hellen Raum/draußen** (Belichtung/Verstärkung von Hand; AE erst mit K.4).
- [ ] **s2idle mit geladenem `gs101_csis` über Nacht** (CMU_CSIS-Mux wird bei jedem Einschalten neu gesetzt; 1× getestet).

## Kamera K.4 (Snapshot/libcamera, Kernel r142, libcamera r7, gst-plugins-base r100) – Stand 2026-10-20
- [x] **Vorschau** richtig gedreht (rotation 270), ohne Artefakte (Ring beim Bildanfang), flüssig (gecachte Puffer: 1/302 verworfen).
- [x] **Gegenlicht** ohne Grünstich (libcamera 0009: gesättigte Blöcke nicht im AWB).
- [x] **Mehrere Fotos hintereinander** ohne Absturz (gst-plugins-base 0001) – Nutzer 16:15: […].
- [x] **r142 flashen** – geflasht 2026-10-20 16:32, normaler Start ok (#143).
- [ ] **Video aufnehmen** in Snapshot (Modus Video, Ton über AoC?), Datei abspielen.
- [ ] **Dunkler Raum:** Verstärkung steht bei 16 × 33 ms am Anschlag – Bildrate im Dunkeln senken (wie Android 15 fps) oder Hardware-ISP.
- [ ] **Suspend mit offener Kamera-App** (Wiederanlauf `gs101_csis_video_resume`, Formatprüfung r142).
- [ ] **Erstes Bild nach dem Start hat Sequenz 1** (absichtlich verworfenes Startbild) – libcamera meldet INFO, harmlos.
- [x] **r143 prüfen (Review-Fixes I1/I2) – 2026-10-25 RAM-Boot: Fall 4 EBUSY, alle Schranken ok, Kamera 0 Ausfälle; geflasht 08:27:** Paket `stock/k4-r143/linux-postmarketos-gs101-7.3-r143.apk`
  (Baurechner) aufs Handy, `apk add`, RAM-Boot, dann als root `scripts/k4-schranken.py` → Fall 4 (S_FMT am Sensor
  beim Streamen) muss `EBUSY` liefern (r142: `ok`); Snapshot kurz prüfen; danach mit Freigabe flashen.
- [ ] **Review-Minors K.4** (M1–M7, Ledger `docs/kamera/2026-10-20-k4-ledger.md`): u. a.
  `min_queued_buffers` 2, Schutzzone in `sizeimage` (CREATE_BUFS), Fehler vor FS auswerten, Resume nach `dma_fault`.
- [ ] **Sudo-Passwort des Handys ändern** (stand bis `c5e5d76` im Klartext in Skripten/Logbuch, bleibt im Git-Verlauf).

## Kamera K.5a (Android-Abstimmung in libcamera, libcamera r8) – Stand 2026-10-24
Ledger `docs/kamera/2026-10-24-k5a-ledger.md`. Rückweg: libcamera-r7-Pakete wieder installieren.
- [x] **libcamera r8 installieren** – 2026-10-24, inzwischen r9 (Look). (alle Teilpakete aus dem Paketordner des Baurechners), WirePlumber neu starten.
- [x] **Log prüfen** (2026-10-24: Ausschnitt richtig, AWB ~5500–5800 K vor dem Monitor): `LIBCAMERA_LOG_LEVELS=IPASoftAwb:0,IPASoftLsc:0 cam -c1 -C60` → „tables for the crop (672, 684)/1936x1096
  of the pixel array 3280x2464“, Farbtemperatur passt zum Licht (Fenster ~5500–6500 K, Glühlampe ~2800 K).
- [x] **Spiegelung des Sensors** (2026-10-24: 0/0, LSC-Ausrichtung passt) während Snapshot läuft: `v4l2-ctl -d /dev/v4l-subdevN --get-ctrl horizontal_flip,vertical_flip`
  (bei 1 wäre die LSC-Tabelle gespiegelt – kleiner Fehler, dann im `Lsc` berücksichtigen).
- [ ] **Snapshot-Vergleich r7 ↔ r8:** Hauttöne, weiße Wand/Graukarte, Kunstlicht und Tageslicht, Ecken (heller, kein Farbrand),
  Gegenlicht (kein Grünstich), mehrere Fotos.
- [x] **GPU-Debayer-Zeit** (2026-10-24: r8 8,3 ms, r9 9,4 ms pro Bild; früher ~7 ms, `LIBCAMERA_LOG_LEVELS=Benchmark:0`).
- [ ] **Dunkler Raum:** Ecken nicht übermäßig verrauscht (LSC bei Verstärkung 16 auf halber Stärke, `gainFadeStart`/`gainFadeEnd`
  in `/usr/share/libcamera/ipa/simple/imx355.yaml`).
- [ ] **Snapshot-Urteil r9 mit normalen Motiven** (Gesicht, weiße Wand, Lampenlicht, Tageslicht): Androids Tonkurve
  (tiefere Schatten, mehr Kontrast) + Farbtabelle (~+10 % Sättigung, gezielt). Vor `cam`-Tests Snapshot schließen.
  Notschalter: `LIBCAMERA_SIMPLE_TUNING_FILE` auf eine Kopie ohne `Look` bzw. libcamera r8/r7 installieren.

## Kamera K.5b (Belichtung, libcamera r12) – Stand 2026-10-24
Ledger `docs/kamera/2026-10-24-k5a-ledger.md` (Abschnitt K.5b). Werte in `/usr/share/libcamera/ipa/simple/imx355.yaml`, `Agc`.
- [ ] **Snapshot im Dunkeln:** Sucher ruhig (kein Pumpen), Bildrate fällt auf ~15 fps, Rauschen erträglich?
- [ ] **Gegenlicht/Fenster:** Lichter bleiben erhalten, Person nicht zu dunkel (Untergrenze `highlightMinMsv` 1,5)?
- [ ] **Draußen/hell:** keine ausgebrannten Himmel/Wände, schnelle Regelung beim Schwenken.
- [ ] **Video in Snapshot** mit wechselnder Bildrate (15–30 fps) abspielbar.

## Kamera K.5c (Googles Belichtung + lokale Tonwertanpassung, libcamera r20, gcam-google-oriole r1) – Stand 2026-10-25
Ledger `docs/kamera/2026-10-24-k5a-ledger.md` (Abschnitt K.5c). Belichtung `GcamAe` (Dienst `gcam-ae.socket`), LTM `Ltm`
(HDRnet, Gewichte `/usr/lib/gcam-oriole/hdrnet0.hdrw`). Vergleich ohne LTM: `LIBCAMERA_SIMPLE_TUNING_FILE` auf eine Kopie
von `/usr/share/libcamera/ipa/simple/imx355.yaml` ohne den `Ltm`-Abschnitt (WirePlumber danach neu starten).
- [x] **Gegenlicht/Fenster in Snapshot:** Himmel/Fenster nicht ausgebrannt **und** Raum/Person hell genug (das ist
      genau der Fall, für den Google kurz belichtet und LTM aufhellt). 2026-10-25 Fenster + Pflanze: Nutzer […];
      Messung: hdr ratio 4 (Google wollte 4,7–8,8), Median 35 → 74, 95 % 236 → 240, Rollo gezeichnet.
- [ ] Vergleich mit dem Pixel 10 (gleiche Szene, Schatten/Rauschen).
- [x] **Keine Artefakte durch LTM:** keine Kacheln/Kanten; Flackern ruhend gemessen: 60 Bilder 51,0–51,2 (2026-10-25).
- [ ] Kein Pumpen **beim Schwenken** (Gitter wird zeitlich gemischt).
- [x] **Sucher flüssig** mit LTM (Messung 2026-10-25: 0 ausgefallene Bilder, gleicher Bildabstand wie ohne LTM).
- [ ] Rauschen in stark aufgehellten Schatten (Android entrauscht vor der LTM, wir nicht) – stört es im Alltag?
- [ ] **Kaltstart:** erstes Öffnen der Kamera nach dem Booten – ~1 s Agc-Rückfall, bis der gcam-AE-Dienst antwortet.

## Kamera K.5d (Entrauschen vor dem Debayer, libcamera r21) – Stand 2026-10-25
- [ ] **Snapshot im Dunkeln / Gegenlicht:** Schatten ruhiger als vorher, kein „Wachs“-Eindruck, Kanten scharf?
- [ ] Bildrate im Sucher weiter flüssig (1080p: 17,3 ms/Bild statt 15,5, 0 Ausfälle bei `cam`).
- [ ] Stärke passend? Abstimmung in `/usr/share/libcamera/ipa/simple/imx355.yaml` → `Denoise.strength.value`
  (Verstärkung 1/4/16/64 → 1,0/1,25/2,0/2,5); `value: [0, 0, 0, 0]` = aus (dann nur 10 Bit statt 8).
- [ ] Verbleibende grobe Farbflecken in dunklen Flächen stören? (→ Chroma-Filter oder Stufe 2 zeitlich)
- [ ] **Farbfilter (r22):** Farbflecken im Dunkeln weg? Farben an kleinen bunten Details (Schrift, Blüten) nicht
  ausgewaschen/ausgelaufen? Abschalten zum Vergleich: in `imx355.yaml` unter `Denoise.chroma` `value: [ 0.0, 0.0 ]`.
- [ ] **r24 Bewegung:** Bei schnellem Schwenken im Dunkeln keine Geisterbilder/Schlieren (zeitliches Entrauschen)?
- [ ] **r24 Dunkel:** Sucher im Dunkeln mit 15 fps flüssig genug, Rauschen deutlich geringer als vorher?

## Kamera K.6c (Hauptkamera GN1, Kernel r158 + libcamera r31) – Stand 2026-10-25
- [x] Kernel r160 geflasht (2026-10-25 18:53), normaler Start ok, 3 Kameras, WLAN, AF
- [ ] Snapshot: Hauptkamera wählbar, Vorschau richtig herum, Farben natürlich (Innen, Tageslicht, Warmlicht)
- [ ] Gleichlicht-Fläche (weiße Wand): Ecken gleich hell, keine Farbränder (LSC-Ausrichtung)
- [x] Autofokus am Monitor (libcamera r38, 2026-10-25 18:50): scharf bei logisch 223 / DAC 1200, keine Fehl-Neusuchen
- [ ] Autofokus im Snapshot: Nahaufnahme (~10–20 cm), Raum, Fenster/draußen, Wechsel nah↔fern (Neusuche ~1–2 s)
- [ ] Autofokus bei Tageslicht und im Dunkeln (Fehlschlag → Linse auf hyperfokal, Bild trotzdem brauchbar)
- [x] AE der GN1 beim Start langsam → gcam-AE + LTM (libcamera r39), eingeregelt in ~1 s
- [ ] GN1 im Snapshot mit gcam-AE/LTM: Gegenlicht, dunkel, draußen (wie Front K.5c)
- [x] AF-Dauer: libcamera r45 (Statistik jedes 2. Bild, ISP-Thread auf großen Kernen) → scharf ~3 s nach Start
- [ ] Kamera-App flüssig und Akku/Wärme mit r45 (uclamp.min 512 für den ISP-Thread) – Vergleich mit vorher
- [x] Kernel r162 geflasht (2026-10-25 20:52), normaler Start ok, 3 Kameras, WLAN, PDAF
- [ ] PDAF im Snapshot: Nahaufnahme, Raum, draußen, Wechsel nah↔fern (soll in < 0,5 s scharf sein), wenig Licht (PD unsicher → Kontrast)
- [ ] GN1-Rauschen bei Tageslicht messen (`tools/rauschen/rauschen_gn1.py`, RAW-Paare wie in Ledger K.6d) und mit Androids Tabelle/0,55 (libcamera r46) vergleichen
- [ ] Wechsel Haupt/Ultraweit/Front mehrfach, Suspend mit laufender Hauptkamera
- [ ] **Sensortakt `cis_clk1` bleibt an (K.1-Behelf in `clk-gs101.c`):** prüfen, ob der Behelf (Gate 0x2038 Bit 21, DFTMUX-QCH 0x3008) entfallen kann wie bei IMX386/GN1; Frontkamera danach über mehrere Kaltstarts testen (Logbuch 2026-11-12 21:20).
- [x] (Nutzer 2026-11-13: Taschenlampe geht) **Taschenlampe (r198, ab r207 45 Stufen bis 125 mA wie Android; von Hand `echo 45 > …/brightness`, Androids Vorgabe ist Stufe 21):** in Phosh die Schnelleinstellung „Taschenlampe“ an/aus schalten; Helligkeit ausreichend? Wird das Handy bei einigen Minuten Dauerlicht warm? (von Hand: `echo 64 > /sys/class/leds/white:torch/brightness`, `echo 0` = aus)
- [ ] **Temperatur (r202):** Spitze beim Lastbeginn (r205: BIG noch ~108–112 °C für Bruchteile einer Sekunde) weiter senken – Androids PI-Regler/„pause“ nachbilden oder `power_allocator` mit `sustainable-power` (Android: BIG 2000, MID 1000, LITTLE/G3D 200 mW); Alltag: fühlt sich das Handy unter Last langsamer an? `sh ~/kt/thermal-last.sh 60` zeigt Temperaturen und Drosselstufen.
- [ ] **GPU 848 MHz (r206):** glmark2 in der entsperrten Sitzung (offene SSH-Sitzung, Display an) – Wert gegen die früheren ~850–1090; läuft die Oberfläche ruckelfrei, bleibt das Handy bei längerer GPU-Last handwarm?
- [x] **Laderegister nach deep:** aufgeklärt 2026-11-13 – Fehler in `lader.py` (Lesen in zwei Zugriffen, fremdes Register zurückgeschrieben), berichtigt; deep ändert `CHG_CNFG_00` nicht (Logbuch 2026-11-13 08:17).
- [x] **Schlafstrom r206 wiederholt** 2026-11-13 mit berichtigtem `lader.py`: deep 132 mA, s2idle 191 mA (Register durchgehend 0x00/0x05)
- [ ] **Temperaturregelung r214 im Alltag:** fühlt sich das Handy unter Last (Kamera, Browser) flüssig an? Die großen Kerne werden jetzt wie bei Android auf 90 °C geregelt; Messwerte in `docs/e/2026-11-13-thermal-rea.md`.
- [ ] **deep zur Vorgabe machen? (Entscheidung Nutzer)** Stand r216: deep läuft im Alltagsweg am Kabel fehlerfrei (140 gegen 196 mA), weckt per RTC und WLAN. Vorher von Hand prüfen: `echo 1 | sudo tee /sys/module/exynos_pmu/parameters/gs101_deep`, Drop-in `/run/systemd/sleep.conf.d/99-deep-test.conf` (`[Sleep]` `MemorySleepMode=deep`), Kabel ab, Display aus, nach einigen Minuten **Power-Taste** – wacht das Handy auf, geht das Display an? Danach ein Nachtlauf im Akkubetrieb.
- [ ] **Blitz für Fotos:** Androids Werte liegen vor (`docs/e/2026-11-13-taschenlampe-rea.md`), umgesetzt ist nichts – es gibt bei uns noch kein Programm, das einen Blitz auslöst (Snapshot kann es nicht); libcamera-Arbeit nur auf `zweitrechner`.
- [ ] **deep mit abgeschaltetem MIF (r222 + Gerät r26, 2026-11-21):** läuft jetzt mit AoC und Ton-Dienst: 72 mA am Kabel mit WLAN. Offen: Ton nach deep anhören, Messung ohne Kabel und mit WLAN aus, Wecken per Taste/WLAN in diesem Zustand, Kamera/GPU/Ton nach dem Aufwachen.
- [ ] **TDM-Pfad nur bei Wiedergabe (r217, 2026-11-21):** umgesetzt im Treiber (Pfad wird beim Start des Streams gebunden, 5–6 s nach dem Ende gelöst; TDM-Zähler steht im Leerlauf). Offen: Ton anhören (Musik/Video, Systemklänge – Anfang abgeschnitten? Knacken beim Start/Ende?), Stromgewinn mit längerem A/B-Lauf belegen (bisher 186 mA gegen 192 mA, 10-min-Läufe, Auflösung 6 mA), Nachtlauf.
- [x] **HSI0 Schritt 4 (Kernel r238)** – Kabel ab/an, gedreht, Stecken im Schlaf bestanden 2026-11-23, r238 geflasht. Kabel im Schlaf ziehen mit r239 nachgeholt (bestanden).
- [x] **HSI0 Schritt 5: Kaltstart mit freigegebenem Glue** – r240 mit `gs101_rpm=1`: 10 von 10 Kaltstarts mit USB (2026-11-23, ohne Nutzer über `scripts/kaltstart-rettung.sh`); der Ausfall von r239 ist nicht nachstellbar.
- [ ] **HSI0 ab Kernel r245/r246 (USB-Domäne und USB-Schienen schalten bei Kabel ab)** – (1) Alltag: Kabel ziehen/stecken/drehen, auch nach längerer Zeit ohne Kabel und nach dem Schlaf; USB-Netz bzw. Laden muss von selbst kommen. (2) Reines Ladegerät: lädt es normal? (3) Strom ohne Kabel über eine Nacht gegen r240 (deep bzw. s2idle). Bei Problemen Notschalter in `CLAUDE.md` (USB/HSI0).
- [ ] Reset beim Einschlafen in deep mit HSI0 aus (2026-11-23 23:27, Stunden-Lauf auf r246/Gerät r30) nachstellen und klären – vorher `fship.py clear`, nachher `bldr-log.py alles` **2026-11-24:** Grund `APM_CPU_WDTRESET`; mit 600 s nicht nachstellbar; vorher 8 min Touch-SPI-Störung seit einem Aufwachen – Ursache der Störung klären, dann Stunden-Lauf (3600 s) mit Wächter auf Boot-ID. **2026-11-24 10:58:** Stunden-Lauf auf r248 ohne Reset durchgelaufen (44 mA, keine SPI-Fehler); offen bleibt die Ursache der SPI-Störung.
- [ ] **PCIe-Link nach deep (ab r248 wie Android):** beobachten, ob `gs101-pcie … kein Link nach 10 Versuchen` noch auftritt (`dmesg`); bei totem WLAN `rmmod`/`modprobe bcmdhd4389`.
- [ ] **Rest von 80–90 mW im deep** (BB_HLDO und alles außerhalb der PMIC-Bucks, `docs/suspend/2026-11-24-odpm-deep-zerlegung.md`; der BB-Messer selbst ist nicht belastbar): über Differenzmessungen am Ladungszähler eingrenzen.
- [ ] Kernel r247 im RAM starten, `tools/odpm/odpm.py` prüfen, Schlafstrom nach Schienen zerlegen
- [ ] **SICD im Betrieb (ab r271/Gerät r36, Vorgabe):** Bluetooth-Kopfhörer koppeln und Musik hören (UART-RTS im SICD), Touch und Tastatur bei Display an, ein Tag Alltag. Bei Auffälligkeiten: `echo 0 > /sys/module/exynos_pmu/parameters/gs101_sicd_betrieb`, dann dasselbe für `gs101_cpd_betrieb`.

