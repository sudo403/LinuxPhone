"""Sucht in .data.rel.ro/.data nach 64-Bit-Zeigern auf gegebene Strings (RELR: Ziel steht an der Stelle)."""
import sys, struct
from elftools.elf.elffile import ELFFile

path, *names = sys.argv[1:]
f = open(path, 'rb'); data = f.read(); elf = ELFFile(f)
def v2o(va):
    for seg in elf.iter_segments():
        if seg['p_type'] == 'PT_LOAD' and seg['p_vaddr'] <= va < seg['p_vaddr'] + seg['p_filesz']:
            return va - seg['p_vaddr'] + seg['p_offset']
def o2v(off):
    for seg in elf.iter_segments():
        if seg['p_type'] == 'PT_LOAD' and seg['p_offset'] <= off < seg['p_offset'] + seg['p_filesz']:
            return off - seg['p_offset'] + seg['p_vaddr']
targets = {}
for n in names:
    b = b'\0' + n.encode() + b'\0'
    i = data.find(b)
    while i >= 0:
        targets[o2v(i + 1)] = n; i = data.find(b, i + 1)
for sec in ('.data.rel.ro', '.data'):
    s = elf.get_section_by_name(sec); base = s['sh_offset']; size = s['sh_size']
    for off in range(base, base + size - 8, 8):
        (q,) = struct.unpack_from('<Q', data, off)
        if q in targets:
            blob = data[off-24:off+40]
            print(f"{targets[q]:24s} {sec} @{o2v(off):#x}: " + ' '.join(f'{x:016x}' for x in struct.unpack('<8Q', blob)))
