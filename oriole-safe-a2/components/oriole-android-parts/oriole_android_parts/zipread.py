# SPDX-License-Identifier: GPL-3.0-or-later
"""Random access readers: plain files, byte ranges, and members of zip archives without extracting them.

Every reader has `size` and `pread(offset, length)`. A deflated zip member is made seekable the way zlib's
zran example does it: one pass over the compressed stream stores a copy of the decompressor every `step` bytes of
output, later reads start from the nearest copy.
"""
import bisect
import collections
import io
import os
import struct
import zipfile
import zlib


class FileReader:
    def __init__(self, path):
        self.f = open(path, 'rb')
        self.size = os.fstat(self.f.fileno()).st_size

    def pread(self, off, n):
        return os.pread(self.f.fileno(), max(0, min(n, self.size - off)), off)


class BytesReader:
    def __init__(self, data):
        self.data = data
        self.size = len(data)

    def pread(self, off, n):
        return self.data[off:off + n]


class SubReader:
    """A byte range [off, off + size) of another reader."""

    def __init__(self, r, off, size):
        self.r, self.off, self.size = r, off, size

    def pread(self, off, n):
        n = max(0, min(n, self.size - off))
        return self.r.pread(self.off + off, n)


class ReaderFile(io.RawIOBase):
    """File object over a reader, for the zipfile module."""

    def __init__(self, r):
        self.r, self.pos = r, 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.r.size + off
        return self.pos

    def tell(self):
        return self.pos

    def readinto(self, b):
        data = self.r.pread(self.pos, len(b))
        b[:len(data)] = data
        self.pos += len(data)
        return len(data)


class DeflateReader:
    """Random access into a raw deflate stream of known output size (zran-style checkpoints)."""

    def __init__(self, r, csize, size, step=4 << 20, cache_blocks=32):
        self.r, self.csize, self.size, self.step = r, csize, size, step
        self.cache = collections.OrderedDict()
        self.cache_blocks = cache_blocks
        d = zlib.decompressobj(-15)
        self.cps = [(0, 0, d.copy())]       # (output position, input position, decompressor)
        cpos = opos = 0
        nxt = step
        while cpos < csize:
            c = r.pread(cpos, min(1 << 16, csize - cpos))
            if not c:
                raise IOError('truncated deflate stream')
            cpos += len(c)
            opos += len(d.decompress(c))
            if opos >= nxt:
                self.cps.append((opos, cpos, d.copy()))
                while nxt <= opos:
                    nxt += step
        if opos != size:
            raise IOError('deflate stream has %d bytes, expected %d' % (opos, size))
        self.outs = [c[0] for c in self.cps]

    def _block(self, bi):
        if bi in self.cache:
            self.cache.move_to_end(bi)
            return self.cache[bi]
        start = bi * self.step
        end = min(start + self.step, self.size)
        k = bisect.bisect_right(self.outs, start) - 1
        opos, cpos, d0 = self.cps[k]
        d = d0.copy()
        buf = bytearray()
        bufstart = opos
        while bufstart + len(buf) < end:
            c = self.r.pread(cpos, 1 << 16)
            if not c:
                break
            cpos += len(c)
            buf += d.decompress(c)
            if bufstart + len(buf) < start:      # still before the block: drop what is not needed
                bufstart += len(buf)
                buf.clear()
        block = bytes(buf[start - bufstart:end - bufstart])
        self.cache[bi] = block
        if len(self.cache) > self.cache_blocks:
            self.cache.popitem(last=False)
        return block

    def pread(self, off, n):
        n = max(0, min(n, self.size - off))
        out = []
        while n > 0:
            bi = off // self.step
            piece = self._block(bi)[off - bi * self.step:][:n]
            if not piece:
                raise IOError("short deflate read")
            out.append(piece)
            off += len(piece)
            n -= len(piece)
        return b''.join(out)


class Zip:
    """Members of a zip archive that lies in a reader."""

    def __init__(self, r):
        self.r = r
        self.z = zipfile.ZipFile(ReaderFile(r))

    def names(self):
        return self.z.namelist()

    def info(self, name):
        return self.z.getinfo(name)

    def member(self, name):
        """Reader for one member: stored members are byte ranges, deflated ones get a DeflateReader."""
        info = self.z.getinfo(name)
        h = self.r.pread(info.header_offset, 30)
        if h[:4] != b'PK\3\4':
            raise IOError('bad local header for ' + name)
        n, e = struct.unpack('<HH', h[26:30])
        data = SubReader(self.r, info.header_offset + 30 + n + e, info.compress_size)
        if info.compress_type == zipfile.ZIP_STORED:
            return SubReader(data, 0, info.file_size)
        if info.compress_type == zipfile.ZIP_DEFLATED:
            return DeflateReader(data, info.compress_size, info.file_size)
        raise IOError('unsupported compression %d for %s' % (info.compress_type, name))

    def read(self, name):
        return self.z.read(name)
