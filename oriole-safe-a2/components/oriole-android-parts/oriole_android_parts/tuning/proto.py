# SPDX-License-Identifier: GPL-3.0-or-later
"""Protobuf helpers for the camera tuning of the Pixel camera HAL ("Lyric", APEX com.google.pixel.camera.hal).

Ported from the Pixel 6 port's tools/lyric-tuning (extract_fdp.py, filter_fds.py, carve.py, k6_carve_basic.py,
k6d_carve_gaf.py, pbdec.py, pbtext.py). The HAL libraries embed the FileDescriptorProtos of their schemas and some tuning tables as
serialized protobuf; this module cuts them out, decodes tuning data with the schema into protobuf text format, and
reads that text back into nested Python data. The text step is kept on purpose: the generated YAML files depend
on its number formatting ('%.6g').

All inputs are treated as data; nothing from the image is executed.
"""
import re
import struct


def varint(b, i):
    r = s = 0
    while True:
        c = b[i]
        i += 1
        r |= (c & 0x7f) << s
        s += 7
        if not c & 0x80:
            return r, i


def _varint_checked(b, i):
    r = s = 0
    while True:
        if i >= len(b):
            raise ValueError
        c = b[i]
        i += 1
        r |= (c & 0x7f) << s
        s += 7
        if not c & 0x80:
            return r, i
        if s > 63:
            raise ValueError


def enc(n):
    o = bytearray()
    while True:
        c = n & 0x7f
        n >>= 7
        if n:
            o.append(c | 0x80)
        else:
            o.append(c)
            return bytes(o)


# --- FileDescriptorProto extraction (extract_fdp.py + filter_fds.py) ---------------------------------------------

_FDP_LEN = {1, 2, 3, 4, 5, 6, 7, 8, 9, 12, 13}
_FDP_VAR = {10, 11, 14}
_FDP_START = re.compile(rb'\x0a([\x01-\x7f])([A-Za-z0-9_/.\-]{1,126}\.proto)\x12')


def _fdp_end(b, start):
    """End of a FileDescriptorProto that starts with its name field at `start`."""
    i, seen1 = start, False
    while i < len(b):
        try:
            tag, j = _varint_checked(b, i)
        except ValueError:
            break
        fn, wt = tag >> 3, tag & 7
        if fn == 1 and seen1:
            break
        if wt == 2 and fn in _FDP_LEN:
            try:
                n, k = _varint_checked(b, j)
            except ValueError:
                break
            if k + n > len(b):
                break
            if fn == 1:
                seen1 = True
            i = k + n
        elif wt == 0 and fn in _FDP_VAR:
            try:
                _, i = _varint_checked(b, j)
            except ValueError:
                break
        else:
            break
    return i


def descriptor_set(files):
    """files: iterable of (name, bytes). Returns a FileDescriptorSet (bytes) with the largest copy of every
    embedded .proto, the google/protobuf/* ones first, without the ones whose name starts with '/'."""
    seen = {}
    for _, b in files:
        for m in _FDP_START.finditer(b):
            if m.group(1)[0] != len(m.group(2)):
                continue
            name = m.group(2).decode()
            blob = b[m.start():_fdp_end(b, m.start())]
            if name not in seen or len(blob) > len(seen[name]):
                seen[name] = blob
    names = sorted(seen)
    wkt = [n for n in names if n.startswith('google/protobuf/')]
    rest = [n for n in names if not n.startswith('/') and not n.startswith('google/protobuf/')]
    return b''.join(b'\x0a' + enc(len(seen[n])) + seen[n] for n in wkt + rest)


# --- tuning tables embedded in libg3a.so (carve.py, k6_carve_basic.py) --------------------------------------------

def carve_color_control(b):
    """ghawb.tuning.ColorControlTuningTable blobs: name -> bytes."""
    out = {}
    for m in re.finditer(rb'\x1a([\x10-\x7f])(ghawb_tuning_[a-z0-9_]+?_color_control)\x2a', b):
        if m.group(1)[0] != len(m.group(2)):
            continue
        name, pos = m.group(2).decode(), m.start()
        found = None
        for s in range(pos - 1, max(0, pos - 2_000_000), -1):     # search the start backwards
            if b[s] != 0x0a:
                continue
            try:
                i, ok, seen = s, True, set()
                while i < pos:
                    t, i = varint(b, i)
                    fn, wt = t >> 3, t & 7
                    if wt != 2 or fn not in (1, 2, 4) or fn in seen:
                        ok = False
                        break
                    seen.add(fn)
                    n, i = varint(b, i)
                    i += n
                if ok and i == pos and seen >= {1, 2}:
                    found = s
                    break
            except IndexError:
                pass
        if found is None:
            raise ValueError('color control table not found: ' + name)
        i = pos
        t, i = varint(b, i)
        n, i = varint(b, i)
        i += n
        if b[i] == 0x2a:
            i += 1
            n, i = varint(b, i)
            i += n
        out[name] = b[found:i]
    return out


# BasicTuningTable field number -> wire type (sint32 = 0, message/string/bytes = 2)
_BASIC_WIRE = {1: 0, 4: 0}
_BASIC_WIRE.update({n: 2 for n in (2, 3, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24,
                                   25)})


def _basic_field(b, i):
    t, i = varint(b, i)
    fn, wt = t >> 3, t & 7
    if _BASIC_WIRE.get(fn) != wt:
        return None
    if wt == 0:
        _, i = varint(b, i)
    else:
        n, i = varint(b, i)
        i += n
    return fn, i


def _basic_cut(b, pos, limit):
    """pos = start of the filename field (20), limit = earliest possible start. The earliest start from which the
    fields read in ascending order up to exactly the name wins; after the name, read on while numbers ascend."""
    for s in range(limit, pos):
        if b[s] not in (0x08, 0x12):        # first field: core_library_version (1) or version (2)
            continue
        try:
            i, last = s, 0
            while i < pos:
                r = _basic_field(b, i)
                if r is None or r[0] <= last or r[0] >= 20:
                    break
                last, i = r
            if i != pos:
                continue
            while i < len(b):
                r = _basic_field(b, i)
                if r is None or r[0] <= last:
                    break
                last, i = r
            return s, i
        except IndexError:
            continue
    return None


def carve_basic(b):
    """ghawb.tuning.BasicTuningTable blobs (named in field 20 `filename`): name -> bytes."""
    names = [m.end() for m in re.finditer(rb'ghawb_tuning_[a-z0-9_]+', b)]
    out = {}
    for m in re.finditer(rb'\xa2\x01([\x10-\x7f])(ghawb_tuning_[a-z0-9_]+?_basic)', b):
        if m.group(1)[0] != len(m.group(2)):
            continue
        limit = max([e for e in names if e <= m.start()] or [max(0, m.start() - 2_000_000)])
        r = _basic_cut(b, m.start(), limit)
        if r is None:
            raise ValueError('basic table not found: ' + m.group(2).decode())
        out[m.group(2).decode()] = b[r[0]:r[1]]
    return out


# gAF and actuator tuning in libg3a.so (k6d_carve_gaf.py): name prefix -> (wire type per field, filename field)
_GAF_KINDS = {
    'gaf_': ({1: 2, 2: 2, 3: 2, 4: 2, 5: 2, 7: 2, 8: 2, 9: 2}, 7),
    'actuator_tuning_': ({1: 0, 2: 2, 3: 2, 4: 5, 5: 0, 6: 0, 7: 0, 8: 0, 9: 2, 10: 2, 11: 2, 12: 2, 13: 2,
                          14: 2, 15: 0, 16: 0}, 12),
}


def _gaf_field(b, i, wire):
    t, i = varint(b, i)
    fn, wt = t >> 3, t & 7
    if wire.get(fn) != wt:
        return None
    if wt == 0:
        _, i = varint(b, i)
    elif wt == 5:
        i += 4
    elif wt == 1:
        i += 8
    else:
        n, i = varint(b, i)
        i += n
    return fn, i


def _gaf_cut(b, pos, limit, wire, fname):
    """Earliest start from which the fields read in non-descending order up to exactly the name; after the name,
    read on while the numbers do not descend (repeated fields)."""
    for s in range(limit, pos):
        try:
            i, last = s, 0
            while i < pos:
                r = _gaf_field(b, i, wire)
                if r is None or r[0] < last or r[0] >= fname:
                    break
                last, i = r
            if i != pos or s == pos:
                continue
            while i < len(b):
                r = _gaf_field(b, i, wire)
                if r is None or r[0] < last:
                    break
                last, i = r
            return s, i
        except IndexError:
            continue
    return None


def carve_gaf(b):
    """gaf_proto.GAfTuning (gaf_*) and actuator.ActuatorTuning (actuator_tuning_*) blobs: name -> bytes."""
    out = {}
    for prefix, (wire, fname) in _GAF_KINDS.items():
        tag = bytes([(fname << 3) | 2])
        for m in re.finditer(re.escape(tag) + rb'([\x05-\x7f])' + prefix.encode(), b):
            n = m.group(1)[0]
            name = b[m.start() + 2:m.start() + 2 + n]
            if not re.fullmatch(rb'[a-z0-9_]+', name):
                continue
            r = _gaf_cut(b, m.start(), max(0, m.start() - 400_000), wire, fname)
            if r is None:
                raise ValueError('gAF table not found: ' + name.decode())
            out[name.decode()] = b[r[0]:r[1]]
    return out


# --- decoder with schema (pbdec.py) --------------------------------------------------------------------------------

def fields(b):
    i, out = 0, []
    while i < len(b):
        t, i = varint(b, i)
        fn, wt = t >> 3, t & 7
        if wt == 0:
            v, i = varint(b, i)
        elif wt == 2:
            n, i = varint(b, i)
            v = b[i:i + n]
            i += n
        elif wt == 5:
            v = b[i:i + 4]
            i += 4
        elif wt == 1:
            v = b[i:i + 8]
            i += 8
        else:
            raise ValueError('wire type %d' % wt)
        out.append((fn, wt, v))
    return out


def _fmt(x):
    if isinstance(x, float):
        return '%.6g' % x
    return str(x)


class Schema:
    def __init__(self, fds):
        self.msg, self.enum = {}, {}
        for _, _, fd in fields(fds):
            f = fields(fd)
            pkg = ''
            for n, _, v in f:
                if n == 2:
                    pkg = v.decode()
            for n, _, v in f:
                if n == 4:
                    self._load_msg(v, '.' + pkg if pkg else '')
                if n == 5:
                    self._load_enum(v, '.' + pkg if pkg else '')

    def _load_msg(self, b, prefix):
        f = fields(b)
        full = prefix + '.' + [v for n, w, v in f if n == 1][0].decode()
        fl = {}
        for n, w, v in f:
            if n == 2:
                ff = {}
                for a, _, c in fields(v):
                    ff.setdefault(a, c)
                fl[ff[3]] = (ff[1].decode(), ff.get(5), ff.get(4, 1), ff.get(6, b'').decode())
            elif n == 3:
                self._load_msg(v, full)
            elif n == 4:
                self._load_enum(v, full)
        self.msg[full] = fl

    def _load_enum(self, b, prefix):
        f = fields(b)
        name = [v for n, w, v in f if n == 1][0].decode()
        d = {}
        for n, w, v in f:
            if n == 2:
                ff = dict((a, c) for a, _, c in fields(v))
                d[ff.get(2, 0)] = ff[1].decode()
        self.enum[prefix + '.' + name] = d

    @staticmethod
    def _scalar(t, w, v):
        if t == 2:
            return struct.unpack('<f', v)[0] if w == 5 else None
        if t == 1:
            return struct.unpack('<d', v)[0]
        if t == 7:
            return struct.unpack('<I', v)[0]
        if t == 15:
            return struct.unpack('<i', v)[0]
        if t in (17, 18):
            return (v >> 1) ^ -(v & 1)
        if t in (3, 5) and v >= 1 << 63:
            return v - (1 << 64)
        if t == 8:
            return bool(v)
        return v

    def _packed(self, t, v):
        if t == 2:
            return list(struct.unpack('<%df' % (len(v) // 4), v))
        if t == 1:
            return list(struct.unpack('<%dd' % (len(v) // 8), v))
        if t in (7, 15):
            return list(struct.unpack('<%d%s' % (len(v) // 4, 'I' if t == 7 else 'i'), v))
        out, i = [], 0
        while i < len(v):
            x, i = varint(v, i)
            out.append(self._scalar(t, 0, x))
        return out

    def decode(self, data, msgtype, maxarr=100000):
        """Protobuf text format of `data` (message type like '.apcamera.TuningUsecaseData')."""
        o = []
        self._dec(data, msgtype, '', o, maxarr)
        return ''.join(o)

    def _dec(self, b, mt, ind, o, maxarr):
        fl = self.msg.get(mt)
        if fl is None:
            o.append(ind + '<unknown %s %dB>\n' % (mt, len(b)))
            return
        try:
            fs = fields(b)
        except Exception:
            o.append(ind + '<parse error>\n')
            return
        if mt == '.google.protobuf.Any':
            d = dict((n, v) for n, w, v in fs)
            tu = d.get(1, b'').decode()
            o.append(ind + '[%s] {\n' % tu.split('/')[-1])
            self._dec(d.get(2, b''), '.' + tu.split('/')[-1], ind + '  ', o, maxarr)
            o.append(ind + '}\n')
            return
        rep = {}
        for n, w, v in fs:
            if n not in fl:
                o.append(ind + '%d: ?\n' % n)
                continue
            name, t, lab, tn = fl[n]
            if t in (11, 10):
                o.append(ind + name + ' {\n')
                self._dec(v, tn, ind + '  ', o, maxarr)
                o.append(ind + '}\n')
            elif t == 9:
                o.append(ind + '%s: %r\n' % (name, v.decode('utf-8', 'replace')))
            elif t == 12:
                o.append(ind + '%s: <%d Bytes>\n' % (name, len(v)))
            else:
                vals = self._packed(t, v) if w == 2 else [self._scalar(t, w, v)]
                if t == 14:
                    vals = [self.enum.get(tn, {}).get(x, x) for x in vals]
                if lab == 3:
                    rep.setdefault(name, []).extend(vals)
                else:
                    o.append(ind + '%s: %s\n' % (name, _fmt(vals[0])))
        for name, vals in rep.items():
            s = ' '.join(_fmt(x) for x in vals[:maxarr])
            o.append(ind + '%s[%d]: %s%s\n' % (name, len(vals), s, ' …' if len(vals) > maxarr else ''))


# --- text format back into nested data (pbtext.py) -----------------------------------------------------------------

_FIELD = re.compile(r'^([A-Za-z_][A-Za-z0-9_]*)(?:\[\d+\])?\s*:\s*(.*)$')


def _number(t):
    if t.startswith('"') and t.endswith('"'):
        return t[1:-1]
    try:
        return int(t)
    except ValueError:
        pass
    try:
        return float(t)
    except ValueError:
        return t


def _value(text):
    parts = text.split()
    if len(parts) > 1:
        return [_number(t) for t in parts]
    return _number(text)


def parse_text(text):
    """Nodes become dicts with a list per field name (fields may repeat):
    {"bv_value": [{"bv_up": [1299], ...}], ...}; `ccm[9]: 1.0 0.0 ...` becomes a list of numbers."""
    root = {}
    stack = [root]
    for line in text.split('\n'):
        z = line.strip()
        if not z:
            continue
        if z == '}':
            stack.pop()
            continue
        if z.endswith('{'):
            node = {}
            stack[-1].setdefault(z[:-1].strip(), []).append(node)
            stack.append(node)
            continue
        m = _FIELD.match(z)
        if m:
            stack[-1].setdefault(m.group(1), []).append(_value(m.group(2)))
    return root
