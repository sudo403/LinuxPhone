# SPDX-License-Identifier: GPL-3.0-or-later
"""libcamera tuning files (simple IPA, software ISP) from Android's camera tuning.

Ported from the Pixel 6 port's tools/lyric-tuning (k5a_lsc.py, k5b_look.py, k5a_yaml.py). Sensors:
- imx355 (front, "medusa"): CCM at BV 940..1150, CLUT at BV -3.05..0.81, exposure with gcam AE + Ltm (HDRnet).
- imx386 (rear ultra wide, "sandworm"): CCM at BV 900..1150, CLUT at BV -2.41..0.81, exposure with Agc, no Ltm.
- s5kgn1 (rear main, "nagual"): CCM at BV 900..1150, CLUT at BV -4.13..0.81; the generator writes Agc, the package
  replaces it with the blocks of gn1.py (Af, GcamAe, Ltm) and the noise model with Android's HQDNS table.

- Awb (bayes): Android's grey points (reference_point_list) as colourGains (1/(R/G), 1/(B/G)).
- Ccm: set "natural" (without faces) at medium brightness. Android's colour temperature ranges overlap; inside an
  overlap it blends, otherwise the matrix of the range applies. That is modelled with two support points per matrix
  (libcamera interpolates linearly).
- Lsc: the four tables of the bright BV level, G = mean of Gr and Gb; ranges as plateaus like the Ccm.
- Look: Android's RGB tone curve (65 points) and the 17^3 colour table (CLUT) of the normal BV level. The dark level
  is neutral -> gainFade.
"""
import json

SENSORS = {
    'imx355': {
        'head': ['# Pixel 6 (google-oriole) front camera IMX355. Values derived from the Android camera tuning of the',
                 '# device (Pixel 6 port, K.5a: tools/lyric-tuning/k5a_yaml.py). Local, not for upstream.'],
        'ccm_bv': (940, 1150),
        'clut_range': 'BV -3.05..0.81 / CCT 1..4800',
        'exposure': 'gcam',
        'tuning': 'slider_front_medusa_normal.binarypb',
        'awb': 'medusa',
    },
    'imx386': {
        'head': ['# Pixel 6 (google-oriole) rear ultra wide camera IMX386. Values derived from the Android camera',
                 '# tuning of the device (Pixel 6 port, K.6a: tools/lyric-tuning/k5a_yaml.py --sensor imx386).',
                 '# Local, not for upstream.'],
        'ccm_bv': (900, 1150),
        'clut_range': 'BV -2.41378..0.81 / CCT 1..4800',
        'exposure': 'agc',
        'tuning': 'slider_rear_sandworm_wide.binarypb',
        'awb': 'sandworm',
    },
    's5kgn1': {
        'head': ['# Pixel 6 (google-oriole) rear main camera GN1. Values derived from the Android camera',
                 '# tuning of the device (Pixel 6 port, K.6c: tools/lyric-tuning/k5a_yaml.py --sensor s5kgn1).',
                 '# Local, not for upstream.'],
        'ccm_bv': (900, 1150),
        'clut_range': 'BV -4.13..0.81 / CCT 1..4800',
        'exposure': 'agc',
        'tuning': 'slider_rear_nagual_normal.binarypb',
        'awb': 'nagual',
    },
}

# Levels above BV in the LSC tree (main camera) and the value whose node is taken: exposure <= 66.7 ms like our
# longest frame duration, LED (torch) off
LSC_CHOICE = {'EXPOSURE_TIME_MSECS': 66.667, 'LED': 0.0}


def one(node, name, default=None):
    w = node.get(name)
    return w[0] if w else default


def roundtrip(x):
    """The original chain stored these intermediate results as JSON files."""
    return json.loads(json.dumps(x))


# --- LSC (k5a_lsc.py) ----------------------------------------------------------------------------------------------

def _bv_level(level):
    """Descend to the BV level (LSC_CHOICE per level); a missing lower bound means -infinity."""
    while one(level, 'type') != 'BV':
        kind = one(level, 'type')
        value = LSC_CHOICE[kind]
        for n in level.get('nodes', []):
            low = one(n, 'lower')
            if (low is None or low <= value) and value <= one(n, 'upper'):
                level = one(n, 'child_level')
                break
        else:
            raise ValueError('%s: no node for %s' % (kind, value))
    return level


def lsc_tables(tuning):
    tts = one(one(tuning, 'tuning_tree_set'), '[apcamera.whitechapel.TuningTreeSet]')
    top = _bv_level(one(one(tts, 'lsc'), 'dynamic_top_level'))
    tables = []
    for n in top.get('nodes', []):
        for k in one(n, 'child_level').get('nodes', []):
            dp = one(one(k, 'dynamic_param'), '[apcamera.whitechapel.LscDynamicParam]')
            t = one(dp, 'lsc_tables')
            tables.append({'outer': [one(n, 'lower'), one(n, 'upper')],
                           'inner': [one(k, 'lower'), one(k, 'upper')],
                           'width': one(t, 'width'), 'height': one(t, 'height'),
                           **{c: one(t, 'lsc_grid_gain_' + c) for c in ('r', 'gr', 'gb', 'b')}})
    return roundtrip(tables)


# --- look (k5b_look.py) --------------------------------------------------------------------------------------------

def _param(node, kind):
    return one(node, '[apcamera.whitechapel.%s]' % kind)


def _leaves(dyn, kind, path=''):
    out = []
    for n in dyn.get('nodes', []):
        rng = '%s%s %s..%s' % (path, one(dyn, 'type'), one(n, 'lower'), one(n, 'upper'))
        child = one(n, 'child_level')
        if child:
            out += _leaves(child, kind, rng + ' / ')
        else:
            out.append((rng, _param(one(n, 'dynamic_param'), kind)))
    return out


def look(tuning):
    tts = one(one(tuning, 'tuning_tree_set'), '[apcamera.whitechapel.TuningTreeSet]')
    result = {}
    for block, kind in (('gamma', 'Gamma'), ('clut', 'Clut'), ('ltm', 'Ltm'), ('rgb_yuv', 'RgbYuv'),
                        ('prc', 'Prc'), ('skind', 'Skind')):
        b = one(tts, block)
        if not b:
            continue
        sp = _param(one(b, 'static_param', {}), kind + 'StaticParam') or {}
        dyn = one(b, 'dynamic_top_level')
        result[block] = {'static': sp, 'dynamic': []}
        if dyn:
            for rng, dp in _leaves(dyn, kind + 'DynamicParam'):
                result[block]['dynamic'].append({'range': rng, 'param': dp})
    return roundtrip(result)


# --- YAML (k5a_yaml.py) --------------------------------------------------------------------------------------------

def plateaus(ranges):
    """[(from, to, value)] with overlapping or separate ranges -> sorted support points [(ct, value)].

    Every value holds in its range without the overlaps with its neighbours; between the plateaus libcamera
    blends linearly (like Android in overlaps or gaps)."""
    ranges = sorted(ranges, key=lambda b: b[0])
    points = []
    last = len(ranges) - 1
    for i, (lo, hi, value) in enumerate(ranges):
        # at the edges one point is enough, libcamera holds the value outside
        a = max(lo, ranges[i - 1][1]) if i > 0 else None
        b = min(hi, ranges[i + 1][0]) if i < last else None
        a = b if a is None else a
        b = a if b is None else b
        if a > b:   # range completely covered: take the middle
            a = b = (lo + hi) // 2
        points.append((a, value))
        if b != a:
            points.append((b, value))
    cts = [c for c, _ in points]
    assert cts == sorted(cts) and len(set(cts)) == len(cts), cts
    return points


def ccm_points(cc, ccm_bv):
    natural = one(one(one(cc, 'ccm_tuning_table'), 'ccm_set'), 'ccm_selection_set_natural')
    for bvl in natural.get('ccm_selection_bv_list', []):
        bv = one(bvl, 'bv_value')
        if (one(bv, 'bv_down'), one(bv, 'bv_up')) == ccm_bv:
            ranges = []
            for reg in bvl.get('region_list', []):
                c = one(reg, 'cct_value')
                ranges.append((one(c, 'cct_down'), one(c, 'cct_up'), one(one(reg, 'ccm_value'), 'ccm')))
            return plateaus(ranges)
    raise ValueError('BV %s not found' % (ccm_bv,))


def grey_points(basic):
    pts = []
    for p in one(basic, 'reference_point_list').get('reference_point_list', []):
        pts.append((one(p, 'cct'), 1.0 / one(p, 'rg'), 1.0 / one(p, 'bg')))
    return sorted(pts)


def lsc_points(tables):
    bright = [t for t in tables if t['outer'][1] > 0]
    ranges = []
    for t in bright:
        g = [(a + b) / 2 for a, b in zip(t['gr'], t['gb'])]
        ranges.append((max(t['inner'][0], 1), t['inner'][1], (t['r'], g, t['b'])))
    return bright[0]['width'], bright[0]['height'], plateaus(ranges)


def numbers(values, per_line, indent, fmt='{:.4f}'):
    lines = []
    for i in range(0, len(values), per_line):
        lines.append(indent + ', '.join(fmt.format(w) for w in values[i:i + per_line]))
    return ',\n'.join(lines)


def look_section(lk, clut_range):
    o = ['  - Look:', '      # Android RGB tone curve and colour lookup table (CLUT, ' + clut_range + ')']
    gx = lk['gamma']['static']['gamma_x'][0]
    gy = lk['gamma']['dynamic'][0]['param']['gamma_r'][0]
    o.append('      toneCurve:')
    o.append('        x: [')
    o.append(numbers(gx, 13, '            ', '{:.6f}'))
    o.append('          ]')
    o.append('        y: [')
    o.append(numbers(gy, 13, '            ', '{:.6f}'))
    o.append('          ]')
    tab = [e for e in lk['clut']['dynamic'] if e['range'] == clut_range][0]['param']
    o.append('      clut:')
    o.append('        size: 17')
    # one list of 17x17 values per R index (libcamera's YAML allows at most 1000 entries per list)
    for name in ('u', 'v'):
        values = tab['lut_' + name][0]
        o.append('        %s:' % name)
        for r in range(17):
            o.append('          - [')
            o.append(numbers(values[r * 289:(r + 1) * 289], 17, '              ', '{:.4f}'))
            o.append('            ]')
    o.append('      gainFadeStart: 8.0')
    o.append('      gainFadeEnd: 24.0')
    return o


def exposure_gcam():
    # Google's exposure (gcam AE through the gcam-ae service of oriole-camera); without the service the Agc
    # fallback (own values: protect highlights, in the dark down to 15 fps like Android's front viewfinder)
    return ['  - GcamAe:',
            '      socket: /run/gcam-ae.sock',
            '      maxExposureTime: 66667',
            '      lowLightGain: 4.0',
            '      fallback:',
            '        highlightQuantile: 0.02',
            '        highlightTarget: 0.9',
            '        highlightMinMsv: 1.5',
            '        maxFrameDuration: 66667',
            '        longFrameGain: 4.0',
            # local tone mapping with Google's HDRnet (weights in this package)
            '  - Ltm:',
            '      model: /usr/lib/gcam-oriole/hdrnet0.hdrw',
            '      gridFilter: 0.75']


def exposure_agc():
    # own control loop (gcam AE only knows the front camera tuning "OrioleFront"), without LTM
    return ['  - Agc:',
            '      highlightQuantile: 0.02',
            '      highlightTarget: 0.9',
            '      highlightMinMsv: 1.5',
            '      maxFrameDuration: 66667',
            '      longFrameGain: 4.0']


DENOISE_TAIL = [
    '      strength:',
    '        gain: [ 1.0, 4.0, 16.0, 64.0 ]',
    '        value: [ 1.0, 1.25, 2.0, 2.5 ]',
    '      rbFactor: 1.4',
    # chroma noise at half resolution, thresholds 2 sigma (luma) / 3 sigma (chroma)
    '      chroma:',
    '        gain: [ 1.0, 64.0 ]',
    '        value: [ 1.0, 1.0 ]',
    '        guide: 2.0',
    '        range: 3.0',
    # temporal, minimum weight of the current frame (Android min_curr_weights 0.4), motion 2-5 sigma
    '      temporal:',
    '        gain: [ 1.0, 8.0, 64.0 ]',
    '        value: [ 0.5, 0.35, 0.3 ]',
    '        scale: 0.25',
    '        motion: [ 2.0, 5.0 ]',
    # sharpening (unsharp mask with coring, like Android's nsmix/sharp)
    '      sharpen:',
    '        gain: [ 1.0, 16.0, 64.0 ]',
    '        value: [ 0.8, 0.5, 0.25 ]',
    '        coring: [ 0.004, 0.008, 0.012 ]',
    '        halo: 0.02',
    # share of the cross-colour detail in the demosaic = Android's dmsc hpf_power per gain
    '      demosaic:',
    '        gain: [ 1.0, 4.0, 32.0, 64.0, 128.0 ]',
    '        value: [ 0.5, 0.4, 0.4, 0.2, 0.08 ]',
]


def generate(sensor, cc, basic, lsc, lk):
    """The generator output of k5a_yaml.py (lines without trailing newline)."""
    prof = SENSORS[sensor]
    o = ['# SPDX-License-Identifier: CC0-1.0', '%YAML 1.1', '---']
    o += prof['head']
    o += ['version: 1',
          'algorithms:',
          '  - BlackLevel:',
          '      blackLevel: 4096',
          '  - Awb:',
          '      algorithm: bayes',
          '      initialColourTemperature: %s' % one(basic, 'initial_cct'),
          '      colourGains:']
    for ct, gr, gb in grey_points(basic):
        o.append('        - ct: %s' % ct)
        o.append('          gains: [ {:.4f}, {:.4f} ]'.format(gr, gb))
    o += ['      AwbMode:',
          '        Auto:',
          '          lo: 2000',
          '          hi: 7500',
          '      priors:',
          '        - lux: 0',
          '          ct: [ 2000, 7500 ]',
          '          probability: [ 1.0, 1.0 ]',
          '      transversePos: 0.02',
          '      transverseNeg: 0.02',
          '  - Ccm:']
    ccm_bv = prof['ccm_bv']
    o.append('      # Android "natural" set at BV %s..%s' % ccm_bv)
    o.append('      ccms:')
    for ct, m in ccm_points(cc, ccm_bv):
        o.append('        - ct: %s' % ct)
        o.append('          ccm: [ ' + ',\n                 '.join(
            ', '.join('{:8.4f}'.format(x) for x in m[r * 3:r * 3 + 3]) for r in range(3)) + ' ]')
        o.append('          offsets: [ 0, 0, 0 ]')
    width, height, points = lsc_points(lsc)
    o.append('  - Lsc:')
    o.append('      # gains over the full pixel array, outer nodes on its edges')
    o.append('      grid: [ %s, %s ]' % (width, height))
    # only the luminance part fades out (colour stays), thanks to denoising only from gain 16
    o.append('      gainFadeStart: 16.0')
    o.append('      gainFadeEnd: 64.0')
    o.append('      sets:')
    for ct, (r, g, b) in points:
        o.append('        - ct: %s' % ct)
        for name, values in (('r', r), ('g', g), ('b', b)):
            o.append('          %s: [' % name)
            o.append(numbers(values, width, '              ', '{:.3f}'))
            o.append('            ]')
    o += look_section(lk, prof['clut_range'])
    o.append('  - Adjust:')
    o += exposure_gcam() if prof['exposure'] == 'gcam' else exposure_agc()
    # denoising before the debayer; noise model measured from RAW pairs (gain 1-16; Android's HQDNS table is the
    # same model x ~0.55), strength by visual check, R/B like Android's std_factor
    o.append('  - Denoise:')
    o.append('      noiseModel: [ 1.89e-4, 6.4e-8, 4.0e-7 ]')
    o += DENOISE_TAIL
    o.append('...')
    return o
