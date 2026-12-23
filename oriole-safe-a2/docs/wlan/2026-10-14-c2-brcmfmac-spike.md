# C.2 Spike: brcmfmac auf dem BCM4389 (Pixel 6) – Ergebnis

Stand 2026-10-14. Wegwerfcode: Kernel-Zweig `spike-brcmfmac` (linux/), pmaports-Zweig
`spike/brcmfmac` (Patch 0012, pkgrel 33–44). Logs unter `docs/wlan/2026-10-14-c2-spike/`.

## Frage

Reicht der Upstream-Treiber brcmfmac (mit kleinen Anpassungen) für den BCM4389 C1 mit der
Stock-Firmware 20.101.91, oder brauchen wir Googles bcmdhd?

## Ergebnis

**Entscheidung (Nutzer, 2026-10-14): bcmdhd.** brcmfmac erreicht Scan und WPA2-Verbindung,
der Datenpfad stürzt die Firmware aber nach wenigen hundert Paketen ab, mit wechselnden
Ursachen. Jede Abweichung zwischen brcmfmac und dem Protokoll dieser Firmware muss einzeln
gefunden werden; bcmdhd ist für genau diese Firmware gebaut.

## Nötige Anpassungen an brcmfmac (alle gefunden, alle mit Beleg im Log)

| # | Problem | Ursache | Anpassung (wie bcmdhd) |
|---|---------|---------|------------------------|
| 1 | Chip-ID unbekannt | 4389 fehlt in brcmfmac | IDs 0x4389/0x4441, RAM-Basis 0x200000, `WCC_SEED` |
| 2 | RAM 15 MB statt 2,75 MB | SOCRAM-Maske für SYSMEM-Kern | SYSMEM: 8 ROM- + 21 RAM-Bänke, ROM überspringen |
| 3 | Oops beim FW-Download | RAM endet bei 0x4A0000, BAR2-Fenster nur 4 MB | Fenster über PCI-Konfig 0x84 verschieben |
| 4 | FW-Trap nach 18 ms (`Failed to take core 0x812 out of reset`) | CA7-Weg gibt D11 selbst frei | D11 nur abschalten, FW gibt frei |
| 5 | Erste IOCTL: `No PKTID available` | FW meldet 1535 RX-Puffer, brcmfmac hat 1024 IDs | `max_rxbufpost` ≤ 512 |
| 6 | FW-Trap `h2d livelock error` | FW prüft `cmn_hdr.epoch` | Epoche `seqnum % 253`, Start 254 |
| 7 | Verbinden: `join` → BADSSIDLEN, `SET_SSID` → BUFTOOSHORT | FW (WLC 14.4) will `wl_extjoin_params_v1_t` | Join-Struktur v1 |
| 8 | (ohne Wirkung) | – | H2D-Phasenbit 0x80 je Ringumlauf |

## Offen geblieben (Datenpfad)

- Nach ~500–700 empfangenen Paketen: `EL: 30 8f58` (`EVENT_LOG_TAG_PCI_ERROR`), Trap
  `pc 27489a`; `r8` zeigt in den RX-Complete-Ring (Eintrag 572/576). Danach antwortet die FW
  nicht mehr.
- Einmal Trap schon beim ersten TX-Paket (`r6 304377`), ohne PCI-Error-Zeile.
- Nach einem Trap startet brcmfmac den Chip nicht neu (bcmdhd macht FLR); Abhilfe im Spike:
  PCIe-Controller unbind/bind (Chip stromlos).

## Was bestätigt ist (gilt auch für bcmdhd)

- C.1-Link trägt Firmware-Download, IOCTLs, Scan und Verbindung (INTx über die geteilte SPI).
- Firmware/NVRAM/CLM aus Stock passen (`Google.O6sub6`, FWID `01-68777be5`).
- Firmware-Fähigkeiten: `sta ap` `sae extsae mfp` `p2p mchan rsdb` `he 160 6g` `fbt` `gcmp`.
- Alle DMA-Puffer liegen unter 4 GB (32-Bit-Maske, swiotlb `0xec…–0xef…`), Ringe in CMA
  (`0xb08…`, `0xf0a…`); beide Bereiche sind für den Chip erreichbar.
