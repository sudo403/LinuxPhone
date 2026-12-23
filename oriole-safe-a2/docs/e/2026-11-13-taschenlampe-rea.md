# Taschenlampe (LM3644TT): wie Android sie ansteuert – REA 2026-11-13

Quelle: Kamera-HAL aus `vendor.img` → `/apex/com.google.pixel.camera.hal.apex` → `liblyric_hwl.so` (Treiber `lyric/drivers/flash/lm3644/flash_lm3644_base.cc`) und `liblyric_base.so` (`lyric_api::FlashDeviceSpec`). Ghidra-Projekt `quellen/ghidra-lyric` (Ghidra-Adresse = Dateiadresse + 0x100000), Dekompilate `e5-lampe*`.

## Gerätebeschreibung (`FlashDeviceSpec`, Daten bei Datei-Offset 0x122e50, geladen in `FUN_00d22490`)
| Offset | Wert | Bedeutung | Beleg |
|---|---|---|---|
| +0x04 | 2 | Zahl der Stromquellen (beide LEDs) | Prüfung `torch_currents_ma.size() == num_current_sources` |
| +0x08 / +0x0c | 1,954 / 360 mA | Torch-Bereich je LED | Bereichsprüfung in `FUN_00d7f480` |
| +0x18 | 2,8 mA | Torch-Schritt | Code = (I − 1,954) / 2,8, abgeschnitten |
| +0x10 / +0x14 / +0x1c | 10,9 / 1500 / 11,73 mA | Blitz: Bereich und Schritt | `FlashLevelFromStrobeCurrent` |
| +0x20, +0x28 | 57,5 mA | Vorgabe-Torchstrom; +0x28 ist zugleich die Deckelung in `flashlight_level_calculation.cc` | `FUN_00d7dff0` (Vorgabe 57,5, wenn `vendor.camera.debug.flash_led_torch_brightness` fehlt), `FUN_008a57f0` |
| +0x24, +0x2c, +0x30 | 125 mA | sehr wahrscheinlich die Obergrenze der Taschenlampen-Stärke (Rolle der drei Felder nicht einzeln belegt) | Lage im Datensatz neben den 57,5-Feldern |
| +0x38, +0x3c | 600 mA | Blitz-Vorgabe je LED | `FUN_00d7dff0` (Vorgabe 600) |

## Ablauf beim Einschalten (`FUN_00d7f480`)
- Sind beide Ströme gleich: nur Register 0x05 = Code | 0x80 (LED2 folgt LED1). Sonst erst Register 0x06 (LED2), dann 0x05.
- Stufen der Android-API (`TorchCurrentsFromFlashLevel`): Strom = 1,954 mA + 2,8 mA × (Stufe − 1), für beide LEDs gleich; Stufe aus Strom = runden((I − 1,954) / 2,8) + 1. Vorgabe 57,5 mA → Stufe 21; 125 mA → Stufe 45.

## Umsetzung bei uns (r207)
- Treiber `leds-lm3644` macht es schon gleich (Register 0x05 mit Bit 7, HWEN nur beim Leuchten).
- DT `led-max-microamp = <125160>` → 45 Stufen, höchste Stufe 125,2 mA je LED (bisher 64 Stufen bis 178 mA).
- **Bewusste Abweichung:** Die LED-Klasse kennt keine Vorgabe-Helligkeit. Phosh schaltet mit der zuletzt gewählten bzw. vollen Helligkeit ein; Androids Vorgabe wäre Stufe 21 von 45. Offen: Blitz für Fotos (10,9–1500 mA, Vorgabe 600 mA je LED).
