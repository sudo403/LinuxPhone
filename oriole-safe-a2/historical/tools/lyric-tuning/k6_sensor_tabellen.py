#!/usr/bin/env python3
# Kamera K.6: Registertabellen und Modusparameter der Rückkameras (GN1 „nagual“, IMX386 „sandworm“,
# zum Abgleich auch IMX355 „medusa“) aus Googles Kamera-HAL liblyric_hwl.so ziehen.
#
# Nur für genau diesen Build (Android 17 CP3A.261005.002.A1, SHA-256 unten); alle Adressen stammen aus der
# Ghidra-Analyse (Ghidra-Adresse = VA + 0x100000, siehe docs/kamera/k6/2026-10-25-k6-rea-sensoren.md).
# Statische Tabellen werden direkt gelesen; Tabellen, die die HAL erst zur Laufzeit zusammensetzt
# (statische Initialisierer, IMX386-Init), werden mit Unicorn in einer Sandbox nachgerechnet: es läuft nur
# der jeweilige Datenaufbau-Code, Bibliotheksaufrufe (operator new, memcpy, …) werden nachgebildet.
#
# Aufruf (Unicorn in einer venv: python3 -m venv v && v/bin/pip install unicorn):
#   v/bin/python -I tools/lyric-tuning/k6_sensor_tabellen.py <liblyric_hwl.so> <ausgabeordner>
# Ausgabe: gn1.json, imx386.json, imx355.json, index.json – Google-proprietäre Daten, NICHT ins Repo.
import hashlib
import json
import os
import struct
import sys

from unicorn import UC_ARCH_ARM64, UC_HOOK_CODE, UC_MODE_ARM, Uc
from unicorn.arm64_const import UC_CPU_ARM64_MAX
from unicorn import arm64_const as A

SHA256 = 'e4a430a469cb8c8dc4d5d7b03773b79eeb7c43b86707d354b0bee9e2a4de6213'
GH = 0x100000            # Ghidra-Adresse = VA + GH
K_CHIP_REVISION_GOT = 0x14074E0  # GLOB_DAT _ZN5lyric13kChipRevisionE
HEAP, STACK, TLS, STOP = 0x40000000, 0x50000000, 0x60000000, 0x7FFF0000


class Hal:
    def __init__(self, path):
        self.f = open(path, 'rb').read()
        h = hashlib.sha256(self.f).hexdigest()
        if h != SHA256:
            sys.exit('falscher HAL-Build: %s' % h)
        self.plt = self._plt()

    def _sect(self):
        f = self.f
        shoff, = struct.unpack_from('<Q', f, 0x28)
        shentsize, shnum, shstrndx = struct.unpack_from('<HHH', f, 0x3A)
        hdr = [struct.unpack_from('<IIQQQQIIQQ', f, shoff + i * shentsize) for i in range(shnum)]
        stroff = hdr[shstrndx][4]
        out = {}
        for s in hdr:
            e = f.index(b'\0', stroff + s[0])
            out[f[stroff + s[0]:e].decode()] = s
        return out

    def _plt(self):
        s = self._sect()
        f = self.f
        dynsym, dynstr, rela, plt = s['.dynsym'], s['.dynstr'], s['.rela.plt'], s['.plt']
        out = {}
        for i in range(rela[5] // 24):
            _, info, _ = struct.unpack_from('<QQq', f, rela[4] + 24 * i)
            name_off, = struct.unpack_from('<I', f, dynsym[4] + 24 * (info >> 32))
            e = f.index(b'\0', dynstr[4] + name_off)
            out[plt[3] + 32 + 16 * i] = f[dynstr[4] + name_off:e].decode()
        return out

    def u64(self, va):
        return struct.unpack_from('<Q', self.f, va)[0]

    def regs(self, va, n):
        return [list(struct.unpack_from('<QQ', self.f, va + 16 * i)) for i in range(n)]


class Emu:
    """Sandbox für einzelne Datenaufbau-Funktionen der HAL."""

    def __init__(self, hal, chip_revision=0):
        self.hal = hal
        mu = self.mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM, cpu=UC_CPU_ARM64_MAX)  # ldaprb (RCpc)
        mu.mem_map(0, 0x1480000)
        mu.mem_write(0, hal.f[:0x1463D14])
        mu.mem_map(HEAP, 0x8000000)
        mu.mem_map(STACK, 0x200000)
        mu.mem_map(TLS, 0x10000)
        mu.mem_map(STOP & ~0xFFF, 0x1000)
        mu.reg_write(A.UC_ARM64_REG_TPIDR_EL0, TLS)
        self.heap = HEAP
        self.stubs = {}
        self.calls = []
        rev = self.alloc(16)
        mu.mem_write(rev, struct.pack('<Q', chip_revision))
        mu.mem_write(K_CHIP_REVISION_GOT, struct.pack('<Q', rev))
        mu.hook_add(UC_HOOK_CODE, self._hook, begin=0x3AE000, end=0x1348520)

    def alloc(self, n):
        p = self.heap
        self.heap += (n + 15) & ~15
        return p

    def x(self, i):
        return self.mu.reg_read(getattr(A, 'UC_ARM64_REG_X%d' % i))

    def _ret(self, val=None):
        if val is not None:
            self.mu.reg_write(A.UC_ARM64_REG_X0, val)
        self.mu.reg_write(A.UC_ARM64_REG_PC, self.mu.reg_read(A.UC_ARM64_REG_LR))

    def _hook(self, mu, addr, size, ud):
        if addr in self.stubs:
            self.calls.append('stub %x' % addr)
            return self._ret(self.stubs[addr])
        n = self.hal.plt.get(addr)
        if n is None:
            return
        x0, x1, x2 = self.x(0), self.x(1), self.x(2)
        if n in ('_Znwm', '_Znam', '_ZnwmRKSt9nothrow_t'):
            return self._ret(self.alloc(x0))
        if n in ('memcpy', 'memmove', '__memcpy_chk'):
            if x2:
                mu.mem_write(x0, bytes(mu.mem_read(x1, x2)))
            return self._ret(x0)
        if n in ('memset', '__memset_chk'):
            if x2:
                mu.mem_write(x0, bytes([x1 & 0xFF]) * x2)
            return self._ret(x0)
        if n == '__cxa_guard_acquire':
            return self._ret(1)
        if n == '_ZN5lyric8DurationmLEd':   # Duration *= double  {i64 s, i32 ns}
            s, ns = struct.unpack('<qi', bytes(mu.mem_read(x0, 12)))
            fac = struct.unpack('<d', struct.pack('<Q', mu.reg_read(A.UC_ARM64_REG_D0)))[0]
            t = (s * 1e9 + ns) * fac
            mu.mem_write(x0, struct.pack('<qi', int(t // 1e9), int(t % 1e9)))
            return self._ret(x0)
        if n == '__stack_chk_fail':
            raise RuntimeError('stack_chk_fail')
        self.calls.append(n)
        return self._ret(0)

    def call(self, va, *args):
        mu = self.mu
        mu.reg_write(A.UC_ARM64_REG_SP, STACK + 0x1F0000)
        mu.reg_write(A.UC_ARM64_REG_LR, STOP)
        for i, a in enumerate(args):
            mu.reg_write(getattr(A, 'UC_ARM64_REG_X%d' % i), a)
        mu.emu_start(va, STOP)
        return self.x(0), self.x(1)

    def rd(self, a, n):
        return bytes(self.mu.mem_read(a, n))

    def q(self, a):
        return struct.unpack('<Q', self.rd(a, 8))[0]

    def vec_regs(self, ptr):
        b, e = self.q(ptr), self.q(ptr + 8)
        return [list(struct.unpack('<QQ', self.rd(b + 16 * i, 16))) for i in range((e - b) // 16)] if b else []


MODE_SIZE = 0x590


def mode_info(emu, base):
    """SensorMode (0x590 Byte); Feldnamen aus SetMode-Log (FUN_00d55510, „dpm: …“)."""
    d = emu.rd(base, MODE_SIZE)
    i32 = lambda o: struct.unpack_from('<i', d, o)[0]
    u64 = lambda o: struct.unpack_from('<Q', d, o)[0]
    f32 = lambda o: struct.unpack_from('<f', d, o)[0]
    m = {
        'fps_min': f32(0x0), 'fps_max': f32(0x4),
        'width': i32(0x8), 'height': i32(0xC),
        'csi_datatype': i32(0x14),
        'pd_size': [i32(0x4C), i32(0x50)], 'pd_datatype': i32(0x58), 'pd_enabled': d[0x60],
        'emb_height': i32(0xB0) if d[0xC0] else 0,
        'mode_hblanking': i32(0x128), 'mode_vblanking': i32(0x12C),
        'frame_length_lines': i32(0x130), 'line_length_pck': i32(0x134),
        'integration_time_margin': i32(0x138),
        'pixel_rate_vt': u64(0x150), 'pixel_rate_op': u64(0x158),
        'unbekannt_160': [i32(0x160), i32(0x164), i32(0x168)],
        'binning': [i32(0x174), i32(0x178)],
        'takt_anforderung_198': [u64(0x198), u64(0x1A0), d[0x1A8]],
        'regs': emu.vec_regs(base + 0x1E0),
    }
    if d[0x240]:
        m['alternativ'] = {
            'werte_1f8': [i32(0x1F8), i32(0x1FC)],
            'frame_length_lines': i32(0x200), 'feld_204': i32(0x204),
            'pixel_rate_vt': u64(0x208), 'pixel_rate_op': u64(0x210),
            'regs': emu.vec_regs(base + 0x220),
        }
    m['fps_aus_takt'] = round(m['pixel_rate_vt'] / (m['line_length_pck'] * m['frame_length_lines']), 3)
    return m


def modes_at(emu, vec):
    b, e = emu.q(vec), emu.q(vec + 8)
    return [mode_info(emu, b + i * MODE_SIZE) for i in range((e - b) // MODE_SIZE)]


def regmap(emu, fn):
    """Steuerregister (vtable +0x2a8, „GetControlRegisters“): Felder per Generic-Driver belegt."""
    p, _ = emu.call(fn, STACK + 0x100000)
    q = lambda o: emu.q(p + o)
    return {
        'chip_id_reg': [q(0x0), q(0x8)],
        'stream_reg': q(0x10), 'stream_on_wert': q(0x18),
        'stream_off_eigen': [q(0x20), q(0x28)] if emu.rd(p + 0x30, 1)[0] else None,
        'group_hold_an': emu.vec_regs(p + 0x40), 'group_hold_aus': emu.vec_regs(p + 0x58),
        'coarse_integration_time': [q(0x70), q(0x78)], 'cit_lshift': q(0x80),
        'analog_gain': [q(0x88), q(0x90)], 'digital_gain': [q(0x98), q(0xA0)],
        'test_pattern': q(0xA8), 'frame_length_lines': [q(0xC0), q(0xC8)], 'fll_lshift': q(0xD0),
        'weitere_118_bis_1f8': [q(o) for o in range(0x118, 0x200, 8) if q(o) > 1],
        'vor_stream_an': emu.vec_regs(p + 0x408) if emu.rd(p + 0x420, 1)[0] else [],
        'vor_stream_aus': emu.vec_regs(p + 0x428) if emu.rd(p + 0x440, 1)[0] else [],
        'temperatur_reg': q(0x448),
        'boot_sequenz': emu.vec_regs(p + 0x480) if emu.rd(p + 0x4A8, 1)[0] else [],
        'boot_wartezeit_ns': q(0x4A0) if emu.rd(p + 0x4A8, 1)[0] else None,
        'vor_boot': emu.vec_regs(p + 0x4B0) if emu.rd(p + 0x4D8, 1)[0] else [],
        'testmuster_farben': [q(0x578), q(0x580), q(0x588), q(0x590)],
        'wertbreite_bit': struct.unpack('<i', emu.rd(p + 0x5A4, 4))[0],
        'burst_reg': q(0x5B0) if emu.rd(p + 0x5B8, 1)[0] else None,
    }


def props(emu, fn, flags=None):
    """Sensoreigenschaften (vtable +0xd8)."""
    this = emu.alloc(0x2400)
    for o, v in (flags or {}).items():
        emu.mu.mem_write(this + o, bytes([v]))
    emu.stubs[0xC6B210] = 0      # FUN_00d6b210 (Dauerberechnung, hier ohne Belang)
    p, _ = emu.call(fn, this)
    d = emu.rd(p, 0x260)
    i32 = lambda o: struct.unpack_from('<i', d, o)[0]
    f64 = lambda o: struct.unpack_from('<d', d, o)[0]
    f32 = lambda o: struct.unpack_from('<f', d, o)[0]
    return {
        'active_array': [i32(0x0), i32(0x4)],
        'ausgabegroessen': [[i32(o), i32(o + 4)] for o in range(0x20, 0x38, 8) if i32(o)],
        'coarse_schritt': i32(0x98),
        'analog_gain_bereich': [f64(0xA0), f64(0xA8)], 'digital_gain_bereich': [f64(0xB0), f64(0xB8)],
        'coarse_min': i32(0xC0), 'coarse_max_mit_lshift': i32(0xC4), 'coarse_reg_max': i32(0xDC),
        'sensorgroesse_mm': [f32(0xF4), f32(0xF8)], 'weisswert': f64(0x100),
        'schwarzwert': [f64(0x108), f64(0x110), f64(0x118), f64(0x120)],
    }


def gain_model(hal, ghidra_addr):
    """SMIA-Gain-Modell {m0, m1, c0, c1, c2}: gain = (m0*x + c0) / (m1*x + c1) + c2 (FUN_00d51740)."""
    va = ghidra_addr - GH
    v = [struct.unpack_from('<d', hal.f, va + 8 * i)[0] for i in range(4)] + [0.0]
    return dict(zip(['m0', 'm1', 'c0', 'c1', 'c2'], v))


def tab(name, regs, **kw):
    t = {'name': name, 'anzahl': len(regs), 'regs': regs}
    t.update(kw)
    return t


def gn1(hal):
    out = {'sensor': 'GN1 (nagual)', 'chip_id': 0x08E1, 'tabellen': [], 'modussaetze': []}
    # Init-Tabellen: Zeigertabelle Ghidra 0x14a7b28 (FUN_00da9810), Auswahl nach Treiber-Flags
    namen = ['init_v1 (Standard)', 'init_v2 (enable_gn1_settings_v2 / Variante c10p10)',
             'init_v2pp (v2 + nagual_need_higher_gate_voltage)', 'init_v6 (enable_gn1_settings_v6 / hk3s3b)',
             'init_v2plus (enable_nagual_settings_v2plus)', 'init_v5 (enable_nagual_settings_hres)',
             'init_v4 (enable_nagual_settings_hfr)']
    for i, n in enumerate(namen):
        va, cnt = hal.u64(0x14A7B28 - GH + 16 * i), hal.u64(0x14A7B28 - GH + 16 * i + 8)
        out['tabellen'].append(tab(n, hal.regs(va, cnt), va=hex(va), ghidra=hex(va + GH)))
    e = Emu(hal)
    rm = regmap(e, 0xCAA2E0)
    out['steuerregister'] = rm
    out['tabellen'].append(tab('boot_sequenz (vor Init, danach %d ms)' % (rm['boot_wartezeit_ns'] // 10**6),
                               rm['boot_sequenz']))
    out['tabellen'].append(tab('stream_an', [[rm['stream_reg'], rm['stream_on_wert']]]))
    out['tabellen'].append(tab('stream_aus', [[rm['stream_reg'], 0]]))
    out['tabellen'].append(tab('group_hold_an', rm['group_hold_an']))
    out['tabellen'].append(tab('group_hold_aus', rm['group_hold_aus']))
    rd = lambda g: [hal.u64(g - GH), hal.u64(g - GH + 8)]
    # OTP-Lesen (FUN_00dab2c0): Seite setzen, Lesen an, 8 ms, dann 0x0A04… lesen
    out['tabellen'].append(tab('otp_lesen_seite_1 (dann 8 ms, lesen 0x0A04..0x0A42)',
                               [rd(0x20AC50), rd(0x207E60), rd(0x20CEE0)]))
    out['tabellen'].append(tab('otp_lesen_seite_2 (dann 8 ms, lesen ab 0x0A2A)',
                               [rd(0x20AC50), rd(0x2079F0), rd(0x20CEE0)]))
    out['tabellen'].append(tab('boost_an (FUN_00daae10)', [[0xF400, 1]]))
    out['tabellen'].append(tab('boost_aus (FUN_00daae10)', [[0xF400, 0]]))
    # Modussätze (FUN_00da9d80): globale Vektoren aus statischen Initialisierern
    saetze = [('v1 (Standard)', 0xCAD940, 0x146CB50), ('v6', 0xCAE170, 0x146CB58),
              ('v2plus', 0xCAECE0, 0x146CB60), ('v5/hres', 0xCAF1D0, 0x146CB68),
              ('v4/hfr', 0xCAF440, 0x146CB70), ('v3/full50mp', 0xCAF6B0, 0x146CB78)]
    for name, fn, glob in saetze:
        e = Emu(hal)
        e.call(fn)
        out['modussaetze'].append({'name': name, 'init_fn': hex(fn + GH), 'modi': modes_at(e, e.q(glob))})
    for gate in (0, 1):
        e = Emu(hal)
        vec = e.alloc(0x18)
        e.mu.reg_write(A.UC_ARM64_REG_X8, vec)   # Rückgabe per sret (x8), w0 = Gate-Spannungs-Merker
        e.call(0xCAC730, gate)
        out['modussaetze'].append({'name': 'v2 (gate_voltage=%d)' % gate, 'init_fn': hex(0xCAC730 + GH),
                                   'modi': modes_at(e, vec)})
    out['eigenschaften'] = props(Emu(hal), 0xCA95A0)
    out['gain_analog'] = gain_model(hal, 0x223B50)
    out['gain_digital'] = gain_model(hal, 0x223B78)
    return out


def imx386(hal):
    out = {'sensor': 'IMX386 (sandworm)', 'chip_id': 0x0386, 'tabellen': [], 'modussaetze': []}
    for name, fn in (('init_ohne_pd (Standard)', 0xCB09F0), ('init_mit_pd (Variante "pd")', 0xCB1020)):
        e = Emu(hal)
        r, _ = e.call(fn)
        out['tabellen'].append(tab(name, e.vec_regs(r), fn=hex(fn + GH)))
    e = Emu(hal)
    rm = regmap(e, 0xCB0010)
    out['steuerregister'] = rm
    out['tabellen'].append(tab('stream_an', [[rm['stream_reg'], rm['stream_on_wert']]]))
    out['tabellen'].append(tab('stream_aus', [[rm['stream_reg'], 0]]))
    out['tabellen'].append(tab('group_hold_an', rm['group_hold_an']))
    out['tabellen'].append(tab('group_hold_aus', rm['group_hold_aus']))
    out['tabellen'].append(tab('vor_stream_an (Temperatursensor)', rm['vor_stream_an']))
    out['tabellen'].append(tab('vor_stream_aus (Temperatursensor)', rm['vor_stream_aus']))
    for var, name in ((0, 'Variante 0 (Standard, FUN_00db19c0)'), (1, 'Variante 1 "pd" (FUN_00db2cd0)'),
                      (2, 'Variante 2 "wifi6" (FUN_00db3e60)')):
        e = Emu(hal)
        r, _ = e.call(0xCAFFE0, var)
        out['modussaetze'].append({'name': name, 'modi': modes_at(e, r)})
    out['eigenschaften'] = props(Emu(hal), 0xCAFAA0)
    out['gain_analog'] = gain_model(hal, 0x28D7C0)
    out['gain_digital'] = gain_model(hal, 0x223B78)
    return out


def imx355(hal):
    """Frontkamera zum Abgleich mit dem laufenden Linux-Treiber."""
    out = {'sensor': 'IMX355 (medusa)', 'chip_id': 0x0355, 'tabellen': [], 'modussaetze': []}
    e = Emu(hal)
    r0, r1 = e.call(0xCB5910, e.alloc(0x2400))
    out['tabellen'].append(tab('init', [list(struct.unpack('<QQ', e.rd(r0 + 16 * i, 16))) for i in range(r1)],
                               va=hex(r0), ghidra=hex(r0 + GH)))
    e = Emu(hal)
    r0, r1 = e.call(0xCB5930, e.alloc(0x2400))
    out['modussaetze'].append({'name': 'Standard', 'modi': [mode_info(e, r0 + i * MODE_SIZE) for i in range(r1)]})
    out['eigenschaften'] = props(Emu(hal), 0xCB5670)
    return out


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__ or 'Aufruf: k6_sensor_tabellen.py <liblyric_hwl.so> <ausgabeordner>')
    hal = Hal(sys.argv[1])
    os.makedirs(sys.argv[2], exist_ok=True)
    index = {}
    for name, fn in (('gn1', gn1), ('imx386', imx386), ('imx355', imx355)):
        d = fn(hal)
        with open(os.path.join(sys.argv[2], name + '.json'), 'w') as f:
            json.dump(d, f, indent=1)
        index[name] = {'tabellen': [(t['name'], t['anzahl']) for t in d['tabellen']],
                       'modussaetze': [(s['name'], [(m['width'], m['height'], m['fps_max']) for m in s['modi']])
                                       for s in d['modussaetze']]}
    with open(os.path.join(sys.argv[2], 'index.json'), 'w') as f:
        json.dump(index, f, indent=1)
    print(json.dumps(index, indent=1))


if __name__ == '__main__':
    main()
