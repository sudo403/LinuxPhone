#!/usr/bin/env python3
# Kamera K.6b: C-Tabellen für den s5kgn1-Treiber aus der REA-Auswertung der HAL
# (k6_sensor_tabellen.py → gn1.json, Google-proprietär, nicht im Repo).
# Aufruf: python3 -I k6_gn1_c.py <gn1.json>  → C-Quelltext auf stdout
import json
import sys

# Modi der Standard-Einstellung v1 (Oriole), FLL-Register = Zeilen (ohne den 240-fps-Modus)
MODI = [(4080, 3072), (4080, 2288), (2032, 1536)]

# Register, die der Treiber selbst schreibt (Belichtung/Verstärkung kommen aus den Controls)
EIGENE = {0x0202, 0x0204, 0x020e}


def seq(name, regs, eigene=frozenset()):
    zeilen = [f'static const struct cci_reg_sequence {name}[] = {{']
    for a, v in regs:
        if a in eigene:
            continue
        zeilen.append(f'\t{{ CCI_REG16(0x{a:04x}), 0x{v:04x} }},')
    zeilen.append('};')
    return '\n'.join(zeilen)


def main(pfad):
    d = json.load(open(pfad))
    init = next(t for t in d['tabellen'] if t['name'].startswith('init_v1'))
    boot = d['steuerregister']['boot_sequenz']
    variante = d['modussaetze'][0]
    out = ['/* Erzeugt mit tools/lyric-tuning/k6_gn1_c.py aus Googles HAL (REA K.6) */', '']
    out.append('/* Boot-Sequenz der HAL, danach 48 ms */')
    out.append(seq('gn1_boot_regs', boot))
    out.append('')
    out.append(f'/* Einstellungen v1 ({len(init["regs"])} Zugriffe, Firmware-Patch per 0x6F12) */')
    out.append(seq('gn1_init_regs', init['regs']))
    for w, h in MODI:
        m = next(m for m in variante['modi'] if (m['width'], m['height']) == (w, h))
        out.append('')
        out.append(f'/* {w}x{h}: FLL {m["frame_length_lines"]}, LLP {m["line_length_pck"]}, '
                   f'VT {m["pixel_rate_vt"]}, OP {m["pixel_rate_op"]}, bis {m["fps_max"]} fps, '
                   f'Reserve {m["integration_time_margin"]} */')
        out.append(seq(f'gn1_mode_{w}x{h}_regs', m['regs'], EIGENE))
    print('\n'.join(out))


if __name__ == '__main__':
    main(sys.argv[1])
