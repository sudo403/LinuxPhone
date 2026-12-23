# S.2.3 Schlafstrom „deep“ – wie es weitergeht

## Stand 2026-12-03 11:10 (Baurechner) – zuerst lesen

- **Handy hängt weiter** (seit 02.12. 16:56, Warter bis ~22:40 aktiv, Nutzer benachrichtigt). Nach dem Neustart: Spuren lesen (`nach-haenger.txt` im Scratchpad, sammelt der Warter selbst).
- **Neu: Kernel r287 gebaut** (= r286 + Patch 0166 + Config, pmaports `3ac8509480`) – ersetzt r286 als Testkandidat:
  - Watchdog läuft beim Suspend-to-RAM bis in den SYS_SLEEP weiter und wird in `syscore_resume` neu gestellt (wie Android). Ein Hänger im Schlaf- oder Aufwachpfad wird damit zum Watchdog-Neustart statt zum Dauerhänger. Bei s2idle bleibt es beim Mainline-Ablauf.
  - Panik → sofortiger Neustart (`PANIC_TIMEOUT=-1`), Softlockup-Erkennung mit Panik, Hung-Task-Warnung nach 120 s (wie der Stock-Kernel).
- **Abnahme r287** (RAM-Start mit Rettungsmarke, „USB eingerichtet“ abwarten; s2idle/deep-Tests möglichst mit dem Nutzer in Reichweite):
  1. `ufs-h8-abnahme.sh 300`
  2. `ufs-s2idle-deep.sh 3 30` – erwartet: „PHY-Kalibrierung offen“ nach s2idle, kein „poweron-Fehler“, Datei gleich, Zähler 0.
  3. `wdt-schlaf-abnahme.sh 180 90` – erwartet: kein Neustart; nach deep „syscore-Neustellung 1“, nach s2idle „Geräte-Neustellung 1“; `panic=-1`, `softlockup_panic=1`.
  4. `deep-zyklen.sh 3 30`
  5. Flashen (`ram-boot.sh 287 flash`) mit Kaltstart-Rettung (r285-Abbilder `stock/haupt-r285/` + Paket r285), dann neuer Alltagslauf.
  Ein Watchdog-Neustart im RAM-Test startet r285 mit den r287-Modulen: SSH über USB geht, dann das r285-Paket aus `~/kt/` einspielen; im Absturzbericht (`bldr-log.py`) steht der Grund.
- Nächste freie Paketnummern: Kernel r288, Gerät r42.

## Stand 2026-12-03 01:15 (Baurechner) – überholt durch 11:10

- **Handy hängt seit dem Alltagslauf auf r285** (6 × 1 h deep, Kabel ab nachgestellt, Start 16:56): keine USB-Anmeldung mehr, weder zum Laufende noch über Notfall-Zeitgeber oder sysrq-Neustart. Neustart durch den Nutzer nötig (Power ~30 s). Ein Warter auf dem Baurechner sammelt danach automatisch die Spuren (`scripts/nach-haenger.sh`, Ausgabe im Scratchpad `nach-haenger.txt`) und räumt den Lauf auf (Lader an, `SCHLAF_AM_KABEL=nein`).
- **Verdacht aus den Quellen (noch nicht am Gerät belegt):** Seit r282/r284 schaltet die UFS-PHY in Hibern8 die PLL ab. Nach jedem vorzeitig abgebrochenen Schlafversuch (und nach s2idle) kommt deshalb „cal done“ nicht, und Mainlines gs101-PHY gibt -ETIMEDOUT zurück – Android (`ufs30_cal_done_wait`) meldet nach 100 × 40 µs immer „kein Fehler“. Folge in Mainline: `phy_power_on` scheitert, `power_count` bleibt 0, `exynos_ufs_phy_init` überspringt `phy_exit`, `init_count` wächst; ab da läuft `samsung_ufs_phy_init` nicht mehr und vor dem Verbindungsaufbau nach dem nächsten echten deep fehlt die PRE_INIT-Kalibrierung nach dem Isolations-Wechsel. Die Folge „abgebrochen, dann echtes deep im selben Start“ kam auf r282–r285 in keiner Abnahme vor (nur im Alltag).
- **Kernel r286 gebaut** (= r285 + Patch 0165: Kalibrier-Warteschritt ohne Fehler wie Android, Kernel `cd7800405`, pmaports `7b0ae11afa`), noch nicht im RAM getestet. Abnahme-Plan: RAM-Start mit Rettungsmarke, „USB eingerichtet“ abwarten, `ufs-h8-abnahme.sh 300`, **`scripts/ufs-s2idle-deep.sh 3 30`** (s2idle, dann deep, dann Datei-Prüfsumme; erwartet: „PHY-Kalibrierung offen“ nach s2idle, aber kein „poweron-Fehler“, Datei gleich, Fehlerzähler 0), `deep-zyklen.sh 3 30`. Erst die Spuren des Hängers lesen – zeigen sie etwas anderes als UFS, zuerst dem nachgehen.
- Nächste freie Paketnummern: Kernel r287, Gerät r42.
- Die übrigen Schritte aus dem Stand 17:00 gelten weiter.

## Stand 2026-12-02 17:00 (Baurechner) – überholt durch 2026-12-03 01:15

- **Geflasht: Kernel r285** (16:52, = r284 + UFS-Takt-Stopp-Freigaben `REFCLKOUT_STOP_EN`/`UFSP_DRCG_EN` wie Android, Patch 0164; Rückweg `stock/haupt-r284/` + Paket r284) + Gerät r41 + Phosh r100 + GNSS r5. Nächste freie Paketnummern: Kernel r286, Gerät r42. Die bekannten UFS-Abweichungen sind damit bis auf `MPHY_APBCLK_STOP_EN` (bewusst, begründet im Logbuch) abgearbeitet; kein messbarer Stromgewinn.
- **Wachstrom im Dauerzustand (nach dem ersten Schlaf): Display aus Ø 58 mA**, Display an mit Hibernation 142–151 mA (Android ≈ 137 mA). Der L2M-Zuschlag (≈ 14 mW) war ein Kaltstart-Zustand, den der BL2-Warmstart nach deep zurücksetzt – kein Fehler. **Messregel:** Wachmessungen erst nach mindestens einem deep-Zyklus seit dem Start (L2M sonst zu hoch, AoC zu niedrig). Nachtrag 16:15 in `2026-11-25-odpm-wach-zerlegung.md`.
- Schlafstrom bleibt auf Android-Niveau (deep 11,9 mA im Alltag).
- **Nächste Schritte:**
  1. **Hibernation als Vorgabe**, sobald der Nutzer Bild und Touch per Auge geprüft hat (Gerätepaket r42: `gs101_drm.hibernation=1` auf der Kernel-Zeile). Größter verbleibender Hebel bei Display an (ohne Hibernation 144–214 mA).
  2. Restabstand Display aus (58 mA gegen Androids Modell 38,6 mA, das den Wachzustand vermutlich unterschätzt – MIF/INT/SLC/DRAM allein ≈ 75 mW): Posten S7S 37 (L2M 25, UFS-VCCQ 9–13), S6S 34 (SLC 14, AoC-RET 8), S3S 27, S9M 23, S8M 17, MIF/INT 15/16, AoC 16,5. Ohne Vergleich je Schiene auf einem Stock-Gerät nur noch über Quellen (`REFCLKOUT_STOP_EN` erledigt in r285).
  3. Nach einem Alltagstag `scripts/schlafbilanz.sh` (Wachanteil sollte sinken).
  4. Nebenpunkt WLAN-Weckungen: Mitschnitt läuft bis ~15:30 am 03.12. (`/var/tmp/weckpakete.log`); am Kabel bisher kein Paket von 192.0.2.1 – aussagekräftig erst im Akkubetrieb mit Schlaf. timesyncd (32–64 s) und NM-Verbindungsprüfung (5 min) weichen von Android ab, Stromwirkung gering.
  5. Mit dem Nutzer: Hibernation-Sichtprüfung, Kaltstart (`dmesg | grep PCTRLSEL`), Touch per Hand.

## Stand 2026-12-02 13:50 (Baurechner) – überholt durch 16:15

- **Geflasht: Kernel r284** (13:42, `stock/haupt-r284/`, Rückweg `stock/haupt-r281/` + Paket r281) + Gerät r41 + Phosh r100 + GNSS r5. Nächste freie Paketnummern: Kernel r285, Gerät r42.
- **Wachstrom: größter Posten gefunden und behoben.** Die L3M/L4M-Last war die UFS-PHY. Mainline stoppte in Hibern8 die Takte, bevor es der PHY die Abschaltung schrieb; r284 nimmt Androids Reihenfolge (Patch 0163). Akku wach bei Display aus 67 mA statt 109–119 mA (L3M 22 statt 125 mW, L4M 4 statt 65 mW). Nachtrag in `2026-11-25-odpm-wach-zerlegung.md`, Logbuch 2026-12-02.
- Schlafstrom bleibt auf Android-Niveau (deep 11,9 mA im Alltag; L3M/L4M sind im deep ohnehin aus).
- **Nächste Schritte:**
  1. ~~Display an neu messen~~ erledigt 13:58: mit Hibernation 143–151 mA, ohne 162–214 mA (Android ≈ 137 mA). **Hibernation als Vorgabe**, sobald der Nutzer Bild und Touch per Auge geprüft hat (Gerätepaket: `gs101_drm.hibernation=1` auf der Kernel-Zeile).
  2. Restabstand wach (Bilanz 14:04: Ø 68 mA gegen 38,6 mA; Posten DRAM/L2M, SLC, AoC, MIF/INT, CPU – L2M ≈ 15 mW über dem Bootloader, entsteht schon im Kernel ohne Module, schwankt zwischen 22 und 40 mW, zurückgestellt): Bilanz mit `scripts/odpm-wach-alle.sh` neu aufnehmen (nach einem Schlafzyklus wegen AoC). Kandidaten S7S (L2M_ALIVE, UFS-VCCQ), S6S, S3S, MIF/INT; die weiteren UFS-Abweichungen (REFCLKOUT_STOP_EN, WLUN-Runtime-Suspend) per Quellen bewerten.
  3. Nach einem Alltagstag `scripts/schlafbilanz.sh` (Wachanteil sollte sinken).
  4. Nebenpunkt WLAN-Weckungen (`scripts/weckpakete.py` läuft bis zum Neustart; seit dem Flashen neu starten).
  5. Mit dem Nutzer: Hibernation-Sichtprüfung, Kaltstart (`dmesg | grep PCTRLSEL`), Touch per Hand.

## Stand 2026-12-02 11:50 (Baurechner) – überholt durch 13:50

- **Geflasht r281 + Gerät r41 + Phosh r100 + GNSS r5**, unverändert. Nächste freie Paketnummern: Kernel r282, Gerät r42.
- **Schlafstrom auf Android-Niveau:** Erster Alltagstag mit Schlafbilanz (ohne Kabel, 28,4 h, Nutzung eingeschlossen): **deep 11,9 mA**, gesamt 13,1 mA. Androids Modell `cpu.suspend` 10 mA + WLAN ≈ 1–2 mA = 11–12 mA (Nachtrag in `2026-11-25-android-bezugswert-schlafstrom.md`, Logbuch 2026-12-02).
- Vierstundenlauf vom 30.11.: Der Anstieg auf 27–33 mA war ein Messfehler, der Notfall-Zeitgeber hatte USB wieder verbunden (HSI0 im Schlaf an, ≈ +19 mA). `alltag-kabel.sh` läuft jetzt unter einer Schlafsperre. Am Kabel mit nachgestellter Trennung misst er 1–2 mA mehr als die Alltagsbilanz.
- **Nächste Schritte:**
  1. **Wachstrom ist der verbleibende Hebel:** Display aus wach ≈ 111 mA gegen Androids `cpu.idle` 28,6 mA, Display an ≈ 240 mA gegen ≈ 137 mA. Größter bekannter Posten ist L3M (0,85 V, ~145 mA, Verbraucher unbekannt), dazu der Rest außerhalb L3M/L4M (`2026-11-25-odpm-wach-zerlegung.md`). Weiter nur über Quellen/REA, Hypothesen DDR-PHY-Analogteil, FVP-Tabelle und Bootloader-Analogblock.
  2. Nebenpunkt WLAN-Weckungen (65 am Tag, meist drei in 15–20 s, Anteil ≤ 0,6 mA): Weckpaket per bcmdhd-Weckstatistik bestimmen (`DHD_WAKE_STATUS`), mit Androids Paketfilter (APF) vergleichen.
  3. Mit dem Nutzer: Hibernation-Sichtprüfung, Kaltstart (`dmesg | grep PCTRLSEL`), Touch per Hand.

## Stand 2026-11-30 22:15 (Baurechner) – überholt durch 2026-12-02 11:50

- **Geflasht r281 + Gerät r41 + Phosh r100 + GNSS r5**, unverändert (heute Abend nur Messungen, vier normale Neustarts). Nächste freie Paketnummern: Kernel r282, Gerät r42.
- **Neu seit 13:40** (Nachträge in `2026-11-25-odpm-wach-zerlegung.md`, Logbuch 20:53–22:07):
  - Android-Messwert bei Display an (Notebookcheck): Ø ≈ 137 mA ohne WLAN bei minimaler Helligkeit. Unser Display-Anteil (OLED-VSYS 188 mW, VDDI 60, VCI 13, SoC-Mehrlast) ≈ 100 mA = Androids `screen.on` → **der ganze Abstand liegt im Grundverbrauch bei Display aus** (≈ 111 mA bei 4,35 V).
  - `tools/odpm/odpm.py`: Androids externe Kanäle (`s:VC4` Display, `s:VC5` WLAN-BT, `m:VC2` Modem) und Strommodus (`~I`, U = P/I).
  - L3M (0,85 V, ~145 mA) bleibt unerklärt: nicht MIF-/CPU-Takt, nicht CSI/DSI/UFS/USB/WLAN, ab Start da. L3M+L4M ≈ 65 mA am Akku.
  - deep: WLAN-BT ≈ 1,1 mW – kein Kandidat für den Schlafstrom-Rest.
  - AoC-Schienen nach einem Neustart bis zum ersten Schlaf ~18 mW niedriger (Startzustand, kein Fehler) – **Vergleichsmessungen erst nach einem Schlafzyklus**.
- **Nächste Schritte:**
  1. Unverändert: nach einem Tag ohne Kabel `scripts/schlafbilanz.sh` (deep-Strom gegen ~11–12 mA).
  2. ~~Tieferer SICD bei Android?~~ widerlegt 23:00 (`2026-11-30-sicd-aoc-mif-rea.md`: keine MIF-Abschaltung und keine AoC-Meldung im SICD in dieser Firmware, gilt für Android ebenso). L3M-Verbraucher: nur noch über Quellen/REA (Schaltplan-Hinweise in Androids Treibern zu LDO3M-Nutzern, ABL/BL31-Zugriffe auf Analogblöcke); keine weiteren Ja/Nein-Messungen ohne neue Hypothese.
  3. Mit dem Nutzer: Hibernation-Sichtprüfung, Kaltstart (`dmesg | grep PCTRLSEL`, schwacher Verdacht), Touch per Hand.

## Stand 2026-11-30 13:40 (Baurechner) – überholt durch 22:15

- **Geflasht r281 + Gerät r41 + Phosh r100 + GNSS r5.** Nächste freie Paketnummern: Kernel r282, Gerät r42.
- **WLAN im Schlaf wie Android** (Quellen + Treiberprotokoll): im Netz des Nutzers `bcn_li_dtim = 3` (Beacon 300 TU, DTIM 1) – derselbe Wert wie bei Android (IpClient-Faktor 9 für reines IPv4, vom Treiber auf 925 ms gedeckelt); Paketfilter, ARP-Offload, Keep-Alive, PM2 über dieselben Treiberpfade. Scheidet als Ursache des Restabstands aus (Nachtrag in `2026-11-25-android-bezugswert-schlafstrom.md`).
- **Gerät r41: Schlafbilanz** – jede Zeile „aufgewacht“ nennt Dauer, mAh und Ø mA der Schlafphase (Coulomb-Zähler, 1 mAh); `scripts/schlafbilanz.sh [seit] [bis]` fasst Zeiträume zusammen (Schlaf / wach dazwischen / gesamt). Damit liefert jeder Alltagstag ohne Kabel den echten deep-Strom, ohne eigenen Versuch.
- **Nächste Schritte:**
  1. Nach dem nächsten Tag ohne Kabel `scripts/schlafbilanz.sh` laufen lassen: deep-Strom je Phase gegen Androids ~11–12 mA (Wochenende ohne Nutzung ≈ 13,6 ± 2 mA, damals noch mit abgelaufenen DHCP-Leases).
  2. Liegt der deep-Strom weiter über ~12 mA: Lasten an S6S/S7S/S8M/S3S (LLDO-Schienen) gegen Androids Verbraucher im Schlaf prüfen (nur Quellen; Freigaben selbst stimmen mit Android überein).
  3. **Wachstrom (größerer Hebel):** Display an, ruhend ≈ 240 mA gegen Androids ~137 mA (14:00, Nachtrag in `2026-11-25-odpm-wach-zerlegung.md`); unbenutzte PHYs sind isoliert. Verdacht PCTRLSEL der IO-Schienen L3M/L4M (Mainline `PWREN_MIF`, Android OTP-Wert) ist geschwächt: im SICD fällt weder PWREN noch AP_ACTIVE_N ab (14:20, Nachtrag `2026-11-25-odpm-wach-zerlegung.md`). Gegenprobe beim nächsten echten Kaltstart (`dmesg | grep PCTRLSEL`). Offen: senkt Androids SICD AP_ACTIVE_N (APM-Firmware `SOC_SICD_DOWN`)? DISP-DVFS (400 MHz statt Androids BTS ~134 MHz) gemessen: keine Wirkung, bewusst so gelassen.
  4. Unverändert: Hibernation-Sichtprüfung mit dem Nutzer, Alltagsbeobachtung (Benachrichtigungen, Bluetooth, Touch).

## Stand 2026-11-30 09:05 (Baurechner) – überholt durch 13:40

- **Geflasht r281 + Gerät r40 + Phosh r100 + GNSS r5** (09:32, Kaltstart ok, Rückweg `stock/haupt-r280/` + Paket r280). Nächste freie Paketnummern: Kernel r282, Gerät r41.
- **Wachzeit mit Phosh r100 gemessen: 29 mA** bei Wecken jede Minute (r38: 35 mA, feste Fristen: 64 mA).
- **Hibernation Schritt 5/6 im RAM belegt** (r281): Domänen aus bei stehendem Bild, 0 Fehler; SICD bei Display an erstmals erreicht. Schalter bleibt aus, bis der Nutzer Bild/Touch/Helligkeit gesehen hat.
- **Alltag am Wochenende** (r278 + Gerät r38, ohne Kabel): 47,4 von 47,5 h deep, ≈ 14 mA im Mittel samt Nutzung; Power-Taste weckt aus deep.
- **Wachzeit je Wecken war ~5 s länger als gemessen:** Phosh/phrog hielten die logind-Verzögerung (Phosh r100 behebt das; Nachtrag in `2026-11-27-wachzeit-wie-android.md`). Gerät r39: eine Schlafanforderung je Versuch. Gerät r40: DHCP-Wecker wie Androids DhcpClient. GNSS r5: LTO-Download wie Androids PSDS.
- **Hibernation Schritt 4 abgenommen** (r279/r280 im RAM, `pd_keep=1`, 0 Fehler); r280 hält Legacy-DPMS in der Hibernation „On“. Schalter bleibt aus (Vorgabe 0).
- **Nächste Schritte:**
  1. ~~Strom der neuen Wachzeit~~ erledigt: 29 mA. Offen: Alltag (Benachrichtigungen).
  2. Hibernation: Sichtprüfung mit dem Nutzer (`echo 1 | sudo tee /sys/module/gs101_drm/parameters/hibernation`, Bild, Touch, Helligkeit, Videos/Scrollen), danach Alltagstest ≥ 1 Tag mit Schalter an (Plan Schritt 8); WLAN-Link bei Display an als nächste SICD-Sperre ansehen (Android fragt die Signalstärke bei Display an alle 3 s ab).
  3. Beim nächsten echten Kaltstart (Aus/An) `dmesg | grep PCTRLSEL` lesen.
  4. Alltagsbeobachtung mit SICD: Bluetooth-Audio, Kopplung, Touch.

## Stand 2026-11-27 09:05 (Baurechner) – überholt durch 2026-11-30 09:05

- **Geflasht r273 + Gerät r37** (08:57, Kaltstart geprüft, Rückweg `stock/haupt-r272/` + Paket r272, liegt auch in `/var/lib/kaltstart/`). r273 = r272 + Protokoll der PCTRLSEL-Signalwahl (nur Diagnose). Gerät r37: kein `SETSUSPENDMODE` bei abgeschaltetem WLAN.
- Nächste freie Paketnummern: Kernel r279, Gerät r39. Geflasht ist r278 (10:09), Gerät r38 installiert 09:12.
- **Wachstrom geklärt, soweit er am SoC hängt** (Nachtrag 2026-11-27 in `2026-11-25-odpm-wach-zerlegung.md`): Die IO-Schienen L3M/L4M (~180 mW) und ihre Speiser hängen weder an UFS (Android nutzt kein Auto-Hibern8; Port = Android), noch am MIF-Takt, an SICD oder an Treiber-Geräten (s2idle −5 mW). Sie folgen PWREN_MIF (OTP-/Bootloader-Wert, Android schreibt PCTRLSEL nie) und fallen nur in SLEEP ab.
- **Nächste Schritte:**
  1. ~~Wachzeit wie Android~~ **erledigt 09:35 (Gerät r38):** schlafen, sobald nichts mehr wach hält; 35 statt 64 mA bei Wecken jede Minute (`2026-11-27-wachzeit-wie-android.md`). Offen nur die Alltagsbeobachtung (Benachrichtigungen, `docs/offene-tests.md`). Ursprünglicher Punkt: Der Einschlafdienst wartete 60 s nach Display aus und 20 s nach jedem Wecken (S.1c, pragmatisch gewählt). Android schläft, sobald keine Wakelocks mehr gehalten werden (Kernel-Weckquellen, z. B. bcmdhd-Paket-Wakelock, dann Wakelocks des Frameworks). Per Quellen festhalten: PowerManagerService/`libsuspend` (Ablauf nach Display aus), bcmdhd-Wakelock-Zeiten (`DHD_PACKET_TIMEOUT_MS` u. a.). Dann planen: Schlaf, sobald die Kernel-Weckquellen ruhen (`wakeup_count`), plus eine kurze, begründete Frist für Userspace. Vorher messen, was eine Weckung heute kostet (Wachdauer, mAh).
  2. ~~ULPS-Austritt~~ **Ursache gefunden 10:14 (r278):** TE-Ereignis in der Neueinrichtung → `CMD_LOCK` (LINK_STATUS1 0x06000000). Abhilfe TE-Pin aus während ULPS/Neueinrichtung: 0 TE-Fehler in 149 Proben; in `vorarbeit-hiber` übernommen (`261a4ee2c`). **Nächster Schritt: Hibernation im RAM-Test** (Schalter `gs101_drm.hibernation`), Bild prüfen – am besten mit dem Nutzer am Handy. Stand 09:48 (r274 geflasht, meldet den zuletzt gelesenen Wert): Jeder Ausfall zeigt DPHY_STATUS 0x20f (Taktlane in ULPS, Datenlanes im Stop-Zustand, keine in ULPS). Warten auf den Stop-Zustand vor der Anforderung (r275) half nicht. Nächster Versuch: Austritt an den TE-Takt koppeln (Rate ≈ 0,7 ms / 16,7 ms). Ältere Notiz: Abfolge, Zeitgrenzen und `dsim_reg_init` gleichen Androids CAL (SM-DDI-Zweig, `ddi_type` 0, Poll 2 ms; `CONFIG_EXYNOS_PLL_SLEEP` bei Android aus). Android wertet einen Fehler nicht aus; der Port rettet (seit r272 erfolgreich). Für die Hibernation zu häufig: bei der nächsten `ulps-probe` je Ausfall den DPHY_STATUS-Verlauf (welche Lane fehlt, wie lange) protokollieren. `vorarbeit-hiber` ist auf r272 gehoben (KUnit 45/45).
  3. Beim nächsten echten Kaltstart (Aus/An) `dmesg | grep PCTRLSEL` lesen: Einschaltwerte des PMIC (der RAM-Test war ein Warmstart).
  4. Alltagsbeobachtung mit SICD: Bluetooth-Audio, Kopplung, Touch.

## Stand 2026-11-25 18:27 (Baurechner) – überholt durch 2026-11-27 09:05

- **Geflasht r271 + Gerät r36 (18:24): SICD und CPD im Betrieb sind Vorgabe** wie Androids exynos-cpupm. Wach mit Display aus −21 mW an den Bucks. Kaltstart geprüft, Rückweg `stock/haupt-r270/` + Paket r270 (liegt auch in `/var/lib/kaltstart/`).
- Nächste freie Paketnummern: Kernel r272, Gerät r37.
- **Nächste Schritte:**
  1. ~~Abbruch-Merker~~ **erledigt (r272, geflasht 18:40)**, ebenso ~~DSIM-Rettung~~ (Punkt 3, erster Teil). Nächste freie Paketnummer: Kernel r273.
  2. **Wachstrom nach Schienen zerlegt** (`docs/suspend/2026-11-25-odpm-wach-zerlegung.md`). Größter Posten sind **L3M/L4M („IO“) mit ~185 mW**, gespeist über S9M_LLDO3 (220 mW). In deep liegen sie unter 1 mW, und mit USB haben sie nichts zu tun. Als Nächstes herausfinden, was an den IO-Schienen hängt und wovon ihr Verbrauch abhängt.
  3. ULPS-Austritt klären: 2 % scheitern (Datenlanes reagieren nicht auf die erneute ULPS-Anforderung). Erst danach wird `vorarbeit-hiber` übernommen. Den Zweig vorher auf `92299738e` heben; er ändert dieselben DECON-Stellen.
  4. Alltagsbeobachtung mit SICD: Bluetooth-Audio, Kopplung, Touch.

## Stand 2026-11-25 17:57 (Baurechner) – überholt durch 18:27

- **Geflasht Kernel r270** (17:54, Kaltstart geprüft, Rückweg `stock/haupt-r266-g34/`), Gerät r35. Nächste freie Paketnummer Kernel r271, Gerät r36.

- **Vierstundenlauf ohne Kabel (nachgestellt) fertig:** 14 mA je ungestörter Stunde. Die erste Stunde lag wegen 40 WLAN-Ereignissen bei 18 mA, die letzte wegen des Notfall-Einschaltens von USB bei 24 mA. Neuer Bezugswert deep im Alltag: **14 mA**. Android liegt bei 10 mA.
- **Gerät r35 installiert:** Der WLAN-Suspend-Modus folgt dem Display wie Android. Bei Display aus und wachem Gerät kommen 0 statt ~9 Pakete/s an, und es gibt keine WLAN-Weck-Interrupts mehr. Ein Schlafzyklus (deep, RTC) ist geprüft.
- **RAM-Test r269 bestanden** (nicht geflasht, er bringt nur Zähler):
  - idle-ip: 28 Einträge.
  - SICD-Trockenlauf ohne USB: nur 155 Eintritte (3 %). Gesperrt wird er vom **WLAN-PCIe-Link, der zu ~96 % oben ist**.
- **Nächste Schritte:**
  1. ~~WLAN-Link~~ **erledigt 17:57:** Die Ursache war NetworkManagers `dump_station` alle 6 s. Kernel r270 (geflasht) bedient die Abfrage im Suspend-Modus ohne Busweckung. SICD-Trockenlauf jetzt 87 %. **Nächster großer Schritt: echtes SICD** (Vorarbeitszweig `vorarbeit-sicd`, Abnahme `sicd-echt.sh notify/nscode/echt`), auf r270 heben.
  2. **DSIM-Rettung:** Nach einer DSIM-Störung bleibt der DECON in „aus-ohne-reset“ und startet nicht mehr (r269, ULPS-Probe). Die Rettung muss den DECON zurücksetzen. Das betrifft auch den Normalbetrieb.
  3. **ULPS-Austritt:** 1 von 100 scheitert, weil die Datenlanes auf die erneute ULPS-Anforderung nicht reagieren. Ablauf und Zeitgrenzen sind wie in der CAL. Erst nach 1 und 2 klären; bis dahin wird `vorarbeit-hiber` nicht übernommen.
  4. Mit dem Nutzer: Power-Tastendruck aus deep, Touch per Hand, „rmmod + deep“ (zurückgestellt), BC1.2 E0.

## Stand 2026-11-25 13:40 (Baurechner) – überholt durch 17:30

- **Auftrag des Nutzers 13:00: […].** Der Vierstundenlauf lässt sich nicht vorzeitig beenden (USB getrennt, Handy über WLAN von hier nicht erreichbar); er endet ~16:28, der Notfall-Zeitgeber verbindet spätestens ~16:38. Keine weiteren Langläufe; „rmmod + deep“ zurückgestellt.
- **Programmiert und gebaut:** Kernel **r269** (= r267 SICD-Trockenlauf/idle-ip + r268 DSIM-ULPS-Folgen und `ulps-probe` + Korrekturen einer unabhängigen Durchsicht: Rettung nach gescheitertem ULPS-Austritt, ACPM-Zeiger erst nach erfolgreichem Probe, DSIM-idle-ip vor der Bootprüfung, PCIe-Fehlerpfad). Sobald das Handy zurück ist: RAM-Test r269 mit Rettungsmarke, `scripts/sicd-trocken.sh 120 "usb ab"` (zählt nur) und bei Display an `scripts/ulps-probe.sh 100 0` (CMD_LOCK, Befehle nach ULPS); danach passendes Paket zurück. SICD wirklich betreten liegt auf `vorarbeit-sicd` (Schritte 4/7/9), Hibernation-Plan `docs/phase5/2026-11-25-decon-hibernation-plan.md` (Schritte 3–8 offen).
- **Vorbereitet (15:48):** Hibernation Schritt 3 (DSIM-Runtime-PM mit ULPS, Autosuspend 20 ms) auf dem Zweig `vorarbeit-hiber`, nur gebaut. Wird übernommen, sobald `ulps-probe` auf r269 CMD_LOCK = 0 nach dem Austritt zeigt.
- Android-Bezugswerte (`power_profile.xml`): Schlaf 10 mA (wir 15–17 mA), wach im Leerlauf 28,6 mA (wir ~160 mA bei Display aus) – der größere Abstand liegt im Wachzustand.

## Stand 2026-11-25 12:30 (Baurechner) – überholt durch 13:40

- **deep ist Vorgabe** (Gerät r34, Kernel r266). Alltagsweg am Kabel bestätigt: **Stundenlauf 3593 von 3602 s am Stück deep, 33 mA** (Kabel steckt, Lader aus – HSI0 bleibt mit Kabel an; ohne Kabel Bezugswert 15–17 mA). WLAN hat in der Stunde nicht geweckt.
- **Läuft (12:28 bis ~16:30):** Vierstundenlauf im Alltag mit nachgestellt abgezogenem Kabel (`alltag-kabel.sh "deep deep deep deep" 3600 ab`: Gadget gelöst, Rolle none → HSI0 aus; Notfall-Zeitgeber verbindet USB spätestens ~16:38 wieder). Ersatz für den Nachtlauf im Akkubetrieb, ohne dass jemand das Kabel zieht. SSH ist bis dahin weg.
- **Offen mit dem Nutzer:** echter Power-Tastendruck aus deep, Touch per Hand, „rmmod + deep“, BC1.2 E0 (Checkliste `docs/offene-tests.md`).

## Stand 2026-11-25 11:15 (Baurechner) – überholt durch 12:30

- **deep ist Vorgabe** (Gerät r34, geflasht 11:05, Kernel r266). Kaltstart 1/1, Standardweg schläft deep. Notschalter: `/etc/systemd/sleep.conf.d/99-s2idle.conf` mit `MemorySleepMode=s2idle`.
- **Offen mit dem Nutzer:** echter Power-Tastendruck aus deep (Taste als Weckquelle belegt scharfgeschaltet), Touch per Hand, „rmmod + deep“, BC1.2 E0 (Checkliste `docs/offene-tests.md`).
- **Nächste Schritte ohne Nutzer:** Alltagsweg mit deep (läuft 11:10, 15 min), danach Nachtlauf im Alltag; ältere `deep-*.sh` auf Wiederherstellen des Schalters umstellen, wenn sie wieder gebraucht werden.

## Stand 2026-11-25 11:00 (Baurechner) – überholt durch 11:15

- **Geflasht Kernel r266** (10:54, `stock/haupt-r266/`, Gerät r33) = r265 + panfrost wendet nach einem Systemschlaf die G3D-Stufe neu an (BUSD stand sonst nach deep auf 0/0 ≈ 1066 MHz). Kaltstart 1/1. Rückweg `stock/haupt-r265/` + Paket r265. Nächste freie Paketnummer **r267**.
- DVFS nach deep sonst geprüft: CPU-Cluster und MIF in Ordnung (Logbuch 09:50, 10:18). Offen bleibt nur, ob TPU nach deep dasselbe Muster hat (TPU unbenutzt, das TPU-Plugin der Firmware stellt beim Einschalten selbst her).
- Die offenen Punkte mit dem Nutzer (Checkliste `docs/offene-tests.md`) und Gerät r34 (deep als Vorgabe) gelten unverändert (Stand 09:50).

## Stand 2026-11-25 09:50 (Baurechner) – überholt durch 11:00

- **Geflasht Kernel r265** (09:41, `stock/haupt-r265/`, Gerät r33) = r264 + CPD im Betrieb hinter Schaltern (Vorgabe aus). Kaltstart 1/1. Rückweg `stock/haupt-r264/` + Paket r264. Nächste freie Paketnummer **r266**.
- Erledigt seit 08:55: Touch-Nachmeldung am Gerät belegt; Gerät r33 abgenommen (auch Abbruchfall); CPD im Betrieb gemessen – stabil, aber wach kein messbarer Gewinn (Schalter bleiben aus); BC1.2 A0 gelesen (CDP am Rechnerkabel).
- **Offen, nur mit dem Nutzer** (Checkliste `docs/offene-tests.md`, Abschnitt „Schlafstrom S.2.3 / Touch“): Touch nach Display aus/an und nach deep, **Power-Taste aus deep** (letzte Voraussetzung für deep als Vorgabe), „rmmod bcmdhd4389 + deep“, BC1.2 E0 am A→C-Kabel/USB-A-Netzteil.
- **Danach:** deep zur Vorgabe machen – **Gerät r34 ist gebaut** (pmaports `959ebc96ab`, Patch 0213: `MemorySleepMode=deep`, Kernel-Zeile `mem_sleep_default=deep` und `exynos_pmu.gs101_deep=1`), **erst nach bestandenem Power-Taste-Test installieren**. Weil sich die Kernel-Zeile ändert: `apk add` r34, dann die neu erzeugten `/boot`-Abbilder wie einen Kernel per `dd` flashen (Kaltstart-Rettung mit den r265-Abbildern scharf), Kaltstart prüfen. Danach ist ein bloßes `systemctl suspend` (auch `aufwach-loop.sh`) deep; s2idle-Tests brauchen dann einen Drop-in `MemorySleepMode=s2idle`. Anschließend Nachtlauf im Alltag; BC1.2-Zweig nur, wenn E0 den Rp-Default-Befund bestätigt.

## Stand 2026-11-25 08:55 (Baurechner) – überholt durch 09:50

- **Geflasht Kernel r264** (08:47, `stock/haupt-r264/`, Paket r264, Gerät **r33**) = r263 + UFS-Teiler über deep gesichert. Kaltstart 1/1. Rückweg `stock/haupt-r263/` + Paket r263. Nächste freie Paketnummer **r265**.
- **deep-Bezugswert 15–17 mA** (Stundenlauf r263: 17 mA). Schienen-Zerlegung auf r263: Akku 18 mA, Bucks ~70 mW – **der Rest ist erklärt**; weiteres Sparen nur über die LLDO-/Speicher-/CPU-Schienen (Nachtrag 2026-11-25 in `2026-11-24-odpm-deep-zerlegung.md`).
- **BL2-Warmstart nach deep** verstellt CMU-Werte, die ABL/Linux nach dem BL2 gesetzt hatten: PERIC-USI-Teiler (r262) und UFS-Teiler (r264) gesichert, sonst keine Treffer (`2026-11-25-bl2-warmstart-cmu.md`).
- **Offen:** (1) Touch-Nachmeldung als Panel-Folger (r263) am Gerät noch nicht durchlaufen – bei späteren Starts auf „Panel nachträglich angemeldet“ achten; (2) mit dem Nutzer: echte Berührung nach Display aus/an und nach deep, Power-Taste aus deep, „rmmod bcmdhd4389 + deep“, BC1.2-Kabeltests; (3) deep zur Vorgabe machen (Gerätepaket: `MemorySleepMode=deep`, `exynos_pmu.gs101_deep=1`) – Voraussetzungen jetzt bis auf das Wecken per Power-Taste erfüllt; (4) Gerät r33: Abbruchfall (gescheitertes deep → kein s2idle-Ausweichen) noch ungeprüft; (5) Zweige BC1.2 und CPD (auf r263 gehoben) bauen und abnehmen.

## Stand 2026-11-25 06:50 (Baurechner) – überholt durch 08:55

- **Geflasht Kernel r263** (06:43, `stock/haupt-r263/`, Paket r263, Gerät r32) = r259 + Touch-Schlafablauf wie ftm5 und SPI-Autosuspend 0 ms (r260), SLG auf `system_dfl_wq` (r261), **PERIC-Takt-Teiler über deep gesichert** (r262), Panel-Folger nachträglich (r263). Kaltstart 1/1. Rückweg `stock/haupt-r259/` + Paket r259. Nächste freie Paketnummer **r264**.
- **Touch-SPI-Störung geklärt:** nach SYS_SLEEP stehen die USI-Teiler von CMU_PERIC0/1 auf 0, der Linux-Cache auf den alten Werten (Logbuch 05:34 und 06:12; Nachtrag in `2026-11-24-touch-spi-quellenanalyse.md`). Damit ist auch der Weg zu „deep als Vorgabe“ wieder offen.
- **Nächste Schritte:** ~~(a) Stundenlauf deep auf r263~~ erledigt 07:44: 17 mA, Touch danach in Ordnung; ~~(b) Gerät r33~~ installiert 06:47, s2idle 3/3 und deep in Ordnung (Abbruchfall noch ungeprüft); neu: UFS-Teiler `HSI2_UFS_EMBD` nach deep ÷3 statt ÷4 (Logbuch 07:44, Quellenprüfung läuft); Schienen-Zerlegung r263 läuft (07:48); (c) mit dem Nutzer: echte Berührung nach Display aus/an und nach deep, Power-Taste aus deep, „rmmod bcmdhd4389 + deep“, (d) prüfen, ob weitere CMUs (HSI2, MISC) Teiler über deep verlieren – `peric-teiler.py` auf andere Blöcke erweitern, nur lesend und nur bei eingeschalteter Domäne. ~~(e) WARN „PCI PM: State of device not saved by dhdpcie_pm_suspend“~~ geklärt 06:55: seit S.1 bekannt, Android-gleich und harmlos (bcmdhd sichert in eigenen Puffer, Logbuch 06:12).

## Stand 2026-11-25 05:40 (Baurechner) – überholt durch 06:50

- **Geflasht Kernel r259** (05:29, `stock/haupt-r259/`, Paket r259, Gerät r32): Kamera-PMIC SLG51000 nur bei Zugriff versorgt wie Google, TCXO-Prüfung, bcmdhd cpuhp- und MAC-Fix. **deep 15 mA** (2 × 1810 s, je 8 mAh, gültig) gegen 43 mA Bezugswert: ~105 mW gespart, der bisher ungeklärte Rest (~110 mW) ist damit fast ganz erklärt. Kaltstart 1/1, cpuhp-Fix am Gerät belegt. Rückweg `stock/haupt-r258/` + Paket r258. Nächste freie Paketnummer **r262**.
- **Neuer Bezugswert deep: 15 mA** (≈ 57 mW). Als Nächstes eine Stunden- bzw. Nachtmessung auf dem geflashten r259 zur Bestätigung (der 1-mAh-Zähler löst bei 30 min nur ±2 mA auf) und die Zerlegung des Rests neu (`tools/odpm/odpm.py`, `scripts/odpm-schlaf.sh`) – der verbleibende Rest außerhalb der PMIC-Messer ist jetzt klein.
- **Gebaut, ungetestet: Kernel r261** (= r260 Touch-Schlafablauf wie ftm5 und SPI-Autosuspend 0 ms + SLG51000-Abschaltung auf `system_dfl_wq`), ersetzt r260 im Abnahmeplan unten (Punkt 5). Gerät **r33** weiter offen.
- WLAN-Wecker: deep-Läufe werden öfter von WLAN geweckt (WAKEUP_STAT 0x20, z. B. nach 15 s, 105 s, 774 s) – Wecken durch Netzverkehr ist gewollt (ntfy), stört aber die Messung; einmal danach kurz „Network unreachable“ bei verbundenem WLAN (Roaming/Neuverbindung, beobachten).

## Weitere vorbereitete Zweige im Kernel-Repo (2026-11-25, nur kompiliert, Vorgabe aus)

- `vorarbeit-bc12` (Worktree `linux-wt-bc12`, seit 2026-11-25 07:10 auf r263 `f368d3f5e`): `30187068a` + `5fa9a8da5` (vorher `d1f92d84c` + `d7938bb57` auf r260) – BC1.2-Auswertung des MAX77759 wie Androids bc_max77759 (Vendor-Alert, Netzteil `usb`), Stromwahl wie Androids usb_psy (Rp-Wert, sonst SDP 100 mA/CDP 1,5 A/DCP 0,5→1,5 A), Lader nimmt bei tcpm-0 das `usb`-Netzteil; Schalter `tcpci_maxim.bc12` (Vorgabe 0), DT `usb-psy-name = "usb"` an dwc3. Abnahme zuerst lesend (E0/A0 im Bericht `docs/vorarbeit/2026-11-24-usb-bc12-hsi0-rest.md`), dann mit dem Nutzer (Kabel umstecken).
- `vorarbeit-cpd` (Worktree `linux-wt-cpd`, seit 2026-11-25 07:10 auf r263): `8538ae656` (vorher `d1873d6d8`) – Trockenlauf `exynos_pmu.gs101_cpd_zaehlen=1` (debugfs `gs101-cpupm/time_in_state`) und CPD im Betrieb `exynos_pmu.gs101_cpd_betrieb` (Bitmaske Cluster 1/2, Vorgabe 0) wie Androids exynos-cpupm, ohne SICD. Abnahme: erst Zahlen, dann Cluster 2.

## Abnahmeplan für den Morgen (2026-11-25), Stand 2026-11-24 23:35

Gebaut (pmbootstrap-Paketordner): Kernel **r258** (PCIe prepare/complete, SPI-Abbruch), **r259** (= r258 + SLG51000 nur bei Zugriff, TCXO-Prüfung, bcmdhd cpuhp- und MAC-Fix), **r260** (= r259 + Touch-Schlafablauf wie ftm5, SPI-Autosuspend 0 ms), Gerät **r33** (SuspendState=mem, wakeup_count). Kernelbaum: r259 = `c9fe5205f`, r260 = `27069e25b` (Einzelcommits gesichert in den Zweigen `sicher-vor-r259-r260`, `sicher-r260-einzeln`). Nächste freie Paketnummer **r261**.

Jeweils einzeln, mit Rettungsmarke und „USB eingerichtet“ abwarten; nach Bestehen flashen, Kaltstart prüfen:
1. ~~Dauerprobe auswerten~~ **erledigt 03:35:** deep 5 × 1 h: 48/43/43/42/43 mA, alle gültig, kein Neustart, WLAN und Link in Ordnung, 0 Fehlerzeilen; s2idle zweimal vorzeitig geweckt (130/137 mA, ungültig). Logbuch 2026-11-25 03:35.
2. ~~r258~~ **erledigt, geflasht 03:49:** s2idle 3/3, deep 309 s gültig, 0 Fehlerzeilen, 0x3EC4 = 0 bei Link aus, Kaltstart 1/1 (Logbuch 03:36).
3. ~~Vor r259 lesend~~ **erledigt 03:55:** „dhd“ sitzt auf Platz 207, `CPUHP_AP_ONLINE_DYN` = 191 (`mm/writeback`) – Googles Entladecode entfernt also den falschen Zustand; belegt ohne `rmmod` (Logbuch 03:55).
4. ~~r259~~ **erledigt, geflasht 05:29:** Kameras 3/3 mit 30 fps, SLG schaltet ab (`an_aus`), s2idle 3/3, deep 300 s 23 mA und 2 × 30 min je 15 mA, Kaltstart 1/1, cpuhp nach `rmmod` ohne „dhd“, 191 bleibt (Logbuch 03:55, 04:24, 05:28). Ursprünglicher Plan: wie 2.; zusätzlich alle drei Kameras (`scripts/kamera-sensor.sh`), danach nach >1 s `cat /sys/bus/i2c/devices/*-0075/an_aus` → „Zustand aus“; `dmesg | grep -i slg`. Mit dem Fix: hotplug/states nach `rmmod` ohne „dhd“, dann `modprobe` – Neustart vor deep erst entfallen lassen, wenn r259 geflasht ist. Kamera tot → Kaltstart (Latch, K.1) und `slg51000_regulator.immer_an=1`.
5. ~~r261~~ **erledigt als r263, geflasht 06:43** (r261 fiel nach deep durch – Touch-SPI tot durch verlorene PERIC-Teiler; behoben in r262, Folger-Wettlauf in r263). Ursprünglicher Plan: RAM (nur mit Bildschirm-Bedienung sinnvoll, also wenn der Nutzer da ist oder per `wlr-randr`/dpms): Touch nach Display aus/an (evtest auf event1), Journal „Sense OFF“, bei Display aus keine fts-IRQs in `/proc/interrupts`, `10d40000.spi/power/runtime_status` = suspended kurz nach Berührung, s2idle 3/3 und deep mit Touch danach, Ton (spi13) und GPS. Notschalter `fts_touch_spi.immer_an=1`.
6. **Gerät r33** installieren (nach r259 oder r260): Alltagsweg Display aus → deep (Drop-in), Abbruchfall: kein „suspend entry (s2idle)“ nach gescheitertem deep.
7. Mit dem Nutzer: […] auf r259+ (Abnahme cpuhp-Fix, Schlafstrom ohne WLAN-Chip), Power-Taste aus deep.

## Nachtrag 2026-11-24 23:25 (Baurechner) – Vorarbeit während der Nacht-Dauerprobe

- **Quellenanalysen** (nur gelesen, Berichte in `docs/vorarbeit/`): Schlafstrom-Rest außerhalb der PMIC-Messer, Touch-Schlafpfad, Leerlauf CPD/SICD/DVFS, USF-Registry/Sensoren, Bluetooth-Stromsparen, USB/BC1.2/HSI0-Rest, Wecken aus deep als Vorgabe, kleine Posten; PCIe-Restpunkte läuft noch.
- **Gebaut noch nichts Neues; vorbereitet (ungetestet, alles nach der r258-Abnahme):**
  - Kernel `linux-k4`: `f20a1bba5` + `6d4523bd8` Kamera-PMIC SLG51000 nur bei Zugriff versorgt wie Googles slg51000-core (1 s Frist, Ein-/Ausschaltfolge wie Google, Spannungen nach dem Einschalten zurück; Notschalter `slg51000_regulator.immer_an=1`, Zähler `/sys/bus/i2c/devices/*-0075/an_aus`). **Abnahme:** alle drei Kameras (`scripts/kamera-sensor.sh`), danach `an_aus` = aus; Risiko: der Chip latcht bei falscher Folge bis zu einem Kaltstart (K.1) – dann Kamera tot, Rest unberührt.
  - Kernel (Agent, läuft): Touch-Schlafablauf wie Androids ftm5 (Sense off/IRQ aus/Pins bei Display aus über `drm_panel_follower`), SPI-Autosuspend 0 ms und USI-Neueinrichtung im System-Resume wie Android – Hauptkandidat für die Touch-SPI-Störung vom 23.11.
  - bcmdhd `41d876c` + `f1a3014`: MAC-Änderung bei heruntergefahrener Schnittstelle merken und beim Hochfahren anwenden (Zufalls-MAC per NetworkManager möglich; scheitert das Anwenden, schlägt das Öffnen fehl). Ändert ohne NM-Einstellung nichts; `wifi.cloned-mac-address=stable` entscheidet der Nutzer. Export per `scripts/export-bcmdhd.sh` beim nächsten Kernelbau.
  - Gerät **r33** (pmaports `819d7f5bbb`, Patch 0205, nicht gebaut): `SuspendState=mem` (kein stilles Ausweichen auf s2idle, Einschlafdienst versucht nach 20 s erneut) und `wakeup_count` zurückschreiben wie libsuspend.
- **Zurückgestellt:** Lader-Interrupt gpa8-3 als Weckquelle (Android `max77759_charger.c:3171`): Androids Maske (AICL, CHGIN, WCIN, BAT, THM2; INSEL, SYS_UVLO1/2, STA_TO, STA_DONE) weicht von den im Mainline-Lader angeforderten ab (zusätzlich CHG, INLIM, STA_CC, STA_CV) – ohne Angleichung weckte das beim Laden öfter als Android.
- **Auffällig aus der USB-Analyse (am Gerät prüfen):** `pd-disable` im DT (nur 5 V, Android 9 V/PPS); an Rp-Default (A→C-Kabel) meldet tcpm 0 mA und der Mainline-Lader schaltet ab (`max77759_charger.c:620–631`) – laut Code lädt das Handy dort nicht.

## Stand 2026-11-24 21:36 (Baurechner) – zuerst lesen

- **Geflasht Kernel r257** (21:32, `stock/haupt-r257/`, Paket r257) = r256 + CPD/SICD nur in der s2idle-Schleife. Nächste freie Paketnummer: **r258**. Rückweg `stock/haupt-r256/` + Paket r256. **Nacht-Dauerprobe läuft seit 21:35** (5 × deep 3600 s + 1 × s2idle 3600 s, Ergebnis `/var/tmp/hsi0-strom.log`).
- **Kernel r258 gebaut, ungetestet** (Befunde der Code-Durchsicht: PCIe `.prepare`/`.complete` wie Android, SPI-Abbruch nach Fehler; Logbuch 21:37). Nach der Dauerprobe: RAM-Abnahme (s2idle, deep), dann flashen. Nächste freie Paketnummer danach **r259**.
- Davor: Kernel r256 (20:28, `stock/haupt-r256/`, Paket r256, Gerät r32) = r253 + PCIe-Schlaf-Rückrufe wie Android (`resumed_phydown`, r254) + SPI-Fehlerzweig wie Android (r255) + USI-Neueinrichtung im SPI-Runtime-Resume wie Android (r256). Nächste freie Paketnummer: r257.
- **Touch-SPI-Störung:** Quellenanalyse in `2026-11-24-touch-spi-quellenanalyse.md`. Ursache nicht belegt; USI-Neueinrichtung im Runtime-Resume seit r256 umgesetzt, SICD-Fenster seit r257 geschlossen; Ursache der Störung weiter unbelegt (idle-ip bzw. `in_s2idle` früher löschen). Beim nächsten Auftreten die dort genannten Daten sichern.
- **Zuerst mit dem Nutzer am Handy:** Test „`sudo rmmod bcmdhd4389`, dann `hsi0-strom.sh 300 deep-aus`“ – bisher hing das Handy dabei (Power ~30 s). Kommt es zurück, ist der Hänger behoben und der Schlafstrom ohne WLAN-Chip messbar (Anteil des Chips am Rest von ~110 mW).
- **Rest ~110 mW, ausgeschlossen:** Modem (PS_HOLD gpa9-5 = 0, aus), Modem-PCIe-PHY (isoliert), Bluetooth/Verstärker/Haptik (im Leerlauf suspendiert). Weiter offen: Verbraucher direkt an BB_HLDO/VSYS (WLAN-Chip im Schlaf, UWB, NFC, Titan, Anzeige).

- **Geflasht Kernel r253** (18:47, `stock/haupt-r253/`, Paket r253, Gerät r32) = r251 + **bcmdhd mit `DHD_PCIE_RUNTIMEPM` wie Google** (WLAN-Bus nach 0,5 s Leerlauf in D3, Link aus; Plan Schritt 8 erledigt). Wach 201,8 mA (L1ss allein 203,5 mA) – der WLAN-Chip kostet wach nichts Messbares mehr, mehr ist hier nicht zu holen. Abnahme und Kaltstart 3 von 3 in Ordnung, Logbuch 18:07–18:55. Rückweg `stock/haupt-r251/` + Paket r251. Nächste freie Paketnummer: **r254**.

- **Geflasht Kernel r251 + Gerät r32** (16:39, `stock/haupt-r251/`, Paket r251): r248 + **ASPM L1/L1-Substates am WLAN-PCIe-Link wie Android** (`pcie_gs101.l1ss=1` und `pcie_aspm=off` auf der Kernel-Zeile). Der WLAN-Chip kostet wach nichts Messbares mehr: **203,5 mA gegen 281 mA** (10 min, Lader aus, Display aus). Durchsatz unverändert (41–50 gegen 43–46 Mbit/s), deep und s2idle in Ordnung, Kaltstart 4 von 4. Rückweg `stock/haupt-r248/` + Paket r248. Nächste freie Paketnummer: **r252**.
- **Lehre:** Für gs101 ist Androids PCIe-Treiber `quellen/soc/gs/drivers/pci/controller/dwc-whi/`, nicht `dwc/` (Zuma). Der vermeintliche Link-Tod mit L1ss war ein Softwarefehler bei uns (`link_up` ohne Recovery-Zustände), Logbuch 15:55.
- **Stunden-Lauf deep auf r251 mit L1ss: 43 mA** (3610 s, 44 mAh, gültig; Bezugswert r248: 44 mA) – L1ss ändert den Schlafstrom nicht, kein Rückschritt; WLAN und Link danach in Ordnung.
- **Geprüft 18:06 (nur gelesen):** PMU `TCXO_BUF_CTRL` 0x3C10 = 0xf0f (Androids Maske 0x40C erfüllt); PHY des ungenutzten Modem-PCIe-Kanals isoliert (PMU 0x3EC0 = 0) wie nach Androids `resumed_phydown`; ATU je Zugriff statt einmal je Link-Aufbau = Mainline-Rahmen, bewusst so gelassen.
- **Offen dazu:** Alltagstest (WLAN über Stunden, Wecken per ntfy); Hänger „Chip stromlos + deep“ (Androids `resumed_phydown` ab r254 portiert, Test offen); ~~`DHD_PCIE_RUNTIMEPM`~~ (erledigt r253; Android schaltet den Link nach 0,5 s Leerlauf ganz ab) – Plan Schritt 8.
- **Akku-Messchip weckt aus deep** (`max170xx_battery`, IRQ gpa9-3; heute nach 326 s, 690 s, 980 s bei 96–100 %): laut Quellen wie Android (dort Weckquelle, Meldung je 1 % Ladestand; unser Treiber setzt dieselbe ±1-%-Schwelle). Kein Fehler, aber Messläufe nicht direkt nach dem Abschalten des Laders bei fast vollem Akku starten. `hsi0-strom.sh` wiederholt einen vorzeitig geweckten Lauf einmal – vom Rechner aus sieht das wie ein Hänger aus (bis zu doppelte Laufzeit abwarten).
- Die Punkte des Stands 12:25 darunter (Rest ~110 mW, Touch-SPI, Modem) gelten weiter.

## Stand 2026-11-24 12:25 (Baurechner) – überholt durch 16:50

- **Handy hängt seit 11:14** (deep-Lauf mit entladenem WLAN-Modul – bekannte Falle „Chip stromlos vor dem Schlaf“); Nutzer muss Power ~30 s halten. Danach: `/var/tmp/hsi0-strom.log`, `bldr-log.py alles` sichern, Paketstand prüfen (geflasht r248 + Paket r248).
- **WLAN-Chip kostet wach 75 mA** (272 gegen 196 mA, `scripts/strom-mittel.py`): kein ASPM am PCIe-Link. **Kernel r249 gebaut, ungetestet:** ASPM L1/L1-Substates wie Android hinter `pcie_gs101.l1ss` (Vorgabe aus), Plan und Abnahme `docs/wlan/2026-11-24-pcie-l1ss-portierungsplan.md` (Abschnitt 7). Reihenfolge: Vorprüfung nur lesend (Schritt 0) → r249 aus dem RAM mit Schalter aus → Kernel-Zeile `pcie_aspm=off` → Schalter an, A/B am Akkustrom. Nächste freie Paketnummer **r250**. Gerätepaket **r31** gebaut (Kernel-Zeile `pcie_aspm=off`), noch nicht installiert.
- **PMIC-Freigaben wie Android oder darunter**; belastbar an Bucks ~71 mW, Rest zur Akku-Bilanz ~110 mW (Nachtrag in `2026-11-24-odpm-deep-zerlegung.md`). Ob das Modem versorgt ist, ist ungeprüft (Pins im HSI1-Pinctrl, nicht gefahrlos lesbar).

- **Stunden-Lauf deep mit HSI0 aus durchgelaufen** (r248 geflasht, 09:57–10:58, AoC, WLAN, Lader aus): **44 mA** (45 mAh in 3610 s, ≈ 190 mW), kein Neustart, Link und WLAN danach in Ordnung, keine SPI-Fehler. Neuer Bezugswert (vorher 64 mA mit HSI0 an, r224).
- **Geflasht Kernel r248** (09:27, `stock/haupt-r248/`, Paket r248, Gerät r30) = r246 + debugfs `gs101-meter` (PMIC-Leistungsmesser, r247) + PCIe1-Schienen L17M/L19M wie Android dauernd an und vom PMIC geschaltet (r248). Rückweg `stock/haupt-r246/` + Paket r246 (`~/kt/`). Nächste freie Paketnummer: **r249**.
- **Reset vom 23.11. 23:27** (Einschlafen in deep, HSI0 aus): Grund `APM_CPU_WDTRESET`. Mit 600 s und Gerät r30 nicht nachstellbar. Einziger gefundener Unterschied: der Touch-SPI-Bus (`fts spi1.0: SPI transfer failed: -5`, `TX overrun`) war seit einem Aufwachen um 23:19:36 dauerhaft gestört. **Offen:** Ursache der SPI-Störung (Quellen `spi-s3c64xx`, `fts`; Journal des Starts liegt auf dem Handy) und ob sie den Reset auslöst (der Ablauf „Touch-Interrupt beim Einschlafen, Auslesen nach dem Aufwachen“ kam viermal ohne Fehler vor und erklärt sie nicht; Ausschnitt `2026-11-23-touch-spi-stoerung-journal.txt`); der Stunden-Lauf (3600 s) lief am 24.11. auf r248 ohne Störung durch – der Reset trat bisher nur zusammen mit der SPI-Störung auf.
- **PCIe-Link nach deep tot** (r246, 1 von 6 Läufen, WLAN bis `rmmod`/`modprobe bcmdhd4389` weg): das Regler-Aufräumen nahm die PCIe1-Schienen 24 ms vor dem Link-Training weg. Seit r248 wie Android (7 von 7 in Ordnung – Behebung nicht bewiesen, weiter beobachten: `dmesg | grep "kein Link"`).
- **Schlafstrom nach Schienen** (`tools/odpm/odpm.py`, `scripts/odpm-schlaf.sh`, Ergebnis `docs/suspend/2026-11-24-odpm-deep-zerlegung.md`): Bucks ohne Buck-Boost zusammen ~99 mW; der Kanal **BB_HLDO** zeigt 174 mW, ist aber laut Gegenprobe (UFS-Last) **nicht belastbar** (großer Offset). Belastbar: Akku-Bilanz ≈ 190–200 mW, davon ≈ 80–90 mW Rest für BB_HLDO und alles außerhalb der PMIC-Bucks.
- **Weiter so:**
  1. Rest von 80–90 mW eingrenzen: Differenzmessungen am Ladungszähler über lange Fenster (WLAN-Chip aus, AoC aus …); Verbraucher an BB_HLDO und an der Systemschiene finden (Schaltplan-Namen, REA) und Androids Schlafzustand dafür.
  2. Touch-SPI-Störung nach dem Aufwachen klären (Stunden-Lauf erledigt: 44 mA). Beim nächsten Auftreten sichern: `clk_summary`, `runtime_status` von spi1, `pinmux-pins` (nur PERIC), Journal.
  3. Kleine Posten aus der Zerlegung (Touch L25M/L26M im Schlaf, „unused“-LDOs L3S/L5S/L12S, UWB, NFC, S2S_VDD_G3D) – jeweils erst Androids DT/Treiber lesen.
  4. Mit dem Nutzer und übrige Posten wie im Abschnitt vom 2026-11-23 22:25 (Kabeltest, Nachtlauf ohne Kabel, Ledger-Rest HSI0, USF-Registry, PCIe Rang 8, CPD/SICD-Plan `2026-11-24-cpd-sicd-leerlauf-plan.md`).
- **Merke für RAM-Tests:** Nach dem RAM-Start mit Marke erst „USB eingerichtet“ von `oriole-testboot` abwarten (150 s), bevor ein Test das USB-Gadget löst – sonst startet der Dienst das Handy neu.

## Nachtrag 2026-11-24 07:30 (Laptop `x1`) – überholt durch den Stand 09:50 darüber

- **Reset beim Einschlafen in deep mit HSI0 aus** (2026-11-23 23:27:42, Stunden-Lauf `scripts/hsi0-strom.sh 3600 "deep-aus deep-an"`, r246 + Gerät r30): letzte Journalzeile `PM: suspend entry (deep)`, davor `fts spi1.0: SPI transfer failed: -5`. Handy startete von selbst neu und ist in Ordnung (r246 geflasht + Paket r246, Ladegerät an). Kein Messwert, Ursache offen (Logbuch 23:27). **Vor „deep als Vorgabe“ und vor dem Nachtlauf ohne Kabel klären:** nachstellen mit `fship.py clear` vorher und `bldr-log.py alles` nachher; prüfen, ob es an HSI0 aus, an der langen Weckzeit oder am Hook r30 hängt (erst Quellen/Protokoll, keine Versuchsreihe).
- **Kernel r247** (= r246 + debugfs `gs101-meter` für die PMIC-Leistungsmesser, pmaports `42980c3a1b`, Patch `0191`) ist auf dem Baurechner gebaut, **noch nie gestartet**. Nächster Schritt: RAM-Test, dann `tools/odpm/odpm.py` (ungetestet) – Schlafstrom 53 mA nach Schienen zerlegen.
- Nächste freie Paketnummer: r248.

## Stand 2026-11-23 22:25 (Laptop `x1`) – gilt vor der Übergabe darunter

- **Kernel r246 geflasht** (22:16, `stock/haupt-r246/`, Paket r246) = HSI0 Schritte 1–8: Die Energiedomäne HSI0 (USB) wird wie bei Android verwaltet. Ohne Datenrolle am Typ-C-Port ruhen dwc3-Kern, Glue, PHY und CMU_HSI0 nach ~5 s, die Domäne geht aus und mit ihr die vier USB-Schienen L7M–L10M; beim Stecken ist USB nach 2–3 s da; im Systemschlaf mit gestecktem Kabel bleibt die Domäne an. Rückweg `stock/haupt-r245/` + Paket r245 (in `~/kt/`).
- **Gemessen (je 10 min, Richtwerte, `docs/suspend/2026-11-23-hsi0-strom-r245-r246.txt`):** mit abgeschalteter Domäne deep 70 → 53 mA (r245) bzw. 76 → 53 mA (r246), s2idle 177 → 135 mA bzw. 171 → 129 mA; die Schienen bringen nichts Messbares zusätzlich.
- **Gerätepaket r30:** Schlaf-Hook wartet wie Androids libsuspend auf ruhende Weckquellen – bcmdhd lehnte das Einschlafen sonst nach einem empfangenen Paket ab und deep wurde zu s2idle (Logbuch 22:21–23:30).
- **Geprüft:** Aus/An der Domäne über 10× (simuliert, `scripts/kabel-sim.sh`), s2idle und deep bei abgeschalteter Domäne, deep/s2idle mit Kabel, Kameras, Kaltstart nach dem Flashen (r245 5 von 5, r246 4 von 4).
- **Notschalter (Kernel-Zeile):** `exynos_pm_domains.hsi0_immer_an=1` (Domäne nie aus), `exynos_pm_domains.hsi0_schienen=0` (Schienen nie aus), `dwc3_exynos.gs101_rpm=0` (dwc3 ruht nie); zur Laufzeit `echo on > /sys/bus/platform/devices/11110000.usb/power/control` (und `soc@0:usb@11110000`).
- **Rechner:** Baurechner vom Laptop über `ssh -i ~/.ssh/baurechner user@192.0.2.1`. `linux-k4` `haupt-r193` und pmaports `local/e2-aoc` = r246, Patches bis `0189` exportiert. Nächste freie Paketnummer: r247.
- **Werkzeuge:** `scripts/kabel-sim.sh` (Kabel ab/an ohne Hand am Kabel), `scripts/kabel-rpm.sh` (geführter Kabeltest mit Taschenlampe), `scripts/kabel-log.sh`, `scripts/kaltstart-rettung.sh` (Selbstrettung für Kaltstart-Tests, auch für einen frisch geflashten Kernel), `scripts/hsi0-strom.sh` (Schlafstrom Domäne an/aus mit Gültigkeitsprüfung).
- **Weiter so:**
  1. **Mit dem Nutzer:** echter Kabeltest auf r246 (`scripts/kabel-rpm.sh`: nach dem Ziehen `rpm=ssss` und `hsi0 off-0`, nach dem Stecken USB), auch ein reines Ladegerät; Nachtlauf ohne Kabel.
  2. HSI0 Schritt 9: Abweichungen von Android ins Ledger (5 s Nachlauf statt sofort; Ladegerät ohne Daten hält HSI0 an, weil BC1.2 fehlt; PLL_USB ohne Software-Schalten; Schienen-Gerät ohne `power-domains`), Kandidat C1 der Bestandsaufnahme mit HSI0 aus erneut prüfen; offen daraus: BC1.2, INT-PM-QoS ≥ 200 MHz bei aktiver Rolle.
  3. Übrige Posten der Bestandsaufnahme (USF-Registry Rang 2, PCIe 8 – dazu die alte `pci_pm_suspend`-Warnung und das gelegentliche `dhdpcie_pci_suspend returns -1`, das deep auf s2idle ausweichen lässt –, CPD/SICD 9, DVFS 10).
  4. Offen beim Nutzer wie unten (Ton seit r217, glmark2, Power-Taste aus deep, deep als Vorgabe).

## Übergabe 2026-11-23 16:15 (Baurechner → zuhause) – aktueller Stand

### Handy
- **Geflasht Kernel r226**, Kernelpaket r226, Gerätepaket r29, normal gestartet; `oriole-audio` und `oriole-aoc-registry` aktiv, WLAN verbunden. Schalter `gs101_deep` aus, kein Drop-in, keine Marke `/var/lib/oriole-testboot`.
- Tiefschlaf (von Hand eingeschaltet) schaltet MIF ab, auch mit AoC: **64 mA** (Stunden-Messung r224, AoC, WLAN, Kabel). Vorgabe im Alltag ist weiter s2idle.
- In `~/kt/` auf dem Handy: `linux-postmarketos-gs101-7.3-r226.apk`, `…-r229.apk`, `device-google-oriole-6-r29.apk`, Skripte (`deep-ohne-aoc.sh`, `abnahme.sh`, `aufwach-loop.sh`, `fship.py`, `bldr-log.py`, `acpm-flexpmu.py`, `aoc-debug.py`), Messskripte in `/var/tmp/` (`s2-mess.sh`, `deep-eh-mess.sh`, `lader.py`).

### Rechner (Baurechner `baurechner`)
- Hauptrepo `main` gepusht. pmaports `local/e2-aoc` `d077477c30` = **Kernel r229 (ungetestet!) + Gerät r29**, sauber, Patches exportiert (`patches/pmaports/`). Kernel-Worktree `linux-k4` Zweig `haupt-r193` `e6803c087`, sauber.
- Abbilder: `stock/haupt-r226/` (geflasht), `stock/haupt-r229/` (ungetestet, aus dem Paket r229). Von zuhause holen: `scp user@192.0.2.1:Projekte/Pixel6/stock/haupt-r229/*.img …`.
- Pakete: `~/.local/var/pmbootstrap/packages/edge/aarch64/` (Kernel r226, r229; Gerät r29).

### Wo es weitergeht
1. **r229 aus dem RAM testen** (HSI0 Schritte 2/3: `cmu_hsi0` mit Runtime-PM in `pd_hsi0`; die `*-supply` an `pd_hsi0` sind wieder entfernt). Ablauf mit Selbstrettung:
   `sudo apk add --no-network --allow-untrusted ~/kt/linux-postmarketos-gs101-7.3-r229.apk` → `sudo touch /var/lib/oriole-testboot; sync` → Bootloader → `fastboot stage vendor_boot.img && fastboot boot boot.img` (aus `stock/haupt-r229/`). Kommt binnen 150 s kein USB zustande, startet das Handy hart neu in den geflashten r226 – **dann sofort das Paket r226 zurückspielen und noch einmal neu starten** (sonst passen die Module nicht: Bildschirm dunkel, `greetd`-Schleife).
   Abnahme: `pm_genpd_summary` (`hsi0 on`), `11000000.clock-controller` Runtime-Status, `abnahme.sh 1`, `deep-ohne-aoc.sh` (`sleep_mif=1`), `aufwach-loop.sh 2`.
2. Danach HSI0 Schritte 4–9 nach `docs/suspend/2026-11-21-hsi0-portierungsplan.md` (PHY, Glue mit Runtime-PM, wirklich schalten, Regler über ein eigenes Gerät wie Androids `exynos-pd-hsi0` – **nicht** als `*-supply` an `pd_hsi0`). Kabel ab/an lässt sich über `/sys/class/usb_role/*/role` nachstellen (Skript mit Selbstrückstellung).
3. Übrige Posten der Bestandsaufnahme `docs/suspend/2026-11-21-android-kernel-bestandsaufnahme.md`: echte USF-Registry laden (Rang 2), PCIe (8), CPD/SICD im Leerlauf (9), DVFS (10).
4. Offen beim Nutzer: Höreindruck Ton seit r217, glmark2, Wecken per Power-Taste aus deep, Nachtlauf, Entscheidung „deep als Vorgabe“, Entscheidung HSI0 bei gestecktem Kabel im Schlaf (Plan Schritt 7).

### Was seit der letzten Übergabe (2026-11-14) erledigt ist
r217 TDM-Pfad nur bei Wiedergabe · r218 Absturzbericht lesbar · r219 Domäne EH aus (Ursache des deep-Resets) · r220 Sensor-Versorgung wie Android · r221/r222 Googles AoC-Kanal-/Zeichen-/Steuertreiber (Schlafmeldung an USF) · Gerät r26 USF-Registry-Marke · r223 PMIC-Schlafsteuerung · r224 `lpm_init` · r225 PDN-Pins, Früh-Aufwach-Erkennung · r226 Domäne HSI0 angelegt (immer an) · Gerät r27–r29 Hardware-Watchdog und Selbstrettung für RAM-Tests. Einzelheiten: `logbuch.md` ab 2026-11-21, REA-Bericht Nachtrag 6–11.

## Stand 2026-11-21 20:15
- **MIF schaltet im deep auch mit laufendem AoC ab (r222 + Gerät r26): 72 mA.** Kette: EH aus (r219), USF-Registry-Marke (Dienst `oriole-aoc-registry`), Androids Kanaltreiber mit Schlafmeldung an USF (r221). Weiter nach `docs/suspend/2026-11-21-android-kernel-bestandsaufnahme.md` (Reihenfolge dort): echte USF-Registry, PMIC-Schlafsteuerung, HSI0-Domäne, `lpm_init` dauerhaft, PDN-Pins, Früh-Aufwach-Erkennung. Die Punkte unter „14:30“ sind damit überholt.

## Stand 2026-11-21 14:30
- **Ursache des Resets „deep ohne AoC“ gefunden und behoben (Kernel r219):** die Energiedomäne EH blieb an und hielt Block CORE in der MIF-Abschaltung der Firmware wach. Ab r219 verwaltet der Kernel `pd_eh`, genpd schaltet sie ab. Ohne AoC schläft deep jetzt mit abgeschaltetem MIF (78 mA gegen 126–132 mA) und wacht auf. Einzelheiten: REA-Bericht Nachtrag 6–9.
- **r220 (15:50):** Sensor-Versorgung am AoC wie Android; REA: App 1 = USF, App 3 = CHRE, App 29 = APM-Mailbox (`CMD_AP_STATE_TRANSITION` ID 213 bzw. Mailbox-Automat). Stimmen 1 und 3 bleiben trotzdem stehen; deep ohne AoC mit WLAN-Funk aus 66 mA.
- **Nächste Schritte:** (1) AoC: warum halten USF (App 1) und CHRE (App 3) das MIF ohne Gegenstelle auf dem AP, was gibt sie unter Android frei (von Hand per `mif -i N down` entziehen lässt die Firmware in der AoC-Behandlung abstürzen – kein gültiger Weg); (2) HSI0 wie Android abschalten, wenn kein USB verbunden ist; (3) Reststrom 78 mA zerlegen (Messung ohne Kabel, WLAN aus); (4) CIS-Dummykanäle von CMU_TOP in den Takttreiber.
- Werkzeuge: `scripts/fship.py clear` vor jedem Versuch, danach `scripts/bldr-log.py alles` (`[ACPM_LOG]`), `scripts/acpm-absturz.py`.

## Übergabe 2026-11-14 12:00 (Baurechner → zuhause)

**Dieser Abschnitt ist der aktuelle Stand; alles darunter ist der Stand vom 2026-11-11 und nur noch als Verlauf zu lesen.**

### Handy (zuletzt gesehen 11:20, danach vom Baurechner abgezogen)
- Kernel **r216** geflasht und als Paket installiert, normal gestartet (letzter Reset ≈ 11:10 durch einen deep-Versuch). Nichts dauerhaft verändert.
- `oriole-audio` aktiv (nicht maskiert), AoC läuft, WLAN verbunden, `power_allocator`, Schalter `gs101_deep` aus, kein Drop-in in `/run/systemd/sleep.conf.d`, PMU-Register 0x810 = 0.
- Diagnosemodule sind nicht geladen (nicht dauerhaft). Sie liegen passend zu r216 in `~/kt/` auf dem Handy: `slcipc.ko`, `aoc_control_dev.ko`, `aoc_char_dev.ko`, `pmubit.ko`, dazu `acpm-flexpmu.py`, `acpm-sram.py`, `aoc-debug.py`, `bldr-log.py`, `deep-ohne-aoc.sh`, `deep-kabel-ab.sh`, `tdm-mess.sh`, `lader.py`.
- TDM-Pfad `TDM_0_RX Mixer EP1` steht auf an (Vorgabe von `oriole-audio`) – der Stromfund ist **noch nicht eingebaut**.

### Rechner
- Hauptrepo: alles committet und gepusht (`main`). pmaports `local/e2-aoc` (`4464ffc952`, Kernel r216, Gerät r25) sauber, Patches bis `0171` exportiert. Kernel-Worktree `linux-k4` Zweig `haupt-r193` sauber.
- Nur auf dem Baurechner (gitignored): `quellen/` (u. a. `gm-aoc` = Googles `kernel/google-modules/aoc`, Zweig `android17-6.18-gs101`, `c276754`; `soc/gs`; `acpm-fw/` mit `acpm-sram.bin`, `acpm-dekomp.c`, `fw.elf`), `stock/` (Abbilder `haupt-r216/`, `fw-aoc/aoc.bin`), Bauausgabe `linux-out-r188`. Von zuhause über `user@192.0.2.1` (Gedächtnis „Baurechner von zuhause“).
- Modulbau: in `linux-k4` `bash -c 'make ARCH=arm64 LLVM=1 LOCALVERSION= KBUILD_MODPOST_WARN=1 O=../linux-out-r188 M=$PWD/../tools/<name> modules'`.
- Handy-sudo: per `sudo -S`, PIN beim Nutzer erfragen (steht bewusst nirgends).

### Was am 2026-11-14 herauskam (Einzelheiten: Logbuch 09:20–11:20, REA-Bericht Nachträge 3–5)
1. **USB ist nicht die Ursache:** deep ohne AoC bei abgezogenem Kabel setzt genauso zurück (`scripts/deep-kabel-ab.sh`).
2. **`exynos-dwc3` abhängen und/oder PCIe `aus` + `chip-aus` vor dem Schlaf lässt das Handy hängen** (auch mit AoC) – nicht tun. Welches von beiden, ist ungeprüft.
3. **SLC-Schnittstelle der Firmware geprüft, kein Hebel** (`tools/slcipc`, ACPM-Kanal 10: `PT_VERSION` 0xd005, `PT_ENABLE` 0xd001, `PT_DISABLE` 0xd002, `PT_MUTATE` 0xd004). Android schickt beim Start nur `PT_VERSION`.
4. **AoC-Werkzeuge:** Androids `aoc_control_dev.c`/`aoc_char_dev.c` bauen unverändert als Module (`tools/aocctl`, `tools/aocchar`). Statistik unter `/sys/devices/platform/19000000.aoc/control/`, Debug-Shell der AoC-Firmware über `/dev/acd-debug` (`scripts/aoc-debug.py <befehl>`, z. B. `mif votes`, `dbg power`, `sys stats`).
5. **Wer MIF hält:** App 1, App 3, App 29 im AoC. `ap_sleep_notify entering` nimmt App 29 zurück, `mif -i 1 down` und `mif -i 3 down` die beiden anderen → der AoC gibt MIF frei (`mif_req_master` 0x3 → 0x1).
6. **deep mit laufendem AoC und freigegebenem MIF setzt genauso zurück** (2×). Das Problem ist also die MIF-Abschaltung selbst, nicht der fehlende AoC.
7. **Reset-Grund:** Bootloader-Protokoll (`scripts/bldr-log.py`, Bereich `bldr-log-reserved@fd800000`) meldet `RST_STAT: 0x4 - APM_CPU_WDTRESET`. ACPM-Register und „ACPM Additional Info“ sind leer – vermutlich, weil der Debug-Kern (DBGC, Android `exynos-adv-tracer`/debug-snapshot, `dss-log-reserved@fd3f0000`) bei uns nicht eingerichtet ist.
8. **Stromfund:** `oriole-audio` lässt `TDM_0_RX Mixer EP1` dauernd an → s2idle **192 mA** gegen **174 mA** mit Pfad aus (je 10 min, `scripts/tdm-mess.sh`).

### Nachtrag 2026-11-21: Schritt 1 umgesetzt (Kernel r217, geflasht)
- Nicht im Gerätepaket, sondern im Treiber: Der Mixer-Regler ist zugleich DAPM-Route, ohne ihn lässt sich das PCM nicht öffnen; PulseAudio nimmt Routen beim Suspend der Senke nicht zurück, ein alsa-lib-`hooks`-PCM kommt zu spät. `aoc_alsa_path.c` bindet gewöhnliche Wiedergabepfade jetzt in `be_prepare` und löst sie in `be_shutdown` (Patch 0110). `oriole-audio` bleibt unverändert (Regler an).
- Geprüft: TDM-Zähler steht im Leerlauf, läuft während der Wiedergabe, `unbind` 5–6 s nach dem Ende; HF-Kern des AoC aus.
- Strom s2idle (je 10 min, Akku 6–10 %): r217 2× 31 mAh = 186 mA (SICD +359, +10); Gegenprobe mit Regler aus 39 mAh = 234 mA (Ausreißer, Ursache offen – evtl. Gauge bei niedrigem Ladestand oder PulseAudio ohne nutzbares Profil). Der Gewinn von 18 mA vom 14.11. ist damit **nicht** bestätigt; längerer A/B-Lauf bei vollerem Akku offen (altes Modul aus dem r216-Paket lässt sich auf r217 zum Vergleich laden, gleiche vermagic).
- Offen: Höreindruck des Nutzers.

### Nächste Schritte, in dieser Reihenfolge
1. **TDM-Pfad im Gerätepaket** (r26): wie Android nur während der Wiedergabe an, mindestens im Schlaf-Hook `oriole-s2idle` aus/an. Danach Ton prüfen (Nutzer) und s2idle nachmessen. Bringt sofort ~18 mA.
2. **Debug-Kern wie Android einrichten** (DBGC/debug-snapshot per REA von `exynos-adv-tracer`, `debug-snapshot` in `quellen/soc/gs` und dem Android-DT), damit der Bootloader nach dem Watchdog-Reset ACPM-Register und FlexPMU-Zustand (`CUR_SEQ`, `STATES_MIF`) ausgibt = Absturzstelle.
3. Nebenkandidat: Gates in CMU_TOP/BUS0/CORE gegen Android vergleichen.
4. App 1/3 im AoC benennen und klären, was sie unter Android zurücknimmt – erst nötig, wenn die MIF-Abschaltung überlebt.
5. Niedrig: trennen, ob `exynos-dwc3`-unbind oder PCIe `chip-aus` den Schlaf hängen lässt.

Offen beim Nutzer (siehe `docs/offene-tests.md`): Wecken aus deep per Power-Taste, Nachtlauf im Akkubetrieb, Entscheidung deep als Vorgabe, glmark2, Alltagstest r216.

**Weiter gilt:** nie ins APM-SRAM schreiben, `MIF_en` nicht auf 0 setzen, kein direktes `rtcwake -m mem`, vor deep-Tests `sync`, keine offene SSH-Sitzung während des Schlafs.

---

# Stand 2026-11-11 20:30 (Verlauf)

Ausgangslage: Kernel **r188** (pmaports `0be8ce050d`, Kernel-Zweig linux-k4 `s2-3-deep`, Abbilder `stock/s2-r188/` auf dem Baurechner) schläft mit `exynos_pmu.gs101_deep=1` wirklich tief und wacht per RTC wieder auf. Gemessen 126 mA gegen 204 mA im s2idle. Geflasht und installiert ist **r180**; r188 lief nur im RAM. Verlauf: `logbuch.md` 2026-11-11 14:20–17:50, Zusammenfassung `docs/status.md` (S.2.3).

## So startet ein Testlauf
1. Kernelpaket r188 aufs Handy (`apk add --no-network --allow-untrusted`), `/boot/boot.img` + `vendor_boot.img` holen und mit `stock/s2-r188/` vergleichen, `reboot bootloader`, `fastboot stage vendor_boot.img && fastboot boot boot.img` (Skill `oriole-flash`, Punkt 9).
2. Auf dem Handy als root:
   - `mkdir -p /run/systemd/sleep.conf.d; printf '[Sleep]\nMemorySleepMode=deep\n' > /run/systemd/sleep.conf.d/99-deep-test.conf`
   - `echo 1 > /sys/module/exynos_pmu/parameters/gs101_deep`
   - `systemd-run --on-active=2 /var/tmp/deep-leiter.sh none` (ein Schlaf mit RTC-Wecker 25 s; Skript = `scripts/deep-leiter.sh`, Protokoll `/var/tmp/deep-leiter.log`)
3. Nach den Tests: Kernelpaket **r180** zurückspielen (sonst passen Module und geflashter Kernel nicht zusammen) oder nach Freigabe flashen.

Hinweise: Tests immer über `systemctl suspend` (Hook), nie direktes `rtcwake -m mem`. Scheitert `mem`, weicht systemd auf s2idle aus; ein dann abgelaufener RTC-Wecker weckt nicht mehr → Power-Taste. Hängt das Handy wirklich: Power + Leiser → Fastboot → RAM-Boot.

## Reihenfolge der nächsten Schritte

### 1. Reset bei `cam -c 3` (GN1) nach einem deep-Versuch
- Befund: frisch gestartet liefern alle drei Kameras Bilder; nach einem **abgelehnten** deep-Versuch (`gs101_deep=0`: Geräte-Suspend bis noirq, Kerne 1–7 per Hotplug aus/an, syscore-Abbruch) liefern Kamera 1/2 Bilder, Kamera 3 setzt das Handy hart zurück (2× reproduziert).
- Eingrenzen, was vom deep-Pfad es auslöst – jeweils danach `cam -c 3 --capture=10`:
  1. nur CPU-Hotplug im Betrieb (`echo 0/1 > /sys/devices/system/cpu/cpuN/online` für 1–7) → trifft es den CPD-Hinweis (Patch 0091)?
  2. `pm_test=devices`, `platform`, `processors`, `core` mit `mem_sleep=deep` → ab welcher Stufe?
  3. derselbe Ablauf auf r180/r181 (ohne Patches 0090–0093), soweit möglich (dort setzt `core` ohnehin zurück) → Regression oder alt?
- Kandidaten: Zustand der Kamera-Domänen/CAM-Bustakte nach dem noirq-Durchlauf im deep-Zweig (genpd, `pm_genpd_summary` zeigte 16× `off-0`), CPD-Hinweis der Kerne, Analogfilter der EINT-Bänke (`gs101_pinctrl_suspend` bei deep).
- Mit dem Diagnose-Kernel (`s2-deep-diag`, Busfehler protokollieren) prüfen, ob es ein Abort ist. **Diagnose-Kernel nie flashen.**

### 2. Warum zieht deep noch 126 mA?
**Stand 2026-11-11 19:35 (Logbuch 18:40–19:35): Ursache eingegrenzt – MIF schaltet nie ab.**
- ACPM-Zähler sind lesbar: `scripts/acpm-flexpmu.py` (`kurz`, `stats`, `puffer`), läuft auf jedem Kernel. Ergebnis: SoC geht im SLEEP und im SICD aus, **MIF nie** (`sleep_mif`/`sicd_mif` = 0).
- **Der AoC fordert MIF beim Start einmal an und gibt es nie frei** (`mif_req AOC`). Ohne AoC (Dienst `oriole-audio` maskiert) spart s2idle ~25 mA (179 statt 204 mA), MIF bleibt im SICD trotzdem an (ein Anforderer `0x1` übrig, unbekannt).
- **deep ohne AoC setzt beim Eintritt sofort zurück**, mit AoC läuft es (dann „SoC aus, MIF an“ = 126 mA). Ebenso tötet `MIF_en` = 0 (`acpm-flexpmu.py mif-immer-an 0`) das laufende System – **nicht benutzen**. Schluss: Unser Kernel überlebt eine echte MIF-Abschaltung noch nicht.
- Schon ausgeschlossen als alleinige Ursache: `TCXO_DURATION` (PMU 0x3CC8, bei uns 0, Android 0x66c) und `SYSREG_MIF0–3` `DRCG_EN`/`MEMCLK` aus `pmucal_lpm_init` (Diagnosemodul `tools/mifinit`). `HSI0_TCXO` ist kein Kandidat (Android ruft es nur nach `pmucal_tcxo_demand(false)`, das niemand aufruft).

**Erledigt ohne Treffer (Logbuch 19:35–19:50):**
- Vollständiges `pmucal_lpm_init` für alle immer eingeschalteten Blöcke (Modul `tools/mifinit`, `was=127`; 51 Abweichungen gefunden und gesetzt) → deep ohne AoC setzt weiter zurück.
- PMIC: `PCTRLSEL` und Freigabemodi entsprechen dem Bootloader und Androids Regler-DT; keine falsch gesteuerte Schiene gefunden.

**REA der ACPM-Firmware (Logbuch 19:55–20:20, Bericht `2026-11-11-s2-3-acpm-rea.md`):** MIF-Abschaltlogik verstanden (`MIF_en` = Abschaltung erlaubt; AP/AoC als Anforderer; Folgen SLC-Schritt → `dramini` → `SMC_SLEEP_DOWN` → `MIF_SLEEP_DOWN`; abgelaufene Wartezeit = absichtlicher Absturz = unser Reset). Welche Wartestelle abläuft, ist nach dem Reset nicht zu sehen (Schrittmarke gelöscht, Protokollring überschrieben).

Nächste Schritte dazu, in dieser Reihenfolge (Einzelheiten im Bericht, Abschnitt „Was offen bleibt“):
1. ~~MIF/INT über ACPM-DVFS wie Android setzen~~ – erledigt 20:23 ohne Treffer für den Reset (421 MHz ist Androids Suspend-Stufe; INT 100 MHz ändert nichts). **Dafür großer Leistungsfund:** MIF folgt bei uns nur der GPU; mit 3172 MHz läuft speicherlastige CPU-Arbeit 4–5,6× schneller → eigene Aufgabe „MIF an CPU-Last koppeln“ (Bericht `2026-11-11-s2-3-acpm-rea.md`).
2. **Zeitgrenzen-Schalter der Firmware** (kein Absturz beim Ablaufen, Stelle wird protokolliert) – erst Adresse/Bedeutung aus dem Dekompilat sichern.
3. **SLC-Treiber** (`slc_acpm`/`pt`) und Modus `SLEEP_SLCMON`/`SLEEP_HSI1ON` prüfen.
4. **AoC dazu bringen, MIF freizugeben:** Androids `aoc_control_dev.c` (bei uns nicht portiert) meldet dem AoC den Schlaf (`CMD_AP_STATE_TRANSITION`, DT `notify-on-state-transition`) und liefert Statistik (`mif_up`, `monitor_mode`); dazu fehlen Androids Dienste, die Sensoren/Audio im AoC in den Leerlauf schicken. Erst sinnvoll, wenn 1–3 gelöst sind – vorher schützt der AoC den deep-Schlaf vor dem Reset. Bis dahin ist „AoC aus im Schlaf“ für s2idle eine mögliche Sparmaßnahme (~25 mA), kostet aber den Neustart der Audio-Kette.
5. **Messung ohne USB-Kabel** (Nachtmethode über den Ladungszähler, `docs/suspend/2026-10-17-s2-messungen.md`), damit USB/Lader als Verbraucher ausscheiden. Kurzmessung am Kabel: `scripts/s2-3-mess.sh` bzw. `scripts/deep-probe.sh` (brauchen die aktuelle `tools/lader/lader.py` als `/var/tmp/lader.py`).

### 3. Funktion nach echtem deep
- Wecken per Power-Taste und per WLAN-Daten (ntfy) – bisher nur RTC geprüft.
- Kamera (alle drei), Bluetooth, GPS, Audio/AoC, Haptik, Display an/aus nach dem Aufwachen.
- `panfrost … gpu sched timeout` einmal nach dem Aufwachen (G3D-Zustand nach dem Stromverlust).
- `khugepaged` verweigerte einmal das Einfrieren (20 s) – beobachten.
- Dauertest (Schleife mit vielen deep-Zyklen) analog `scripts/aufwach-loop.sh`.

### 4. Erst danach
- Gerätepaket: `MemorySleepMode` auf deep, `exynos_pmu.gs101_deep=1` per modprobe.d, Notschalter dokumentieren.
- Flashen (nur mit Freigabe), Nachttest, Roadmap/Status nachziehen.

## Was r188 gegenüber r180 enthält
- `0090` `gs101-sleep.c`: Weckquellen, `CPU_INFORM` = 4, `save_sleep`/`enter_sleep`/`exit_sleep` aus Androids Tabelle; Schalter `gs101_deep` (Vorgabe aus), Diagnose `gs101_deep_probe` und Zähler; syscore-Sichern des Samsung-Takttreibers auf gs101 aus.
- `0091` CPD-Hinweis, wenn der letzte Kern eines Clusters per Hotplug ausgeht.
- `0092` UFS: IOCC und `HCI_IOP_ACG_DISABLE` beim Resume.
- `0093` Pin-Register vor `exit_sleep` zurückschreiben.
- Config: `CONFIG_PM_DEBUG`, `CONFIG_PM_ADVANCED_DEBUG` (`/sys/power/pm_test`).
