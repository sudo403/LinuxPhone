"""Extrahiert Register-Tabellen {block_ptr, block_len, name_ptr, name_len, offset, flag} aus .data.rel.ro."""
import sys, struct, collections
from elftools.elf.elffile import ELFFile
path = sys.argv[1]
f = open(path, 'rb'); data = f.read(); elf = ELFFile(f)
segs = [s for s in elf.iter_segments() if s['p_type'] == 'PT_LOAD']
def v2o(va):
    for s in segs:
        if s['p_vaddr'] <= va < s['p_vaddr'] + s['p_filesz']:
            return va - s['p_vaddr'] + s['p_offset']
def string(ptr, ln):
    o = v2o(ptr)
    if o is None or ln <= 0 or ln > 80: return None
    b = data[o:o+ln]
    if not all(32 < c < 127 for c in b): return None
    return b.decode()
sec = elf.get_section_by_name('.data.rel.ro'); base = sec['sh_offset']; size = sec['sh_size']
out = collections.defaultdict(list)
for off in range(base, base + size - 48, 8):
    q = struct.unpack_from('<6Q', data, off)
    blk = string(q[0], q[1]); name = string(q[2], q[3])
    if blk and name and q[4] < 0x100000 and q[5] in (0, 1, 2, 3):
        out[blk].append((q[4], name, q[5], off))
for blk, regs in sorted(out.items()):
    print(f"## {blk}: {len(regs)} Register")
    for o, n, fl, _ in sorted(set((r[0], r[1], r[2], 0) for r in regs)):
        print(f"  {o:#07x} {n} {fl}")
