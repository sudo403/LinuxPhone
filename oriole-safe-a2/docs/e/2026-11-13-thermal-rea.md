# Temperaturregelung wie Android – REA und Messungen 2026-11-13 (Kernel r208–r214)

Ausgang (r207): Spitze beim Lastbeginn 110–114 °C. Ziel: Androids Verhalten. Quellen: Androids `gs_tmu_v3.c`/`exynos_acpm_tmu.c` (`quellen/soc/gs/drivers/thermal/samsung/`), Androids `gs101.dtsi` (`quellen/devices-gs101/dts/`), ACPM-Firmware (`quellen/acpm-fw/acpm-dekomp.c`, neu erzeugt mit `tools/acpm-rea/`), TMU-Register (`scripts/tmureg.py`).

## Befunde
1. **Warum die Drosselung zu spät kam** (`scripts/thermal-anlauf.py`, `thermal-spur.sh`): 90 °C sind 73 ms nach Lastbeginn erreicht, die erste Drosselung kam nach 423 ms bei 110 °C – so lange dauerte es bis zur nächsten Abfrage (500 ms im Leerlauf). Danach pendelte step_wise zwischen 500 MHz und Vollgas.
2. **TMU-Interrupt:** Android bekommt das Überschreiten jeder Schwelle als Interrupt (GIC SPI 769 TMU_TOP: BIG/MID/LITTLE, SPI 770 TMU_SUB: G3D/ISP/TPU). Voraussetzungen, die unserem Treiber fehlten:
   - `TMU_IPC_INIT` (0x01) vor allem anderen (Antwort = Fähigkeiten 3, kein Fehler).
   - Die Firmware merkt sich Schwellen (0x11), Hysterese (0x16) und Freigabe (0x12) nur und schreibt sie **erst beim Einschalten der Zone** (0x13) in die TMU-Register (Firmware `FUN_00015e88`). Reihenfolge wie Android: erst Schwellen, dann Zone ein. Vorher standen die Vorgaben der Firmware in den Registern (80–115 °C in 5-°C-Schritten, Interrupt nur bei 115 °C).
3. **Der Platz der Schwelle hat Bedeutung.** Mit nur vier Schwellen (Plätze 4–7 = 0 °C, Platz 0 = 70 °C) liefen alle Kerne etwa 30-fach gebremst (r210: 3 Mio. Python-Schleifen 4,8 s statt 0,36 s auf cpu6). Der Interrupt-Zweig der Firmware wertet Platz 0 als Kälteschwelle (`tmucold`). Deshalb stehen im Gerätebaum je Zone genau Androids acht Schwellen in Androids Reihenfolge (BIG: 20/70/90/55/95/103/108/115 °C).
4. **TMU-Register (TMU_TOP 0x100A0000, vom AP lesbar wie bei Android):** Steuerung 0x50, Abtastintervall 0x70, je Messfühler ein Block von 0x50 ab 0xD0: Schwellen steigend 0xD0–0xDC (je 9 Bit, Plätze 7…0), fallend 0xE0–0xEC, Freigabe 0xF0, anstehend 0xF8.
5. **PI-Regler:** Androids `gs_pi_thermal` ist der Regler `power_allocator` des Kernels. Android: `k_po`/`k_pu`/`k_i` in mW/°C, `integral_cutoff` in °C; Kernel: Festkomma ×1024 je m°C und m°C (60 → 61, 10 → 10000). `power_allocator` schätzt die Beiwerte beim Anbinden selbst – eigene Werte erst danach setzen.

## Umsetzung (r214, Patch 0106)
- Treiber `gs101-acpm-tmu`: INIT, Schwellen/Hysterese/Freigabe aus den Trips der Zone, danach Zone ein (auch nach dem Aufwachen); Interrupt-Thread wertet die Zonen der TMU aus und quittiert; CPU-Zonen bekommen `power_allocator` mit Androids Beiwerten (DT `google,k-po` usw. im Knoten `tmu`, `sustainable-power` 2000/1000/200 mW).
- ACPM-Schicht: Befehl Hysterese (0x16) ergänzt; `thermal_zone_device_set_policy` exportiert.
- Gerätebaum: je Zone Androids acht Schwellen; „hardlimit“ ist „active“.

## Messung (8 Kerne Volllast, 30 s, `scripts/thermal-spitze.sh`, `thermal-leistung.sh`)
| Stand | Spitze BIG | Mittel | Arbeit (Zähler) |
|---|---|---|---|
| r207 (Abfrage, step_wise) | 110–114 °C | 78–79 °C | – |
| r211 (Interrupt, step_wise) | 100–102 °C | 83–85 °C | 48 500–49 000 |
| r214 (Interrupt, PI wie Android) | 91–95 °C | 88–89 °C | 47 800–48 200 |
Erste Drosselung nach Lastbeginn: 423 ms → 88 ms. Nach drei deep-Zyklen stehen die Schwellen wieder, der Interrupt kommt weiter.

## Abweichungen von Android (bewusst)
- **„pause“ (Kerne bei 108 °C stilllegen) und „hardlimit“ der CPU-Zonen** sind nicht umgesetzt: `power_allocator` bedient nur die Regelschwelle; gemessen bleibt die Zone unter 96 °C. Die Zuordnungen stehen im DT und wirken, wenn eine Zone von Hand auf `step_wise` gestellt wird (`scripts/thermal-pi.sh aus`).
- **G3D** bleibt bei `step_wise` + hardlimit 98 °C: Das GPU-Kühlgerät hat kein Leistungsmodell (Android: 200 mW, eigene Tabelle).
- Androids `i_max` (Begrenzung des I-Anteils) hat im Kernel kein Gegenstück. ISP/TPU-Zonen fehlen weiter. Platz 1 (70 °C) ist bei uns „passive“ statt „active“, damit der Kernel ab dort alle 50 ms abfragt (Android startet dort seinen eigenen Zeitgeber).
