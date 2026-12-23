# Pixel 6 (google-oriole) – Phase 3: Akku und Laden

Datum: 2026-10-12
Status: Entwurf, Spec zur Durchsicht
Roadmap: `docs/roadmap.md` (Teilprojekt B)

## 1. Ziel und Rahmen

**Ziel Phase 3:** Phosh zeigt den **Ladestand** plausibel an, das Handy **lädt** am USB-Kabel (Status sichtbar), und bei kritischem Ladestand fährt es **sauber herunter**.

**Rahmen (unverändert):** privat, nichts upstream; schreibende Gerätebefehle nur nach ausdrücklicher Freigabe; Bootloader nie sperren; jeder Versuch ins Logbuch; nie `nmcli device connect`.

**Nicht Teil von Phase 3:** Ladeschlussspannung/Akkuschonung feinjustieren, USB-PD-Schnellladen, kabelloses Laden, OTG (Strom an Zubehör abgeben), Akkumodell-Lernwerte über Neustarts sichern, Roadmap C–F.

## 2. Ausgangslage (aus Quellen, 2026-10-12; auf dem Gerät noch zu messen)

- **Hardware:** MAX77759 (Ladechip + Fuel Gauge + TCPC) an `hsi2c_12`: TCPC `usb-typec@25`, PMIC `pmic@66`, Fuel Gauge `fuel-gauge@36`.
- **Aktueller Kernel 7.0.6** (`gs101-mainline` `d28cfa42`): kein Fuel-Gauge-Treiber für MAX77759, kein Ladetreiber, kein `fuel-gauge`-Knoten im Gerätebaum → Phosh zeigt 0 %. Vorhanden ist nur `tcpm-source-psy` (USB-C). Ob das Gerät derzeit trotzdem lädt (Zustand vom Bootloader), ist unbekannt.
- **Kernel 7.3 aus pmaports-MR !9733** (`soc/tensor-exynos/linux`, `tensor-master` `e8f42849`, 7.3-rc6), im Quelltext geprüft:
  - Fuel Gauge: `maxim,max77759-fg` im Treiber `max17042_battery.c` (mainline seit v7.1, Serie von André Draszik); Knoten `fuel-gauge@36` mit `shunt-resistor-micro-ohms = <5000>` in `gs101-pixel-common.dtsi`.
  - Ladetreiber: `drivers/power/supply/max77759_charger.c` (mainline seit v7.1, Amit Sunil Dhamne), wird als MFD-Zelle von `pmic@66` angelegt – kein eigener DT-Knoten nötig.
  - Ladetreiber schaltet beim Start das Laden **aus** und erst wieder **ein**, wenn die Stromversorgung `tcpm-source` (aus `TYPEC_TCPCI_MAXIM`) „online“ meldet; Eingangsstrom = deren `CURRENT_MAX`. `pd-disable` im DT → nur Type-C-Strom, kein USB-PD.
  - Ohne `monitored-battery` nimmt der Treiber Standardwerte (Ladeschluss 4,3 V, ca. 2,27 A) – konservativ, unterhalb des Akku-Maximums.
  - Einschränkungen: keine Sicherung der ModelGauge-m5-Lernwerte über Neustarts (Prozentwert anfangs ungenau); kein Software-Thermik/JEITA (Hardware hat eigene JEITA-Abschaltung).
- **Config im MR** ist noch die 7.0.6-Config: `BATTERY_MAX17042=m`, `TYPEC_TCPCI_MAXIM=m`, `CHARGER_MAX77759` fehlt (über Kconfig-Default vermutlich `y`).

## 3. Vorgehen

1. **Kernel 7.3 übernehmen:** Die MR-!9733-Commits (`local/mr9733`) auf `local/oriole` übernehmen (cherry-pick, Konflikte nur im Kernelpaket erwartet).
2. **Config:** `CONFIG_BATTERY_MAX17042=y`, `CONFIG_CHARGER_MAX77759=y`, `CONFIG_TYPEC_TCPCI_MAXIM=y` fest eintragen (eingebaut statt Modul → kein Ladeausfall, falls ein Modul nicht lädt). Als eigener `local:`-Commit.
3. **Kein DT-Eingriff** in dieser Phase (Standardwerte 4,3 V sind sicher).
4. **Abschalten bei kritischem Ladestand:** UPower-Standard prüfen (`/etc/UPower/UPower.conf`: `UsePercentageForPolicy`, `PercentageAction`, `CriticalPowerAction=PowerOff`); nur falls nötig per Gerätepaket überschreiben (pkgrel +1).
5. **Bauen** auf dem jeweiligen Rechner (`pmbootstrap build --lax linux-postmarketos-gs101`), Patches nach `patches/pmaports/` exportieren.
6. **Installieren** (entschieden: Neuinstallation, erprobter Weg aus Phase 2): Nutzer `pmbootstrap install` (PIN), mit Freigabe `flash_rootfs` + `flash_kernel`, `vbmeta-noverify`/leeres `dtbo` bleiben. Danach Deutsch per `localectl` neu setzen, USB-Modus „Developer“.

## 4. Abnahmekriterien

1. **Basis bleibt:** 7.3 bootet, SSH, Phosh, Touch, Stevia-Tastatur funktionieren wie in Phase 2.
2. **Fuel Gauge:** In `/sys/class/power_supply/` erscheint ein Akku (Typ `Battery`) mit plausiblen Werten: `capacity` 1–100, `voltage_now` 3,4–4,4 V, `temp` plausibel.
3. **Laden:** Am Kabel `status = Charging` (oder `Full`), `current_now` positiv bzw. Ladestand steigt über ~30 min; `tcpm-source` online, Eingangsstrom im Log.
4. **Entladen:** Kabel ~15 min ab → danach (Journal/sysfs) `Discharging` und gesunkener Ladestand; nach Wiederanstecken wieder `Charging`.
5. **Phosh** zeigt Prozent und Ladesymbol (`upower -d` liefert dieselben Werte).
6. **Abschalten:** UPower-Konfiguration nachweislich `CriticalPowerAction=PowerOff` (nur Konfiguration prüfen, Akku wird nicht leergefahren).

## 5. Risiken und Rückweg

- **7.3 bootet nicht / Display oder Touch weg:** Diagnose wie Skill `oriole-flash` (`enter-reason`, Debug-Shell). Rückweg: `local/oriole` ohne MR-Commits (7.0.6) neu bauen, installieren, Rootfs + Kernel flashen.
- **Lädt nicht mehr** (Treiber schaltet Laden aus, `tcpm-source` nie online): sofort auffällig über Kriterium 3; Handy nicht unbeaufsichtigt vom Kabel nehmen; Rückweg wie oben.
- **Prozentwert unplausibel:** Lernwerte fehlen – über mehrere Ladezyklen beobachten, als bekannte Einschränkung dokumentieren.
- **Akku zu warm:** Hardware-JEITA greift; beim ersten Laden Temperatur (`temp`) beobachten.

## 6. Dokumentation

Logbuch je Versuch; `CLAUDE.md` (Fakten: Kernel 7.3, Akku-Treiber), Skills `oriole-flash` (Kernelquelle) und ggf. neuer Abschnitt „Akku prüfen“ in `oriole-ui`; Roadmap B auf erledigt.
