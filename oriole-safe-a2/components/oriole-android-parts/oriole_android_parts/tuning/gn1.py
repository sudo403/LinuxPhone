# SPDX-License-Identifier: GPL-3.0-or-later
"""Finish the main camera (GN1, "nagual") tuning file.

The generator writes the exposure block `Agc` and the front camera's measured noise model. The package uses instead:
- the blocks of data/s5kgn1-blocks.yaml: `Af` with Google's gAF parameters (filled in from the `gaf_rear_normal_preview`
  and `actuator_tuning_rear_normal` tables in libg3a.so) but without this phone's calibration, `GcamAe` and `Ltm`;
- `noiseTable`: Android's HQDNS sigma table of the GN1 (std_lut_y of the first exposure-ratio and CCT node, gains
  1..128), applied with the scale 0.55 (= Android's sigma / sigma measured at the front camera).

The per-phone AF/PDAF calibration (AK7377 infinity/macro codes, 8x6 DCC maps from the LC898128 OIS flash) is not in
the factory image. data/s5kgn1-blocks.yaml leaves two marked lines for it (see `calibrate`).
"""
import os

from .yaml import exposure_agc, one


def af_parameters(gaf, actuator):
    """Template values from the decoded gaf_rear_normal_preview and actuator_tuning_rear_normal tables."""
    search = one(gaf, 'search_algo')
    fv = one(search, 'fv')
    steps = one(fv, 'step_table')
    logical = one(actuator, 'anchor_points_logical')

    def items(values):
        return ', '.join(str(x) for x in values)
    return {
        'range': one(actuator, 'max_position_logical'),
        'macro_logical': one(logical, 'macro'),
        'infinity_logical': one(logical, 'infinity'),
        'hyperfocal_logical': one(logical, 'hyperfocal'),
        # first BV level of the contrast search thresholds
        'flat_curve_ratio': one(one(fv, 'threshold'), 'thres_flat_curve_ratio')[0],
        'macro_distance': one(one(actuator, 'anchor_points_mm'), 'macro') / 1000,
        'search_min': one(fv, 'search_all_near'),
        'search_max': one(fv, 'search_all_far'),
        'start': one(actuator, 'initial_lens_position_logical'),
        'centre': one(fv, 'lens_pos_mid_point'),
        'coarse_from': items(one(steps, 'thres_zone_lens_pos')),
        'coarse_step': items(one(steps, 'active_bright_light')),
        'fine_step': one(one(search, 'precision'), 'step_size'),
    }

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'data')
AF_MARK = '      # @CALIBRATION:af@'
PDAF_MARK = '      # @CALIBRATION:pdaf@'
MISSING_NOTE = (
    '      # PER-PHONE CALIBRATION MISSING: the infinity/macro AK7377 codes and the\n'
    '      # PDAF DCC maps of the module are stored in the LC898128 OIS flash of each\n'
    '      # phone, not in the factory image. Until the on-phone calibration step adds\n'
    '      # them at the two markers below, the lens uses the full actuator range\n'
    '      # (infinity 0, macro 4095) with contrast AF only (no phase detection).\n')
CALIBRATED_NOTE = (
    '      # infinity/macro and the PDAF DCC maps: module calibration read from the\n'
    '      # LC898128 OIS flash of this phone by oriole-gn1-calibrate.\n')
LEVELS = [0, 64, 128, 256, 640, 1024, 2048, 4095]
GAINS = [1, 2, 4, 8, 16, 32, 64, 128]


def noise_table(full):
    tts = one(one(full, 'tuning_tree_set'), '[apcamera.whitechapel.TuningTreeSet]')
    top = one(one(tts, 'hqdns'), 'dynamic_top_level')
    cct = one(top['nodes'][0], 'child_level')
    gain = one(cct['nodes'][0], 'child_level')
    if (one(top, 'type'), one(cct, 'type'), one(gain, 'type')) != ('EXP_RATIO', 'CCT', 'GAIN'):
        raise ValueError('unexpected HQDNS tree')
    rows = {}
    for n in gain['nodes']:
        if one(n, 'lower') in GAINS:
            dp = one(one(n, 'dynamic_param'), '[apcamera.whitechapel.HqdnsDynamicParam]')
            rows[one(n, 'lower')] = one(dp, 'std_lut_y')
    if sorted(rows) != GAINS or any(len(r) != len(LEVELS) for r in rows.values()):
        raise ValueError('unexpected HQDNS gain nodes')
    o = ["      # Android's HQDNS sigma table of the GN1 (nagual tuning, std_lut_y, the",
         '      # same for all CCT and exposure ratio nodes), divided by 0.55 = Android\'s',
         '      # sigma / measured sigma of the front camera (K.5d). Own measurement of',
         '      # the GN1 still open (needs a bright static scene).',
         '      noiseTable:',
         '        scale: 0.55',
         '        levels: [ %s ]' % ', '.join(str(x) for x in LEVELS),
         '        gain: [ %s ]' % ', '.join('%.1f' % g for g in GAINS),
         '        sigma:']
    o += ['          - [ %s ]' % ', '.join(str(x) for x in rows[g]) for g in GAINS]
    return o


def blocks(af):
    with open(os.path.join(DATA, 's5kgn1-blocks.yaml')) as f:
        lines = f.read().rstrip('\n').split('\n')
    while lines and lines[0].startswith('#'):
        lines.pop(0)
    return '\n'.join(lines).format(**af).split('\n')


def finish(lines, full, af):
    agc = exposure_agc()
    i = lines.index(agc[0])
    if lines[i:i + len(agc)] != agc:
        raise ValueError('generator output: Agc block not found')
    blocks_ = blocks(af)
    lines = lines[:i] + blocks_ + lines[i + len(agc):]
    i = lines.index('      noiseModel: [ 1.89e-4, 6.4e-8, 4.0e-7 ]')
    return lines[:i] + noise_table(full) + lines[i + 1:]


def calibrate(text, infinity, macro, dcc_slope, dcc_offset):
    """Insert one phone's AF/PDAF calibration into a finished s5kgn1.yaml (for the on-phone step).

    infinity/macro: AK7377 codes; dcc_slope/dcc_offset: 48 values each (8x6 DCC maps). The standalone on-phone program
    oriole_android_parts/phone/oriole-gn1-calibrate has a copy of this function and of the template; the unit tests
    check that both give the same file."""
    if len(dcc_slope) != 48 or len(dcc_offset) != 48:
        raise ValueError('the DCC maps have 8x6 values')
    with open(os.path.join(DATA, 's5kgn1-pdaf.yaml')) as f:
        pdaf = f.read().rstrip('\n')

    def num(x):
        return '%g' % x

    def rows(values, indent):
        return (',\n' + ' ' * indent).join(', '.join(num(x) for x in values[k:k + 24]) for k in (0, 24))

    pdaf = pdaf.format(infinity=infinity, macro=macro, dcc_slope=rows(dcc_slope, 20), dcc_offset=rows(dcc_offset, 21))
    if text.count(AF_MARK + '\n') != 1 or text.count(PDAF_MARK + '\n') != 1:
        raise ValueError('calibration markers not found (already calibrated?)')
    text = text.replace(MISSING_NOTE, CALIBRATED_NOTE)
    text = text.replace(AF_MARK + '\n', '      infinity: %d\n      macro: %d\n' % (infinity, macro))
    return text.replace(PDAF_MARK + '\n', pdaf + '\n')
