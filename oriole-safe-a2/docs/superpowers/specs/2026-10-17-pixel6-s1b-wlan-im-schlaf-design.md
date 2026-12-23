# Pixel 6 – Phase S.1b: WLAN bleibt im Schlaf verbunden (Design)

**Umsetzung: offen.**
Stand 2026-10-17 · Roadmap „S.1b WLAN im Schlaf“ · nach S.1 (Kernel r67 + Gerätepaket r14 geflasht). Nutzer 2026-10-17: […] – Ziel: Benachrichtigungen kommen auch an, während das Handy schläft.

## 1. Ziel
Im s2idle bleibt das WLAN mit dem Zugangspunkt verbunden. Kommen Daten für das Handy an, weckt der WLAN-Chip das System, die Daten werden zugestellt, danach schläft das Handy wieder ein. Grundlast und Weckhäufigkeit bleiben so niedrig, dass sich der Schlaf weiterhin lohnt.

**Abnahme S.1b:**
1. **Verbunden durch den Schlaf:** 20× `systemctl suspend` (Alltagsweg mit Hook) à 60 s mit WLAN verbunden – nach jedem Aufwachen ist `wlan0` ohne Neuverbindung weiter verbunden (gleiche BSSID, kein neuer DHCP-Lauf), kein Firmware-Trap/HANG im dmesg. Dazu ein langer Schlaf ≥ 10 min (weit über der bisherigen 30-s-Trap-Grenze).
2. **Wecken durch WLAN:** Eine über den Schlaf offen gehaltene Verbindung zu **ntfy.sh** (zufälliges Thema; Nutzer 2026-10-17: […]) empfängt eine Nachricht, die der Laptop während des Schlafs per `curl` sendet: Das Handy wacht auf (Weckgrund = WLAN-Host-Wake-IRQ), die Nachricht kommt an. Laptop und Handy erreichen sich im WLAN „WLAN-B“ nicht direkt (getrennte Netze 192.0.2.1/192.0.2.1).
3. **Keine Weckstürme:** 30 min Schlaf im Akkubetrieb ohne gezielten Verkehr – Zahl der WLAN-Weckvorgänge und Wachzeit notiert; Rundsendungen (Broadcast/Multicast) wecken nicht bzw. selten (Richtwert ≤ 10 Weckvorgänge/30 min).
4. **Strom:** s2idle mit verbundenem WLAN (Kabel ab, Coulomb-Zähler wie S.1) gemessen und mit S.1 (203 mA, WLAN aus) verglichen; Mehrverbrauch notiert.
5. **Rückschritte:** S.1-Abnahme gilt weiter – Power/Lautstärke/RTC wecken, Display an/aus, Neustart/Ausschalten nach Schlaf, Phosh-Leerlauf.
6. **Notschalter:** ein Schalter stellt das S.1-Verhalten (WLAN im Schlaf aus) wieder her, ohne Neubau.

**Nicht Teil von S.1b:** Modem/Mobilfunk, `deep` (S.2), C2 im Schlaf, Bluetooth-Wecken, Einrichtung konkreter Benachrichtigungsdienste (ntfy/UnifiedPush, IMAP IDLE) – nur der Nachweis, dass eine offene Verbindung Daten im Schlaf empfängt.

## 2. Befunde
- **Heute (S.1):** Der Hook `oriole-s2idle` nimmt `wlan0` vor dem Schlaf herunter, danach wieder hoch; NetworkManager trennt beim Einschlafen ohnehin selbst (`manager: sleep: sleep requested` → `NetworkManager state is now DISABLED (ASLEEP)` → `CTRL-EVENT-DISCONNECTED reason=3`, Journal Test J). Im Schlaf ist das Handy offline.
- **Firmware-Trap:** Bleibt WLAN im Schlaf an, trappt die Firmware nach > ~30 s im D3 (`TRAP type 0x84 @ epc 0x22e303`, `dhd_check_hang`), reproduzierbar auch mit `pm_test=platform` + `pm_test_delay=35` (Logbuch 2026-10-16 16:07). Danach verweigert bcmdhd jeden weiteren Suspend.
- **Android-Gerätebaum** (Overlay `dtbo.img`, `board_id 0x20304`, ausgepackt mit eigenem DTBO-Parser): WLAN-Knoten `android,bcmdhd_wlan` mit `wl_reg_on = <&gpp14 2 …>`, **`wl_host_wake = <&gpa7 0 …>`** (Pin gpa7-0, EINT-Funktion 0xf, Pull-down), `wl_dev_wake = <&gph2 5 …>`; `pcie_1` (WLAN) mit `use-l1ss`, `use-phy-isol-en`, **ohne** `use-pcieon-sleep`. Der Modus „SLEEP mit PCIe an“ (`use-pcieon-sleep = "true"`, `exynos-pm pcieon_suspend_mode_idx`) gilt für `pcie_0` (Modem) – **nicht** für WLAN. Android-WLAN schläft also mit Link aus (D3/L2, PHY isoliert), Chip versorgt, und weckt über die eigene Leitung `wl_host_wake`.
- **Unser DT** (`gs101-pixel-common.dtsi`): `wlan { compatible = "android,bcmdhd_wlan"; ch-num = <1>; }` – **ohne `wl_host_wake`**. Die IRQ „host_wake“ an gpa6-6 gehört zu Bluetooth.
- **Unser bcmdhd:** In C.2 wurden `CONFIG_BCMDHD_OOB_HOST_WAKE`/`CONFIG_BCMDHD_GET_OOB_STATE` aus dem Kbuild entfernt (ohne DT-Eintrag bricht `dhd_wlan_init_gpio` mit `-ENODEV` ab). Googles Treiber (`dhd_custom_google.c`) liest `wl_host_wake` per `of_get_named_gpio`, setzt `BCMPCIE_OOB_HOST_WAKE` + `DHD_USE_PCIE_OOB_THREADED_IRQ`. Device-Wake läuft In-Band (`PCIE_INB_DW`) → `wl_dev_wake` wird nicht gebraucht. Beim Laden meldet die Firmware „`d3_hostwake_delay` IOVAR not present“.
- **cfg80211:** bcmdhd meldet WoWLAN (`wiphy->wowlan`, `WIPHY_WOWLAN_ANY`, Muster). NM-Verbindung „WLAN-A“: `802-11-wireless.wake-on-wlan` = `0x1` (default = aus).
- **Weck-EINT im s2idle:** seit r67 (Digitalfilter bleibt) wecken Flanken auf ALIVE **und** FAR_ALIVE (Lautstärke gpa7-3 im selben Block wie gpa7-0). PMU-Weckmaske ist für s2idle irrelevant (in Mainline liegen FAR_ALIVE-Bits anders als bei Android – erst für S.2 wichtig).

## 3. Design

### 3.1 Weckleitung im Gerätebaum
- `wlan`-Knoten (Patch 0008 bzw. Kernel-Commit im `linux/` des Baurechners): `wl_host_wake = <&gpa7 0 GPIO_ACTIVE_HIGH>;` plus `pinctrl-0` mit einer Gruppe `wlan-host-wake-pins` (`gpa7-0`, Funktion EINT, Pull-down, wie Android).
- `wl_dev_wake` bleibt weg (In-Band-Device-Wake).

### 3.2 bcmdhd mit Out-of-Band-Host-Wake
- Im bcmdhd-Arbeitsbaum (`bcmdhd/`, Zweig `oriole`, Export `scripts/export-bcmdhd.sh`) `CONFIG_BCMDHD_OOB_HOST_WAKE=y` und `CONFIG_BCMDHD_GET_OOB_STATE=y` wieder setzen (Kbuild-Zeilen wie Google).
- Prüfen/anpassen: `of_get_named_gpio` unter 7.3 (sonst auf `gpiod` umstellen), IRQ-Anforderung und `enable_irq_wake` für die OOB-IRQ im Suspend-Pfad (`dhdpcie_oob_intr_register`/`dhdpcie_oob_intr_set`), Auslöseart (Pegel/Flanke wie Google).
- Prüfpunkt: debugfs `pcie-gs101/wlan` und `/proc/interrupts` zeigen die neue IRQ (`WLAN_HOST_WAKE`/`dhdpcie_host_wake`), `/sys/class/wakeup` die Weckquelle.

### 3.3 Schlafpfad mit verbundenem WLAN
- **Hook `oriole-s2idle`:** WLAN nicht mehr herunterfahren; gesteuert über eine Konfigurationsdatei im Gerätepaket (z. B. `/etc/oriole-s2idle.conf`, `WLAN_IM_SCHLAF=an|aus`, Standard `an`) – `aus` ist der Notschalter (S.1-Verhalten). C2 bleibt im Schlaf aus (wie S.1).
- **NetworkManager:** Für WLAN-Verbindungen `wake-on-wlan` setzen (global per Drop-in `/usr/lib/NetworkManager/conf.d/…` mit `wifi.wake-on-wlan=…` oder pro Verbindung) und prüfen, ob NM dann beim `PrepareForSleep` verbunden bleibt. Bleibt NM bei seinem Trennen, Alternative im Plan (z. B. NM-Schlafverhalten per Konfiguration, sonst Hook-Lösung) – Entscheidung nach dem ersten Gerätetest als Ruling.
- **bcmdhd/PCIe beim Einschlafen:** vorhandener Pfad `dhdpcie_pci_suspend` → D3-Inform → D3-Ack → Link aus über `pcie-gs101` (Chip bleibt versorgt) – wie Android. OOB-IRQ als Weckquelle scharf.
- **Aufwachen durch WLAN:** Chip zieht `wl_host_wake` → EINT gpa7-0 weckt s2idle → bcmdhd-Resume (Link an, D0, S.1-Schutz in `resume_early`) → Pakete werden zugestellt. Nebenbei aufräumen: Beim Aufwachen greift der PCI-Kern auf das Endgerät zu, bevor `pcie-gs101` den Link hochgezogen hat („Unable to change power state from D3hot to D0, device inaccessible“) – Reihenfolge prüfen.
- **Hypothese Firmware-Trap:** Die Firmware will im D3 den Host über `wl_host_wake` wecken (Ereignisse, Beacon-Verlust, DS-Handshake) und trappt, weil niemand reagiert. Mit verdrahteter Leitung sollte der Trap verschwinden. Ist er weiter da: Firmware-Konsole/Trap-Daten (`dhd_dbg`) auswerten, `d3_hostwake_delay` und D3-Varianten prüfen, sonst Rückfall 3.5.

### 3.4 Weckpolitik
- Zunächst Firmware-Standard (Android-ähnlich: Unicast an das Handy und Verbindungsereignisse wecken, Rundsendungen gefiltert) bzw. was NM mit `wake-on-wlan` an cfg80211 übergibt. Weckrate messen (Abnahme 3); bei Weckstürmen Filter enger stellen (cfg80211-WoWLAN-Trigger, bcmdhd-`pkt_filter`) – Entscheidung im Plan nach Messung.

### 3.5 Rückfall: periodisches Aufwachen
Falls OOB-Wecken oder der Trap nicht in den Griff zu bekommen sind: systemd-Timer mit `WakeSystem=true` (RTC-Wecker, seit r66 zuverlässig) weckt alle N min, WLAN kurz hoch, Daten abholen, wieder schlafen. Benachrichtigungen dann mit bis zu N min Verzögerung. Nur nach Ruling mit dem Nutzer.

### 3.6 Test- und Entwicklungsweg
- Kernel/bcmdhd-Änderungen auf dem Baurechner bauen (tmux `pixel6-build`, Befehle in `bash -c`), zuerst nur im RAM booten, geflasht wird nach Abnahme 1–5 nur mit ausdrücklicher Freigabe.
- Tests mit `scripts/s1-test.sh` (Modus `wecker`, IRQ-Differenz im Log; neuer Weg „c mit WLAN an“ bzw. Hook-Schalter), Wächter per Ping, Strom per `/var/tmp/strom-alltag.sh`.
- Gegenstelle: ntfy.sh (Handy: `curl -s https://ntfy.sh/<thema>/json` hält die Verbindung; Laptop: `curl -d … https://ntfy.sh/<thema>`). Ein Rechner im selben WLAN steht nicht zur Verfügung; das USB-Netz zählt nicht, es ist im Schlaf getrennt.

## 4. Tests (Zuordnung zur Abnahme)
| Abnahme | Test |
|---|---|
| 1 | 20× Weg c (Hook mit WLAN an) à 60 s + 1× ≥ 10 min; nach jedem Aufwachen `iw dev wlan0 link`/BSSID, NM-Zustand, dmesg auf TRAP/HANG |
| 2 | ntfy-Abo auf dem Handy, Schlaf (Wecker als Rückfall 120 s), Laptop sendet nach 30 s → Weckgrund WLAN-IRQ in der IRQ-Differenz, Nachricht mit Zeitstempel im Abo-Log |
| 3 | 30 min Kabel ab, Logger: Schlafzähler/Weckvorgänge, IRQ-Zähler der WLAN-IRQ vorher/nachher |
| 4 | Strom wie S.1 (Coulomb-Zähler), WLAN verbunden vs. 203 mA |
| 5 | Kurzlauf Test T (Display an/aus) + Power/RTC-Wecken + Neustart nach Schlaf |
| 6 | Schalter `WLAN_IM_SCHLAF=aus` → Hook nimmt wlan0 wieder herunter |

## 5. Risiken
- Firmware-Trap hat eine andere Ursache als die fehlende Weckleitung → Rückfall 3.5 oder Firmware-Analyse.
- bcmdhd-OOB-Code passt nicht ohne Weiteres auf 7.3 (GPIO-API, IRQ-Flags) → Anpassung im bcmdhd-Baum.
- NetworkManager trennt trotz `wake-on-wlan` → Konfigurations- oder Hook-Lösung nötig.
- Weckstürme durch Netzverkehr fressen die Ersparnis → Filter (3.4).
- Zugangspunkt trennt bei langem Schlaf (Beacon-/Keepalive-Verhalten der Firmware) → im langen Schlaftest sichtbar.
- PMU-EINT-Weckmaske für FAR_ALIVE in Mainline anders nummeriert als bei Android → für s2idle egal, für S.2 (`deep`) zu beheben.
