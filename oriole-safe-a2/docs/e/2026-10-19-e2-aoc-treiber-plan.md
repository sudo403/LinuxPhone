# E.2 – AoC-Treiber portieren (Weg zum Lautsprecher-Ton)

Stand 2026-10-19. Ziel: Googles GPL-`aoc`-Treiber (`quellen/gm-aoc`, `quellen/gm-aoc-ipc`,
`android17-6.18-gs101`) auf Kernel 7.3 portieren, damit der AoC wirklich hochkommt.
Danach erst ALSA/Audio. Der Spike (`tools/aoc-spike/`) hat gezeigt: GSA nimmt die signierte
`aoc.bin` an und meldet „läuft", aber der AoC schreibt nie seinen Kontrollblock – er hängt
vermutlich im Bootloader bei der APM-Mailbox (0x17630000, verschlüsselte ACPM-Firmware).

## ENTSCHEIDENDER FUND (2026-10-19, GPL `gsa_core.c`)
Der AoC-Start geht **nicht** über die GSA-Mailbox:
- `gsa_load_aoc_fw_image` (prüfen+laden) → GSA-**Mailbox** 0x17C90000 Kdo 90. (Spike ok.)
- `gsa_send_aoc_cmd(GSA_AOC_START)` → `gsa_tz_send_hwmgr_state_cmd` → **Trusty-IPC** an
  `com.android.trusty.gsa.hwmgr.aoc` (HWMGR_CMD_STATE_CMD, cmd=START). Dieser hwmgr-Start
  im Secure World programmiert die **AoC-SysMMU** (IOMMU-Tabelle der signierten Firmware)
  und holt den AoC sauber aus dem Reset.
- Unser Spike nahm Mailbox-Kdo 91 (→ „Zustand 4") – lädt, aber **ohne SysMMU-Programmierung**.
  Darum bootet der AoC ohne Adressübersetzung, erster Zugriff läuft ins Leere, kein
  Kontrollblock. Ursache geklärt. **Ohne Trusty-IPC kein AoC-Start.**

## Strategie
- **GSA-Mailbox-Shim** für LOAD (Kdo 90) wie im Spike (bewährt).
- **AoC-START braucht Trusty-IPC** an den schon signiert vorhandenen hwmgr-Dienst. Dazu die
  GPL-Trusty-Transportschicht (trusty-core/ipc/irq, google-modules/trusty) portieren –
  reiner Transport, **keine** Analyse/Änderung des Secure-Codes, wir senden nur die eine
  definierte START-Nachricht wie Android. (Vorherige Sitzung: an genau diesem Transport-Port
  stoppte zweimal ein automatischer Sicherheitsfilter – Risiko beim Nutzer.)
- **Android-Infrastruktur shimmen:** cpupm (`disable_power_mode`), itmon, gs-chipid,
  dbg-snapshot, exynos-pmu-if (nur Watchdog) → Stubs bzw. bekannte Werte
  (Chip rev 0x11, typ 0x01, product 0x09845000; Board-ID 0x20302, rev 0x10000).
- **ACPM-IPC** (Reset-Callback) für den ersten Boot stubben; mainline hat `exynos-acpm.c`,
  falls später gebraucht.
- Diagnose des echten Treibers nutzen (`aoc_monitor_online` „aoc init no respond",
  Watchdog, Ramdump), statt blind zu raten.

## Risiko
Hängt der AoC wirklich in der APM-Mailbox (verschlüsselte ACPM-Firmware), hilft auch der
echte Treiber nicht. Deshalb **früh validieren:** sobald der Treiber probt und `aoc_req`
quittiert + GSA-START abgesetzt ist, zeigt `aoc_did_become_online` vs.
`aoc_monitor_online`, ob der AoC antwortet. Erst danach in den vollen Port investieren.

## Schritte
### Phase A – Trusty-Transport (damit der AoC-Start über hwmgr geht)
1. [x] **Trusty-Transport** (core/irq/virtio/ipc/mem/log, google-modules/trusty) importiert
   (cherry-pick), auf 7.3 angepasst (map_phys/unmap_phys, strscpy, ARCH_HAS_DMA_OPS),
   in drivers/Kconfig+Makefile eingehängt – **kompiliert**. Zweig `linux/ e2-aoc-treiber`,
   Commits 084338a1a (Import) + 876518e80 (7.3).
2. [x] **DT**: trusty-Knoten in gs101.dtsi (android,trusty-smc-v1 + irq/log/virtio) – DTB baut.
3. [x] **pmaports** Zweig `local/e2-aoc`: Patches 0008 (DT) + 0020 (trusty) exportiert,
   Config TRUSTY*=m, APKBUILD-Quelle + pkgrel 84, Checksummen. **Kernelbau läuft.**
4. [x] **RAM-Boot r84 + Validierung Trusty:** `modprobe trusty-core/log/virtio/ipc` →
   `trusty api version 5`, `trusty_ipc virtio0 is online`, `/dev/trusty-ipc-dev0`. ✓ (nicht
   autoloaded → modprobe nötig.)
### Phase B – AoC-Start (kleinster Test zuerst) ✅
5. [x] **Startmodul `aoc_start2.ko`**: GSA-MB 90 LOAD + tipc-hwmgr-START. Bauhinweise:
   `LOCALVERSION=` (vermagic-`+`), gegen Paket-Config (`struct module`-Größe).
6. [x] **Validierung bestanden:** hwmgr START → Zustand 2 (RUNNING); `aoc_look2.ko` fand
   **AOC_MAGIC 0xA0C00A0C bei Carveout+0x1400000**, IPC-Versionsstrings, Ramdump=0.
   **Der AoC bootet.**
### Phase C – voller Treiber (läuft)
7. [x] **gm-aoc + gm-aoc-ipc + mailbox-wc auf 7.3 portiert** (`drivers/soc/google/aoc`),
   kompiliert. **Schlanker GSA-Shim** `drivers/soc/google/gsa-aoc` (Mailbox + tipc-hwmgr,
   `gsa_load/send/unload`) statt des großen GSA-Stacks. Shims `include/soc/google/*`
   (acpm/dbg-snapshot/cpupm/pmu-if/gs-chipid), sscoredump, minimaler samsung-dma-heap.
   Gestubt: dma-heaps (nur Heap-Basisadressen), ION-fd-ioctl, IOMMU-Domäne/-IRQs optional
   (GSA programmiert die SysMMU). `SOC_GS101` lokal `def_bool y`.
8. [x] **DT**: `aoc@19000000` (reg/mbox/gsa-device/memory-region/pcu-base, **ohne** iommus),
   `mbox@176a0000` (google,mailbox-whitechapel, IRQ 72), `gsa` (gs101-gsa-v1). Carveout
   `aoc_reserve@94000000` existierte schon. DTB baut sauber (4-Zellen-Interrupts).
9. [ ] **r85 bauen + RAM-Boot:** probt `aoc`? lädt Firmware über GSA-Shim, wird AoC online
   (`aoc_did_become_online`), legt Service-Geräte an? Reihenfolge modprobe: trusty-*,
   gsa-aoc, mailbox-wc, aoc_core.
### Phase D – ALSA ✅ (2026-10-19 16:35, RAM-Boot r93)
10. [x] **gm-aoc/alsa portiert → Soundkarte → Ton aus den Lautsprechern.** YouTube/Firefox
   spielt klar über die eingebauten Lautsprecher (Firefox → PipeWire → ALSA `hw:0,0` →
   AoC TDM_0 → CS35L41 L/R). Audio-DT `gs101-oriole-audio.dtsi` (Android gs101-audio +
   raviole-audio portiert; FE `audio_playback0..N` → `aud_aoc_path` DPCM, BE `TDM_0_RX`
   → `cs35l41_l/_r` auf SPI13; `dt-bindings/sound/google-aoc.h`), 52 PCM-Geräte, 59 DAIs.
   **Vier Fehler behoben (r86→r93):**
   - (1) `CONFIG_SND_DYNAMIC_MINORS=y` – Karte -16/EBUSY (52 PCMs > 8-Geräte-Limit, Minor-Kollision).
   - (2) `codec_cfg` L/R-Präfixe (`&aoc_snd_card{codec_cfg{cfg_l/cfg_r}}`) – CS35L41-Control-Kollision.
   - (3) `clks{sys{sys@cs35l41_l/r src="BCLK" id=0 ...}}` – ohne diese findet `aoc_of_parse_clk`
     keinen Takt, `set_sys_clk` bricht ab, CS35L41 bekommt keinen SCLK → GLOBAL_EN-Timeout
     `Enable(1) failed: -110`. (clks-Fix r91)
   - (4) Stottern/Kratzen + `-14 fail to send audio to aoc`: AoC-Dienstring nur **15360 B**,
     `aoc_audio_write()` verwirft eine ganze Periode (`-EFAULT`), wenn sie nicht komplett in
     den freien Ringplatz passt; HRTIMER taktet den Lesezeiger nur alle 10 ms. Treiber bewarb
     aber `period_bytes_max=15360`/`buffer_bytes_max=98304` → PipeWire überlief den Ring.
     **Fix r92/r93:** `period_bytes_max=4096` UND `buffer_bytes_max=15360` (= Ringgröße).

### Inbetriebnahme (manuell, noch NICHT persistent)
Nach jedem (RAM-)Boot als root:
```
modprobe mailbox_wc                                   # nicht autoloaded; AoC defert sonst mit -517
echo aoc.bin > /sys/devices/platform/19000000.aoc/firmware   # → "did become online with 69 services"
# nach Kartenerscheinung (card0):
amixer -c0 cset numid=267 1    # TDM_0_RX Mixer EP1
amixer -c0 cset numid=410 1    # L DSP RX1 Source = ASPRX1
amixer -c0 cset numid=418 1    # R DSP RX1 Source
amixer -c0 cset numid=6 13     # L Analog PCM Volume (0..20; stand auf 0 = leise!)
amixer -c0 cset numid=24 13    # R Analog PCM Volume
```

### Phase E – Audio-Tiefe + Persistenz (2026-10-19, Laptop-Sitzung)
- **Audio-Tiefe – Ursache bestätigt + behoben (teilweise).** Mainline-`cs35l41` (= wm_adsp)
  lief im reinen Durchlauf, weil die **CSPL-Schutz-/Tuning-Firmware nicht geladen** war
  (`L/R DSP1 Preload Switch` = aus, keine `cs35l41-*` in `/lib/firmware`). Firmware-Auswahl
  steht bereits auf **„Protection"(9)** → Treiber fordert generisch
  `cs35l41-dsp1-spk-prot.wmfw` + `.bin` an (DT setzt **kein** `cirrus,system-name/firmware-name`,
  daher Legacy-Pfad, L und R gleich). Stock-Dateien lagen schon extrahiert auf dem
  **Baurechner** `stock/fw-aoc/` (sogar getrennte L/R-Tunings `cs35l41-dsp1-spk-prot.bin`
  vs. `R-…`, dazu `-spk-cali`/`-spk-diag`). Nach `/lib/firmware`-Kopie + Preload an lädt die
  echte Oriole-Firmware sauber (`DSP1 Firmware v0.29.0`, Tuning
  `o6Top_protect_20210720_120hpf_…17.5dB…`) auf beiden Verstärkern. **Ergebnis:** etwas mehr
  Bass, aber kein großer Sprung – das „Protection"-Tuning hat einen **120-Hz-Hochpass** und
  managt v. a. Lautstärke/Exkursion. Bei Stock-Verstärkung 13/20 **kratzt** es (Übersteuerung,
  weil **keine Kalibrierung** eingespielt ist); **lauteste kratzfreie Verstärkung = 12/20**.
  Bei 12 clean + spürbar voller (Nutzer: passt). Kein AoC-Ring-Fehler beim Kratzen → DSP-Pfad,
  nicht Puffer.
  **Weg 2 Kalibrierung – versucht 2026-10-19, blockiert.** Schutz läuft **unkalibriert**
  (`L/R DSP1 Protection cd CAL_R`=0, `CAL_STATUS`=0, `CAL_AMBIENT`=0x17/23 °C; `CSPL_ENABLE`=1) –
  darum übersteuert Verstärkung 13. **CAL_R/CAL_STATUS/CAL_CHECKSUM sind schreibbar** (acc
  `rw-v`), ließen sich also injizieren. Kalibrier-Firmware `cs35l41-dsp1-spk-cali.{wmfw,bin}`
  nach `/lib/firmware`, `DSP1 Firmware`=Calibration(10) → lädt (`o6Top_cal_20210323…withRTrace`),
  eigene Controls `… Calibration cd CAL_*` (L numid 552–556, R 611–615). **Messung scheitert:**
  Stimulus muss über PipeWire (`speaker-test -D pulse`, nicht `hw:0,0` → „Resource busy", PW hält
  EP1/pcm0p); dann floss Signal (pcm0p RUNNING, Ton hörbar), aber `CAL_R`/`CAL_STATUS` blieben
  12 s lang 0. DSP-Routing: nur `L DSP RX1/RX2 Source` (1/2), `ASP TX1/TX2`=3/4 (VMON/IMON zum
  AoC); VMON/IMON zum DSP ist chip-intern. **Fazit:** Die CSPL-Messung braucht die **proprietäre
  Cirrus-Startsequenz** (CSPL_COMMAND-Trigger o. ä. aus der Android-Cal-HAL), nicht nur
  „cali-fw + Ton". Nicht in `quellen/` (das sind Kernel-Module, nicht die HAL). Stock-Per-Unit-
  Werte stehen in der persist-Partition (NICHT im Factory-Image). **Nächster Anlauf:** Cal-HAL/
  cs_dsp-Cal-Sequenz recherchieren und die vier `CAL_*` nach der Messung in die Protection-fw
  schreiben; dann getrenntes **R-Tuning** (`R-…prot.bin`) und ggf. AoC-EQ/Bass. **Bis dahin:
  Verstärkung 12 = lauteste kratzfreie** (Nutzer: passt).
- **Paketiert 2026-11-11:** `firmware-google-oriole-audio` r1 + Gerätepaket r25 (`/usr/libexec/oriole-audio`, `oriole-audio.service`), Kaltstart geprüft, Verstärkung 10; der folgende Absatz beschreibt den Stand davor.
- **Persistenz – auf Rootfs-Ebene erledigt, Paket offen.** Bring-up-Skript
  `scripts/audio-oriole-bringup.sh` (volle Kette: Module → `aoc.bin` → auf card0 warten →
  Mixer-Routing + DSP-Preload + Verstärkung 12; idempotent, setzt bei schon laufender Karte nur
  den Mixer) auf dem Handy nach `/usr/local/bin/`, dazu `scripts/oriole-audio.service`
  (oneshot, `enabled`) → bringt Audio+Tiefe beim nächsten **E.2-Boot** automatisch hoch, unter
  r82 folgenlos. **Noch nicht kalt validiert** (kein Reboot ohne RAM-Boot-Verlust möglich).
  Controls (Namen): `TDM_0_RX Mixer EP1`=1, `L/R DSP RX1 Source`=1, `L/R DSP1 Firmware`=9,
  `L/R DSP1 Preload Switch`=1, `L/R Analog PCM Volume`=12.
  **Reproduzierbar/Paket (beim E.2-Flash):** `firmware-google-oriole-speaker` (die `cs35l41-*`
  aus `stock/fw-aoc/`) + den Dienst ins Gerätepaket (Muster wie `oriole-einschlafen`), dann
  `aoc.bin` als eigenes Paket (s. u.).
- **`aoc.bin`-Firmware-Quelle** prüfen (liegt in `/lib/firmware`, Paket/Herkunft offen) –
  für reproduzierbaren `pmbootstrap install` nötig (eigenes `firmware-google-oriole-aoc`?).
- **Dauerhaft flashen** (r93 + Gerätepaket) – braucht Freigabe; vorher Persistenz, sonst
  nach Neustart kein Ton.
- **Sicherheit (Funde des automatischen Review, Patch 0021 = Googles Treiber):**
  - [HIGH] AoC-mmap `remap_pfn_range` ohne Grenzprüfung: vor dem Mappen `vma->vm_pgoff != 0`
    und `vm_end-vm_start > PAGE_ALIGN(ring_size)` ablehnen, `aoc_ring_base` auf 0/Fehler
    prüfen, `VM_DONTEXPAND|VM_DONTDUMP` setzen. (Sonst könnte Userspace mehr Phys-Speicher
    mappen als den Ring – zusammen mit dem 0666-Knoten relevant.)
  - [MED] Weltschreibbarer AoC-Knoten (0666 im devnode-Callback) → per udev auf 0600/root
    härten oder zustandsändernde ioctls `capable(CAP_SYS_ADMIN)` prüfen.
  - [MED] Uninitialisierter Kernelspeicher: `kmalloc_array`→`kzalloc`, und `response` nur
    bei `err >= cmd_size` füllen (höchstens `min(err, cmd_size)` Byte), auf Timeout vorher
    mit Fehler raus. (Leck-Risiko beim Watchdog-/Timeout-Pfad.)
  - Einordnung: privates Einzelnutzer-Handy (Nutzer ist root) → geringe reale Angriffs-
    fläche, aber bei der Laptop-Fortsetzung mit erledigen (nah am Upstream halten, nur die
    drei Checks ergänzen).

### Pakete/Branches (Stand 2026-10-19)
- Kernel `linux/` Zweig `e2-aoc-treiber` (9 E.2-Commits ab `084338a1a`, Tag `gs101-basis`).
- pmaports `local/e2-aoc`: Patches 0008 (DT +clks +codec_cfg), 0020 (trusty), 0021 (soc google
  aoc + alsa + shims). Config: TRUSTY*, SOC_GS101, WC_MBOX, GSA_AOC, AOC_DRIVER,
  SND_SOC_CS35L41_SPI, AOC_ALSA, **SND_DYNAMIC_MINORS**. **pkgrel 93.**
- Export patches/pmaports: `local:`-Commit + `git format-patch` → 0101-….
- Geräte-Diagnose: `/sys/devices/platform/19000000.aoc/services` (Ring-Tx/Rx, Größen),
  `cat /proc/asound/card0/pcm0p/sub0/hw_params` (ausgehandelte period/buffer), dmesg
  `inconsistent write/read` (= Ring-Überlauf -14).

## Nicht anfassen (hängt das Gerät auf / geflaggt)
- AP-Lesen von 0x17630000 (APM↔AOC), 0x176A0000 roh, AoC-PCU 0x19B00000.
- Secure-World-/Trusty-/ldfw-/ACPM-Dekompilierung.

Kernel-Zweig (Baurechner `linux/`): `e2-aoc-treiber` (Basis r82-Produktionsstand).
