"""Ersetzt in Ghidra-Dekompilaten PTR_*_<adr> durch den Registernamen der HAL-Tabelle.
Aufruf: sfr_annotate.py liblyric_hwl.so <dekompilat-ordner>  (Ghidra-Basis 0x100000)."""
import re, struct, sys, os
from elftools.elf.elffile import ELFFile
path, d = sys.argv[1], sys.argv[2]
f = open(path, 'rb'); data = f.read(); elf = ELFFile(f)
segs = [s for s in elf.iter_segments() if s['p_type'] == 'PT_LOAD']
def v2o(va):
    for s in segs:
        if s['p_vaddr'] <= va < s['p_vaddr'] + s['p_filesz']:
            return va - s['p_vaddr'] + s['p_offset']
def string(ptr, ln):
    o = v2o(ptr)
    if o is None or not (0 < ln < 100): return None
    b = data[o:o+ln]
    return b.decode() if all(32 < c < 127 for c in b) else None
def o2v(off):
    for s in segs:
        if s['p_offset'] <= off < s['p_offset'] + s['p_filesz']:
            return off - s['p_offset'] + s['p_vaddr']
sec = elf.get_section_by_name('.data.rel.ro'); base = sec['sh_offset']; size = sec['sh_size']
names = {}
for off in range(base, base + size - 48, 8):
    q = struct.unpack_from('<6Q', data, off)
    blk = string(q[0], q[1]); name = string(q[2], q[3])
    if blk and name and q[5] in (0, 1):
        names[o2v(off) + 0x100000] = f"{blk}.{name}[{q[4]:#x}]" if q[4] != 0xffffffff else f"{blk}.{name}[n/a]"
pat = re.compile(r'PTR_\w*?_?([0-9a-f]{8})\b')
for fn in os.listdir(d):
    if not fn.endswith('.c'): continue
    p = os.path.join(d, fn); s = open(p).read()
    t = pat.sub(lambda m: f"<{names[int(m.group(1),16)]}>" if int(m.group(1),16) in names else m.group(0), s)
    open(p.replace('.c', '.ann.c'), 'w').write(t)
print(len(names), "Tabelleneinträge")
