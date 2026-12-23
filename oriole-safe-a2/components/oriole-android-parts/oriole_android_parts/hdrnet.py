# SPDX-License-Identifier: GPL-3.0-or-later
"""HDRnet weights (hdrnet0.hdrw) for libcamera's Ltm algorithm, from libgoog_catpipe.so of the camera HAL.

libgoog_catpipe.so embeds its model files in a table of contents (ELF section `filewrapper_toc`, pointers resolved
through R_AARCH64_RELATIVE relocations). The first `frozen_graph.pb` is HDRnet model 0. It is obfuscated with gcam's
scheme (key "AcAt@#!^", chunks of 0x1000 bytes, start state 0xC3). The deobfuscated TensorFlow GraphDef is reduced to
its float32 constants and written as a simple archive (ported from oriole-camera tools/hdrnet_weights.py and
tools/graphdef.py):

  "HDRW", u32 version 1, u32 count; per tensor (sorted by name): u32 name length, name (UTF-8), u32 rank,
  u32 dims[rank], float32 data in TensorFlow order (convolutions [kh, kw, ci, co], fully connected [in, out]).

Needs numpy.
"""
import struct

KEY = b'AcAt@#!^'
EXPECTED = ['splat/conv1', 'splat/conv2', 'splat/conv3', 'splat/conv4', 'local/conv1', 'local/conv2',
            'global/conv1', 'global/conv2', 'global/fc1', 'global/fc2', 'global/fc3', 'prediction/conv1']


# --- model files embedded in libgoog_catpipe.so --------------------------------------------------------------------

def _elf(b):
    shoff, = struct.unpack_from('<Q', b, 0x28)
    shentsize, shnum, shstrndx = struct.unpack_from('<HHH', b, 0x3a)
    phoff, = struct.unpack_from('<Q', b, 0x20)
    phentsize, phnum = struct.unpack_from('<HH', b, 0x36)
    secs = [struct.unpack_from('<IIQQQQIIQQ', b, shoff + i * shentsize) for i in range(shnum)]
    strtab = secs[shstrndx][4]

    def name(o):
        s = strtab + o
        return b[s:b.index(b'\0', s)].decode()
    loads = []
    for i in range(phnum):
        p = struct.unpack_from('<IIQQQQQQ', b, phoff + i * phentsize)
        if p[0] == 1:                       # PT_LOAD: vaddr, offset, filesz
            loads.append((p[3], p[2], p[5]))
    return {name(s[0]): s for s in secs}, loads


def catpipe_models(b):
    """Yield (slot, name, data) for every file in the table of contents of libgoog_catpipe.so."""
    sec, loads = _elf(b)

    def v2o(v):
        for va, off, sz in loads:
            if va <= v < va + sz:
                return v - va + off
        raise KeyError(hex(v))
    rel = {}
    s = sec['.rela.dyn']
    for k in range(s[5] // 24):
        o, info, add = struct.unpack_from('<QQq', b, s[4] + 24 * k)
        if info & 0xffffffff == 1027:       # R_AARCH64_RELATIVE
            rel[o] = add

    def ptr(v):
        return rel.get(v, struct.unpack_from('<Q', b, v2o(v))[0])
    toc = sec['filewrapper_toc']
    for slot in range(toc[5] // 8):
        e = ptr(toc[3] + 8 * slot)
        while e:
            name_p = ptr(e)
            if not name_p:
                break
            size = struct.unpack_from('<Q', b, v2o(e + 16))[0]
            no = v2o(name_p)
            data_o = v2o(ptr(e + 8))
            yield slot, b[no:b.index(b'\0', no)].decode(), b[data_o:data_o + size]
            e += 40


def deobfuscate(c, key=KEY, chunk=0x1000, state=0xC3):
    out = bytearray(c)
    s = state
    for st in range(0, len(c), chunk):
        piece = c[st:st + chunk]
        full = len(piece) & ~31
        for blk in range(0, full, 32):
            k1 = (key[s & 7] + s) & 0xff
            k2 = (key[(s >> 3) & 7] + s) & 0xff
            acc = 0
            for i in range(16):
                a, bb = piece[blk + i], piece[blk + i + 16]
                y = (bb - (((a + (a >> 1)) ^ (a << 2) ^ k1) & 0xff)) & 0xff
                x = (a - ((k2 ^ (y << 2) ^ (y + (y >> 1))) & 0xff)) & 0xff
                out[st + blk + i], out[st + blk + i + 16] = x, y
                acc += a ^ bb
            s = (s + acc) & 0xff
        t = (key[(s >> 2) & 7] + s) & 0xff
        for j in range(full, len(piece)):
            out[st + j] = piece[j] ^ t
    return bytes(out)


# --- TensorFlow GraphDef, data only --------------------------------------------------------------------------------

def _varint(b, i):
    r = s = 0
    while True:
        c = b[i]
        i += 1
        r |= (c & 0x7f) << s
        s += 7
        if not c & 0x80:
            return r, i


def _fields(b):
    i, n = 0, len(b)
    while i < n:
        k, i = _varint(b, i)
        f, t = k >> 3, k & 7
        if t == 0:
            v, i = _varint(b, i)
        elif t == 1:
            v = b[i:i + 8]
            i += 8
        elif t == 5:
            v = b[i:i + 4]
            i += 4
        elif t == 2:
            ln, i = _varint(b, i)
            v = b[i:i + ln]
            i += ln
        else:
            raise ValueError('wire type %d' % t)
        yield f, t, v


def _shape(b):
    dims = []
    for f, t, v in _fields(b):
        if f == 2:
            size = 0
            for f2, t2, v2 in _fields(v):
                if f2 == 1:
                    size = v2 - (1 << 64) if v2 >= 1 << 63 else v2
            dims.append(size)
        if f == 3 and v:
            return None
    return dims


def _float32_tensor(b, np):
    """float32 contents of a TensorProto, or None for other types."""
    dt, shp, content, fv = None, [], None, []
    for f, t, v in _fields(b):
        if f == 1:
            dt = v
        elif f == 2:
            shp = _shape(v)
        elif f == 4:
            content = v
        elif f == 5:
            fv += [struct.unpack('<f', v)[0]] if t == 5 else list(struct.unpack('<%df' % (len(v) // 4), v))
    if dt != 1:
        return None
    n = int(np.prod(shp)) if shp else 1
    if content is not None:
        arr = np.frombuffer(content, dtype=np.float32)
    elif fv:
        arr = np.full(n, fv[0], np.float32) if len(fv) == 1 else np.array(fv, np.float32)
    else:
        return None
    if shp and arr.size == n:
        arr = arr.reshape(shp)
    return arr


def const_weights(graphdef):
    import numpy as np
    weights = {}
    for f, _, node in _fields(graphdef):
        if f != 1:
            continue
        name = op = None
        value = None
        for f2, _, v2 in _fields(node):
            if f2 == 1:
                name = v2.decode()
            elif f2 == 2:
                op = v2.decode()
            elif f2 == 5:                   # attr map entry
                k = val = None
                for f3, _, v3 in _fields(v2):
                    if f3 == 1:
                        k = v3.decode()
                    elif f3 == 2:
                        val = v3
                if k == 'value' and val is not None:
                    for f4, _, v4 in _fields(val):
                        if f4 == 8:         # AttrValue.tensor
                            value = _float32_tensor(v4, np)
        if op == 'Const' and value is not None:
            weights[name.replace('inference/coefficients/', '')] = np.ascontiguousarray(value, dtype='<f4')
    return weights


def hdrw(catpipe):
    """hdrnet0.hdrw from the bytes of libgoog_catpipe.so."""
    model = next((d for _, n, d in catpipe_models(catpipe) if n == 'frozen_graph.pb'), None)
    if model is None:
        raise ValueError('libgoog_catpipe.so: no frozen_graph.pb')
    weights = const_weights(deobfuscate(model))
    for layer in EXPECTED:
        if layer + '/weights' not in weights:
            raise ValueError('HDRnet model: missing ' + layer + '/weights')
    out = [b'HDRW' + struct.pack('<II', 1, len(weights))]
    for name in sorted(weights):
        v = weights[name]
        n = name.encode()
        out.append(struct.pack('<I', len(n)) + n + struct.pack('<I', v.ndim))
        out.append(struct.pack('<%dI' % v.ndim, *v.shape))
        out.append(v.tobytes())
    return b''.join(out)
