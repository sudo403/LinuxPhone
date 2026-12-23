# FBPK v2 (AOSP fbpacktool, Pixel-Bootloader-Abbild) auflisten/entpacken: python3 -I fbpk.py <img> [zielordner]
# CRC-Spalte stimmt bei slider-17.0 nicht (anderes Prüfsummenverfahren) – Offsets/Größen sind korrekt.
import struct, sys, os, zlib
d = open(sys.argv[1], 'rb').read()
H = '<IIII16s64sIIII'
magic, ver, hsz, esz, plat, pver, slot, align, n, total = struct.unpack_from(H, d, 0)
assert magic == 0x4b504246, hex(magic)
print(f'v{ver} header {hsz} entry {esz} platform {plat.rstrip(b"\0").decode()} version {pver.rstrip(b"\0").decode()} entries {n} total {total}')
E = '<I36s40sQQII'
out = sys.argv[2] if len(sys.argv) > 2 else None
for i in range(n):
    t, name, prod, off, size, slotted, crc = struct.unpack_from(E, d, hsz + i * esz)
    name = name.rstrip(b'\0').decode(); prod = prod.rstrip(b'\0').decode()
    blob = d[off:off + size]
    ok = (zlib.crc32(blob) & 0xffffffff) == crc
    print(f'{i:3d} t{t} {name:20s} {prod:12s} off 0x{off:08x} size {size:9d} slotted {slotted} crc {"ok" if ok else "FALSCH"} {blob[:8].hex()}')
    if out and t == 1:
        os.makedirs(out, exist_ok=True)
        open(os.path.join(out, f'{i:03d}_{name}.bin'), 'wb').write(blob)
