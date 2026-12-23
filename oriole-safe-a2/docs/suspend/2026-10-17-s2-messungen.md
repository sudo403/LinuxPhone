# S.2 Vorarbeit: Wohin gehen die ~210 mA im s2idle? (Messungen 2026-10-17)

**Messaufbau:** Handy am USB-Kabel, Lader per i2c abgeschaltet (`tools/lader/lader.py aus`: MAX77759 `CHG_CNFG_00.MODE` = 0, Bus 1, Adresse 0x69). Das Handy läuft aus dem Akku, SSH über USB bleibt. Verbrauch aus dem Coulomb-Zähler (`charge_counter`, Auflösung 1 mAh ≈ ±10 mA bei 6 min). Skript `scripts/s2-mess.sh "<varianten>" <s>`: Schlaf per `systemctl suspend` (Hook läuft) mit RTC-Wecker. Stand: Kernel r70, Gerät r18/r19, gsd r102, Akku 100 → 98 %.

| Variante | Strom |
|---|---|
| wach, Display aus (60 s) | 300 mA (±20 %) |
| A Schlaf wie im Alltag (WLAN verbunden, BT an, C2 aus) | 219 / 219 / 209 mA |
| B WLAN aus (`WLAN_IM_SCHLAF=aus`) | 229 mA |
| C Bluetooth aus (rfkill) | 209 mA |
| D C2 im Schlaf an (`C2_IM_SCHLAF=an`, kein Hänger) | 209 mA |
| E alle CPU-Cluster auf Minimaltakt (300/400/500 MHz) | 209 mA |

**Schluss:** Im s2idle bringt keine CPU- oder Funk-Stellschraube etwas messbar. Die ~210 mA liefert der übrige SoC.

**Laut PMU an** (`CONFIGURATION`/`STATUS` = 1, nur lesend über die SMC-Regmap):
- AOC, BUS1, BUS2, EH, G3D, embedded_G3D, HSI0, HSI2.
- DPU/DISP (wegen `pd_keep=1`).

Die 13 ungenutzten Domänen aus 5d.1 sind aus. MIF steht schon auf 421 MHz, cpufreq (schedutil) läuft.

**Kandidaten für S.2** (Hintergrund `docs/suspend/2026-10-17-s2-android-analyse.md`):
1. GPU-Domänen G3D/embedded_G3D aus, solange die GPU ruht (genpd + panfrost-Runtime-PM; Android tut das). Wirkt auch im Wachzustand.
2. SICD im s2idle: `CPU_INFORM`=3, Weck-Konfiguration, CPD für CL1/CL2. Setzt C2 im s2idle voraus.
3. „deep“ über PSCI SYSTEM_SUSPEND (SYS_SLEEP, einstellige mA): Weckquellen/`CPU_INFORM`=4/`enter_sleep`, CMU-Sichern, Zustandsverlust der Treiber, Firmware unbekannt.

## S.2.1 Spike: Shader-Domäne embedded_G3D (Kernel r71, 2026-10-18 00:11–00:26)
| Variante | r70 | r71 |
|---|---|---|
| Schlaf wie im Alltag | 209–219 mA | 189 / 199 mA |
| wach, Display aus (60 s, ±60 mA) | 300 mA | 240 / 240 mA |

→ embedded_G3D aus bei GPU-Leerlauf spart im Schlaf ≈ 20 mA. Noch an: G3D-top (L2, Job-Manager, MMU, CMU_G3D mit laufenden PLLs G3D/G3D_L2).

## S.2.1 Stufe 2: zusätzlich G3D-top mit CMU_G3D-Pflege (Kernel r74, 2026-10-18 01:08–01:44)
| Variante | r71 (Stufe 1) | r74 (Stufe 2) |
|---|---|---|
| Schlaf wie im Alltag | 189 / 199 mA | 189 / 189 mA |
| wach, Display aus | 240 mA (60 s, grob) | 252 mA (300 s), 255/262 mA (480 s) |
| glmark2 | 807 | 569 (Autosuspend 50 ms), 650 (500 ms) |

→ Der Gewinn kommt fast ganz von den Shader-Kernen (embedded_G3D); G3D-top (L2, PLLs, CMU) liegt unter der Messgenauigkeit, kostet aber GPU-Leistung (L2/PLL-Neustart nach jeder Pause).

## S.2.2 CPD und SICD im s2idle (Kernel r77, `exynos_pmu.gs101_tief`, 2026-10-18 11:34–12:28)
Je 360 s Schlaf, C2 im Schlaf an (`C2_IM_SCHLAF=an`), Lader aus:

| Variante | Messungen |
|---|---|
| D: nur C2 | 180, 170 mA |
| D1: C2 + CPD (Cluster 1/2) | 170, 160, 179, 169 mA |
| D2: C2 + CPD + SICD | **159, 159 mA** |

Zähler: CPD und SICD werden in jedem Schlaf gemeldet (z. B. 6–8 SICD-Eintritte je 6 min), kein Hänger. Gesamt: Schlaf ~189 mA (r76, ohne C2) → **~159 mA** (−16 %). Hinweis: In der zweiten Reihe war das Display „an“, weil der Nutzer um 12:02 Power drückte; im Schlaf ist das Panel ohnehin aus (gs101-drm schaltet im System-Suspend ab).

## Nachttest S.2.2 (Kernel r78 + Gerät r21 geflasht, 2026-10-18 18:53 – 2026-10-19 08:30)
Alltagsweg mit `oriole-einschlafen`, Display aus, Kabel ab, **WLAN die ganze Nacht aus** (seit 17:58 per Schnellmenü, rfkill soft), BT an. Log `docs/suspend/2026-10-19-akku-nacht.log` (`scripts/akku-nacht.sh`).

| Größe | Wert |
|---|---|
| Dauer | 13 h 37 min (Kabel ab 18:52:47, Power + Kabel 08:29:55) |
| Akku | 95 % → 36 % (−59 %, **4,3 %/h**) |
| Ladungszähler | −2256 mAh → **Ø 166 mA** |
| Schlafanteil | 48 215 s von 48 998 s = **98,4 %** (wach insgesamt 13 min) |
| Schlafzyklen | 30 erfolgreich, 0 gescheitert; CPD 211, SICD 1160 |
| Hochrechnung | 100 % ≈ 23 h (Prozentanzeige), `charge_full` 4241 mAh / 166 mA ≈ 25½ h |

- Schlafstrom ≈ 163 mA (Gesamtladung minus ~13 min wach) – passt zu D2 (159 mA).
- **Weckquelle alle ~2 %:** der Akku-Gauge (`max170xx_battery`, IRQ 125 an gpa9-3, im Suspend weckfähig). Mainline `max17042_set_soc_threshold(chip, 1)` legt SALRT auf SOC ± 1 % → Alarm, sobald der Ladestand 2 % gefallen ist (93, 91, 89 … im Log, je ~80 mAh ≈ 25–30 min). Jedes Aufwachen kostet ~25 s wach (20 s `oriole-einschlafen` + 5 s, weil Phosh seine Delay-Sperre nicht freigibt: „inhibitor timeout is reached“). Anteil am Verbrauch < 1 %.
- Display blieb bei allen Hintergrund-Weckungen aus (dpms `Off`), Power weckte morgens mit Display an.
- Weckfähige IRQs im Schlaf: 144 BT `host_wake`, 137 s2mpg10 (RTC), 134 s2mpg11, 125 Gauge, 101 TCPCI, 129–131 Tasten.
