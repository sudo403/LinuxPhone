#!/usr/bin/env python3
"""K.5a: Werte der Front-Abstimmung (gHAWB snapshot) kompakt ausgeben.

  python3 -I k5a_auszug.py <medusa_snapshot_cc.txt> <medusa_snapshot_basic.txt>
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pbtext  # noqa: E402


def eins(knoten, name, vorgabe=None):
    w = knoten.get(name)
    return w[0] if w else vorgabe


def ccm_saetze(cc):
    tab = eins(cc, 'ccm_tuning_table')
    for satzname in ('ccm_set', 'ccm_set_face'):
        for satz in tab.get(satzname, []):
            for auswahl, listen in satz.items():
                for i, sel in enumerate(listen):
                    print(f'== {satzname}/{auswahl}[{i}]')
                    for bvl in sel.get('ccm_selection_bv_list', []):
                        bv = eins(bvl, 'bv_value')
                        print(f'  BV {eins(bv, "bv_down")}..{eins(bv, "bv_up")}')
                        for reg in bvl.get('region_list', []):
                            c = eins(reg, 'cct_value')
                            m = eins(eins(reg, 'ccm_value'), 'ccm')
                            print(f'    CCT {eins(c, "cct_down"):5}..{eins(c, "cct_up"):5}  '
                                  + ' '.join(f'{x:8.4f}' for x in m))
                    if satzname == 'ccm_set_face':
                        break  # Gesichter-Sätze nur andeuten


def basis(b):
    print('== initial_gain', eins(b, 'initial_gain'), 'initial_cct', eins(b, 'initial_cct'))
    print('== reference_point_list (cct, R/G, B/G)')
    for p in eins(b, 'reference_point_list').get('reference_point_list', []):
        print(f'   {eins(p, "cct"):6} {eins(p, "rg"):8.4f} {eins(p, "bg"):8.4f}')
    print('== golden_module_table')
    for d in eins(b, 'golden_module_table').get('golden_module_data', []):
        print('  ', eins(d, 'calibration_type'),
              [(eins(p, 'cct'), eins(p, 'rg'), eins(p, 'bg')) for p in d.get('golden_reference_point', [])])
    iw = eins(b, 'illuminant_weight_table')
    print('== illuminant_weight_table cct_list', eins(iw, 'cct_list'))
    for e in iw.get('illuminant_cct_list', []):
        print(f'   BV {eins(e, "bv_value"):6}  {eins(e, "weight_list")}')
    rl = eins(b, 'region_list')
    print('== region_list (Graupixel-Radien) BV-Stufen:',
          [eins(x, 'bv_value') for x in rl.get('region_bv_list', [])])
    for x in rl.get('region_bv_list', [])[:1]:
        for r in x.get('region_list', []):
            print(f'   CCT {eins(r, "cct_down")}..{eins(r, "cct_up")} radius {eins(r, "radius_list")} '
                  f'weight {eins(r, "weight_list")}')
    lw = eins(b, 'luminance_weight_table')
    print('== luminance_weight_table', {k: v[0] for k, v in lw.items()})


if __name__ == '__main__':
    ccm_saetze(pbtext.lies(sys.argv[1]))
    basis(pbtext.lies(sys.argv[2]))
