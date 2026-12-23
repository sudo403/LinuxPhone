#!/usr/bin/env python3
# Kamera K.6a: C-Tabellen für den imx386-Treiber aus der REA-Auswertung der HAL
# (k6_sensor_tabellen.py → imx386.json, Google-proprietär, nicht im Repo).
# Aufruf: python3 -I k6_imx386_c.py <imx386.json>  → C-Quelltext auf stdout
import json
import sys

# Modi der Standardvariante mit gleicher Linkfrequenz (pixel_rate_op 619,32 MP/s → 774,144 MHz)
MODI = [(4032, 3016), (2016, 1508), (2016, 1136)]

# Register, die der Treiber selbst schreibt (Belichtung/Verstärkung kommen aus den Controls)
EIGENE = {0x0202, 0x0203, 0x0204, 0x0205, 0x020e, 0x020f,
          0x0210, 0x0211, 0x0212, 0x0213, 0x0214, 0x0215}


def seq(name, regs):
    zeilen = [f'static const struct cci_reg_sequence {name}[] = {{']
    for a, v in regs:
        if a in EIGENE:
            continue
        zeilen.append(f'\t{{ CCI_REG8(0x{a:04x}), 0x{v:02x} }},')
    zeilen.append('};')
    return '\n'.join(zeilen)


def main(pfad):
    d = json.load(open(pfad))
    init = next(t for t in d['tabellen'] if t['name'].startswith('init_ohne_pd'))
    variante = d['modussaetze'][0]
    out = ['/* Erzeugt mit tools/lyric-tuning/k6_imx386_c.py aus Googles HAL (REA K.6) */', '']
    out.append(seq('imx386_init_regs', init['regs']))
    for w, h in MODI:
        m = next(m for m in variante['modi'] if (m['width'], m['height']) == (w, h))
        out.append('')
        out.append(f'/* {w}x{h}: FLL {m["frame_length_lines"]}, LLP {m["line_length_pck"]}, '
                   f'VT {m["pixel_rate_vt"]}, OP {m["pixel_rate_op"]}, {m["fps_aus_takt"]} fps */')
        out.append(seq(f'imx386_mode_{w}x{h}_regs', m['regs']))
    print('\n'.join(out))


if __name__ == '__main__':
    main(sys.argv[1])
