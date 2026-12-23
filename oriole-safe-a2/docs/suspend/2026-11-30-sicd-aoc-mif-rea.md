# SICD, AoC und MIF – REA der AoC- und ACPM-Firmware (Stand 2026-11-30)

Frage: Erreicht Androids wacher Leerlauf (SICD) auf gs101 einen Zustand, in dem der AoC und eventuell MIF schlafen dürfen – und warum erreicht der Port ihn nicht?
Reine Quellenarbeit (kein Gerätezugriff). Material: `quellen/aoc-fw-rea/` (A32-SRAM 0x40000000 = `aoc-body.bin` + 0x6f2340, `alle.c`), `quellen/acpm-fw/` (`acpm-dekomp.c`, `fw.elf`), Android `quellen/soc/gs`. Vorgeschichte: `2026-11-11-s2-3-acpm-rea.md` (Nachtrag 2, 10, 11).

## Ergebnis in einem Satz
**Nein.** In dieser ACPM-Firmware schickt der SICD-Eintritt dem AoC absichtlich keine Meldung, und MIF kann im SICD nicht abschalten, weil die Firmware die MIF-Anforderung des AP nur in Modi ≥ 4 (SLEEP) abgibt. Das hängt nicht am Kernel – Android läuft auf derselben Firmware und schickt nichts Zusätzliches. `sicd_mif = 0` und „SICD Timed Stats: Counter 0“ beim AoC sind damit der Android-Zustand, kein Fehler des Ports.

## 1. AoC-Seite (A32, `apm_mailbox.cc`) – belegt
- **Objekt** `APMMailbox` (Konstruktor `FUN_7801a036`): Mailbox-Basis AoC-Sicht **0xBE030000**, Senderegister +0x80, Empfang +0x88, 2 Datenwörter, IRQ 0xF3, Zustandsmaschine „MAILBOX_FSM“ mit Tabelle **0x40080DE4** (Einträge zu 15 B: Name, Art 1 = Zustand / 2 = Übergang, Ereignis, Folgezustand, Aktion).
- **Empfang:** `FUN_4001d460` (ApmMessageCallback) legt {Interrupt-Bits, Datenwort 0, Datenwort 1} in eine Warteschlange; die Aufgabe `FUN_4001d534` (Zeilen 0x1b8–0x1dc in `apm_mailbox.cc`) wertet aus:
  | Bits (allein) | Log | Ereignis |
  |---|---|---|
  | 0x20 | „Wakeup only msg received“ | 0 EVT_WAKEUP_MSG |
  | 0x10 | „Sleep only msg received“ | 1 EVT_SLEEP_MSG |
  | 0x80 | „SICD only msg received“ | 2 EVT_SICD_MSG |
  | mehrere aus 0x08/0x10/0x20/0x80 | – | 3 EVT_CHECK_STATE |
  | 0x08 | „SLC only msg received“ | Datenwort 1: Bit 1 → 4 EVT_AP_IDLE, sonst Bit 0 = 1 → 6 EVT_AP_SICD, Bit 0 = 0 → 5 EVT_AP_SLEEP |
  | 0x40 | – | Antwort an APM (Kanal 6) + `FUN_4001d814` (AoC-Taktwurzel umschalten) |
  | 0x01 | – | `FUN_400190e0` (Rückmeldung VoltageSwitch) |
- **„SICD only msg received“** = Bit 7 allein, d. h. eine ausdrückliche SICD-Meldung der APM.
- **Übergänge (Tabelle 0x40080DE4):** IDLE –SLEEP_MSG→ SLEEP (`FUN_4001cfa0` „Enter Sleep“), IDLE –SICD_MSG→ SICD (`FUN_4001d04a` „Enter SICD“), SLEEP/SICD –WAKEUP_MSG→ IDLE (`FUN_4001d12a` „Exit Sleep“ / `FUN_4001d1ca` „Exit SICD“), jeder Zustand –CHECK_STATE→ CHECK_x (`FUN_4001d0de`: „Send AP status check to APM“, Wort 0x07000000 auf AoC-Kanal 3), CHECK_x –AP_IDLE/AP_SLEEP/AP_SICD→ IDLE (`FUN_4001d250`) / SLEEP / SICD.
- **Was STATE_SICD tut (`FUN_4001d04a`):** gibt die MIF-Stimme von App 29 (0x1D) frei (`_DAT_400b7438`, vtable +0x48 mit Typ 2), setzt das Merkerwort „AP im Schlaf“ (+0xDE2, zählt dann AoC→APM-Nachrichten), startet die Zeitstatistik 0x21 (vermutlich „SICD Timed Stats“). **Anders als „Enter Sleep“** ruft es die vier `power_change_cb_entries_` nicht auf (Sleep: Aufruf mit 1, Statistik 0x20, Merker +0x84). Keine Spannungs- oder Taktänderung in den Aktionen. „Exit SICD“ fordert App 29 wieder an.
- **Andere Ereignisquellen:** keine – `FUN_40011548` wird für diese Zustandsmaschine nur aus der Mailbox-Aufgabe aufgerufen. Der Debug-Befehl `ap_sleep_notify` („Notify AOC of AP entering/exiting deep sleep“, `FUN_4006c252/288`) erzeugt nur `CMD_AP_STATE_TRANSITION` (0xD5) Deep-Sleep, kein SICD.

## 2. ACPM-Seite – belegt
- **Kanaltabelle** 0x9210 + id·0x48. Mailbox **0xA7620000** (AP-Adresse 0x17620000) hat die Kanäle 0x10–0x17 mit den Masken 0x01, 0x02, 0x04, 0x08, **0x10, 0x20, 0x80**, 0x40 – genau die Bits, die der AoC auswertet. Senden: `FUN_0001daa0(ch)` → acpm_ops[3] `FUN_00007e44` schreibt die Maske nach Basis + 0x20.
- **Wer sendet was an den AoC** (alle Aufrufer von `FUN_0001daa0`):
  - Kanal 0x14 (Bit 0x10, Sleep): SLC-Plugin-Extern Befehl 0 „slcslp“ (0x16ff8, Senden bei 0x17050) und SLC-IPC-Befehl 0x30 Wert 2 (0xc7b8).
  - Kanal 0x15 (Bit 0x20, Wakeup): Extern Befehl 1 „slc_wak“ (0x170ba), IPC-Befehl 0x30 Wert 0 (0xd354), PMON-Pfad 0x16e68.
  - **Kanal 0x16 (Bit 0x80, SICD): nur IPC-Befehl 0x30 Wert 1 (0xd366/0xd368)** im SLC-IPC-Handler `FUN_0000c4c0` (Sprungtabelle 0x23880[0x30] = 0xc7a0). Befehl kommt vom AP (Kanal 10 = `IPC_AP_SLC`, Format {0, Wert, Befehl, …}) oder in Kurzform (Befehl ≪ 24) von einer Mailbox.
- **Bedingungen in flexpmu `FUN_00012954` (Eintritt) / `FUN_000130f4` (Austritt)**, Modus = `CPU_INFORM`:
  - SLEEP (Modus ≥ 4), letzter Kern in Cluster 0: 0x12dbe `slcslp(0)` → Sleep-Meldung an den AoC; Austritt `slc_wak` → Wakeup.
  - **SICD (Modus 3): 0x12efe `slcslp(1)`** – setzt im SLC-Zustandsbyte 0x25758 Bit 1 (SICD), löscht Bit 2 (AP an) und **überspringt die Meldung** (0x1703e `tst r5,r3; bne 0x17054`). Austritt 0x13238 `slc_wak`: Wakeup nur bei gelöschtem SICD-Bit (0x170a8), danach Bit 1 löschen. Der AoC erfährt vom SICD also nichts.
  - Der AoC könnte SICD nur durch Nachfragen erfahren: seine Statusabfrage ist der SLC-Befehl 7 (`SLC_STATE`, Android 0xd007); Antwort 0xcab4: Bit 0 = SICD, 1 = AP an, 2 = SLC an, 3 = MIF an (aus 0x25758 Bits 1–4). Er fragt aber nur, wenn mehrere Meldebits gleichzeitig ankommen.
- **MIF im SICD – Aussage „`ent_mif` nur für Modus ≥ 4“ geprüft:**
  - Einziger direkter Aufruf von `ent_mif` (`FUN_0001c0b0`): 0x12b9e mit 0x10000 (= AP-Anforderer), davor 0x12ad0 `cmp Modus,#3; bhi` → nur Modus > 3. Gegenstück `exi_mif(1)` in `FUN_000130f4` ebenfalls nur für Modus ≥ 4 (Zeile 9581).
  - **Neu:** `ent_mif` selbst kennt SICD: 0x1c146 (Modus ≤ 3 → Zweig `SLCNM`, SLC ohne Leeren) und 0x1c29c (Modus = 3 → Zähler FLEXPMU_DBG +0x19C = Androids „[SICD] MIF seq down“, DID_MIF_COUNT_SICD). Ein zweiter Weg (Freigabe durch andere Anforderer, Adresse von `ent_mif` in der Zeigertabelle 0x26358–0x26380 neben `exi_mif`, `ent_slc`, `exi_slc`) ist also vorgesehen.
  - Abschalten verlangt aber, dass **kein** Anforderer übrig ist (+0x168 = 0). Das AP-Bit wird im SICD nie abgegeben → MIF bleibt an, egal was AoC und andere freigeben. Der SICD-Zweig in `ent_mif` ist auf gs101 unerreichbar (vermutlich gemeinsamer Code mit anderen SoCs).
- **Android:** `exynos-cpupm` ruft im SICD nur `cal_pm_enter(SYS_SICD)` (CPU_INFORM 3) und Notifier (ehld, tty). `slc_acpm.c` sendet nur `PT_*` (0xd001–0xd005), `SLC_PLDTRC` 0x6a, `SLC_STOP` 0x6b (dazu eine debugfs-Durchreiche). Befehl 0x30 sendet kein gs101-Treiber.

## 3. Folgerung
- **Belegt:** In dieser Firmware gibt es keinen wachen Leerlauf mit MIF aus. Dem AoC wird SICD nicht gemeldet; selbst wenn er alle Stimmen abgäbe, hielte die AP-Anforderung MIF an. Das gilt für Android genauso.
- **Vermutet:** Auch auf einem Android-Gerät stehen „[SICD] MIF seq down“ = 0 und der SICD-Zähler des AoC auf 0 (prüfbar an einem Stock-Gerät: debugfs `flexpmu_dbg/lpm_count`, AoC `sys stats`).
- **Für den Port:** nichts zu ändern. Möglich, aber nicht wie Android und ohne erwarteten Stromgewinn: vor/nach jedem SICD SLC-IPC 0x30 (Wert 1/0) auf Kanal 10 senden → AoC „Enter SICD“ (nur App-29-Stimme fällt, MIF bleibt an). Nicht empfohlen. Der Abstand zu Androids Wachstrom liegt woanders.
- **Unsicher:** Zuordnung AoC 0xBE030000 ↔ ACPM 0xA7620000 nur über die übereinstimmenden Bitmasken und Befehle (7, 8) erschlossen; die zur Laufzeit eingetragenen PMU-Interrupt-Handler (Weg der AoC-MIF-Freigabe zu `ent_mif`) sind statisch nicht aufgelöst; Xtensa-Kopien von `apm_mailbox.cc` (0x89d…, 0xa59…) nicht untersucht.
