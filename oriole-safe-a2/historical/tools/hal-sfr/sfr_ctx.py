"""Zeigt Einträge um eine Tabellenstelle als (str, str, wert, flag)-Tupel, 48 Byte je Eintrag."""
import sys, struct
from elftools.elf.elffile import ELFFile
path, at, before, after = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3]), int(sys.argv[4])
f = open(path, 'rb'); data = f.read(); elf = ELFFile(f)
segs = [s for s in elf.iter_segments() if s['p_type'] == 'PT_LOAD']
def v2o(va):
    for s in segs:
        if s['p_vaddr'] <= va < s['p_vaddr'] + s['p_filesz']:
            return va - s['p_vaddr'] + s['p_offset']
def string(ptr, ln):
    o = v2o(ptr)
    if o is None or not (0 < ln < 100): return '?'
    b = data[o:o+ln]
    return b.decode(errors='replace')
o0 = v2o(at) - 16   # Eintragsbeginn (Zeiger auf Feldnamen ist das 3. Wort)
for k in range(-before, after + 1):
    q = struct.unpack_from('<6Q', data, o0 + 48 * k)
    print(f"{k:+4d} {string(q[0], q[1]):34s} {string(q[2], q[3]):40s} {q[4]:#x} {q[5]}")
