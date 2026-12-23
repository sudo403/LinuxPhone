# SPDX-License-Identifier: GPL-3.0-or-later
"""Minimal read-only ext4 reader over any reader with `size` and `pread(offset, length)`.

Enough for Android's read-only images: extents and indirect blocks, inline symlinks, linear directories.
"""
import bisect
import stat
import struct


class Ext4Error(Exception):
    pass


class Inode:
    def __init__(self, fs, ino, raw):
        self.fs, self.ino, self.raw = fs, ino, raw
        self.mode = struct.unpack_from('<H', raw, 0)[0]
        self.size = struct.unpack_from('<I', raw, 4)[0] | (struct.unpack_from('<I', raw, 108)[0] << 32)
        self.flags = struct.unpack_from('<I', raw, 32)[0]

    def is_dir(self):
        return stat.S_ISDIR(self.mode)

    def is_file(self):
        return stat.S_ISREG(self.mode)

    def is_link(self):
        return stat.S_ISLNK(self.mode)


class FileReader:
    """pread() access to the contents of one regular file (holes read as zeros)."""

    def __init__(self, fs, inode):
        self.fs, self.size = fs, inode.size
        self.inline = None
        if inode.flags & 0x10000000:            # inline data
            if inode.size > 60:
                raise Ext4Error('inline data larger than 60 bytes')
            self.inline = inode.raw[40:40 + inode.size]
            return
        self.ext = sorted(fs.extents(inode))
        self.starts = [e[0] for e in self.ext]

    def pread(self, off, n):
        n = max(0, min(n, self.size - off))
        if self.inline is not None:
            return self.inline[off:off + n]
        bs = self.fs.bs
        out = bytearray()
        while n > 0:
            lblk = off // bs
            k = bisect.bisect_right(self.starts, lblk) - 1
            if k >= 0 and lblk < self.ext[k][0] + self.ext[k][1]:
                start, length, pblk, uninit = self.ext[k]
                inner = off - start * bs
                take = min(n, length * bs - inner)
                out += b'\0' * take if uninit else self.fs.r.pread(pblk * bs + inner, take)
            else:                               # hole up to the next extent
                nxt = self.starts[k + 1] * bs if k + 1 < len(self.starts) else off + n
                take = min(n, nxt - off)
                out += b'\0' * take
            off += take
            n -= take
        return bytes(out)


class Ext4:
    def __init__(self, r):
        self.r = r
        sb = r.pread(1024, 1024)
        if len(sb) < 1024 or struct.unpack_from('<H', sb, 56)[0] != 0xEF53:
            raise Ext4Error('not an ext4 file system')
        self.bs = 1024 << struct.unpack_from('<I', sb, 24)[0]
        self.ipg = struct.unpack_from('<I', sb, 40)[0]
        first_data_block = struct.unpack_from('<I', sb, 20)[0]
        self.inode_size = struct.unpack_from('<H', sb, 88)[0]
        self.is64 = bool(struct.unpack_from('<I', sb, 96)[0] & 0x80)
        self.desc_size = (struct.unpack_from('<H', sb, 254)[0] if self.is64 else 32) or 32
        self.gdt_off = (first_data_block + 1) * self.bs
        self._itab = {}

    def _inode_table(self, g):
        if g not in self._itab:
            d = self.r.pread(self.gdt_off + g * self.desc_size, self.desc_size)
            lo = struct.unpack_from('<I', d, 8)[0]
            hi = struct.unpack_from('<I', d, 0x28)[0] if self.is64 and self.desc_size >= 64 else 0
            self._itab[g] = lo | (hi << 32)
        return self._itab[g]

    def inode(self, ino):
        g, i = divmod(ino - 1, self.ipg)
        return Inode(self, ino, self.r.pread(self._inode_table(g) * self.bs + i * self.inode_size, self.inode_size))

    def extents(self, inode):
        if not inode.flags & 0x80000:
            return self._indirect(inode.raw)
        res = []
        self._walk(inode.raw[40:100], res)
        return res

    def _walk(self, node, res):
        magic, entries, _, depth = struct.unpack_from('<HHHH', node, 0)
        if magic != 0xF30A:
            raise Ext4Error('bad extent header')
        for k in range(entries):
            e = node[12 + 12 * k:24 + 12 * k]
            if depth == 0:
                lblk, ln, hi, lo = struct.unpack('<IHHI', e)
                uninit = ln > 32768
                res.append((lblk, ln - 32768 if uninit else ln, (hi << 32) | lo, uninit))
            else:
                lblk, lo, hi, _ = struct.unpack('<IIHH', e)
                self._walk(self.r.pread(((hi << 32) | lo) * self.bs, self.bs), res)

    def _indirect(self, raw):
        blocks = struct.unpack_from('<15I', raw, 40)
        per = self.bs // 4
        res = []

        def ind(b, lvl, lblk):
            if b == 0:
                return lblk + per ** lvl
            for p in struct.unpack('<%dI' % per, self.r.pread(b * self.bs, self.bs)):
                if lvl == 1:
                    if p:
                        res.append((lblk, 1, p, False))
                    lblk += 1
                else:
                    lblk = ind(p, lvl - 1, lblk)
            return lblk
        for k in range(12):
            if blocks[k]:
                res.append((k, 1, blocks[k], False))
        lblk = ind(blocks[12], 1, 12)
        lblk = ind(blocks[13], 2, lblk)
        ind(blocks[14], 3, lblk)
        return res

    def reader(self, inode):
        return FileReader(self, inode)

    def read(self, inode):
        return self.reader(inode).pread(0, inode.size)

    def readlink(self, inode):
        if inode.size < 60 and not inode.flags & 0x10080000:
            return inode.raw[40:40 + inode.size].decode()
        return self.read(inode).decode()

    def listdir(self, inode):
        data = self.read(inode)
        out = []
        i = 0
        while i + 8 <= len(data):
            ino, rl, nl, _ = struct.unpack_from('<IHBB', data, i)
            if rl < 8:
                i = (i // self.bs + 1) * self.bs
                continue
            if ino and nl:
                name = data[i + 8:i + 8 + nl].decode('utf-8', 'replace')
                if name not in ('.', '..'):
                    out.append((name, ino))
            i += rl
        return out

    def lookup(self, path):
        """Inode of an absolute path (symlinks in the path are not followed)."""
        node = self.inode(2)
        for comp in [c for c in path.split('/') if c]:
            if not node.is_dir():
                raise FileNotFoundError(path)
            entries = dict(self.listdir(node))
            if comp not in entries:
                raise FileNotFoundError(path)
            node = self.inode(entries[comp])
        return node

    def walk(self, path):
        """Yield (relative path, inode) for everything below a directory, sorted by name per level."""
        stack = [(self.lookup(path), '')]
        while stack:
            node, prefix = stack.pop()
            children = sorted(self.listdir(node))
            for name, ino in children:
                child = self.inode(ino)
                rel = prefix + name
                yield rel, child
                if child.is_dir():
                    stack.append((child, rel + '/'))
