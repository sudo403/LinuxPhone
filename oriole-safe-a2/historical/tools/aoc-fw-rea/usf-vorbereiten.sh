#!/bin/sh
# usf-vorbereiten.sh [rea]: quellen/usf-rea/ aus dem Stock-Abbild füllen (Bibliotheken, Firmware, Registry-Skripte,
# bionic-Laufzeit für tools/usf/abgleich). Mit „rea“ zusätzlich alles mit Ghidra dekompilieren (x1: rund 5 min).
set -e
R=$(cd "$(dirname "$0")/../.." && pwd); D=$R/quellen/usf-rea; S=$R/tools/aoc-fw-rea
Z=$R/stock/oriole-cp3a.261005.002.a1/image-oriole-cp3a.261005.002.a1.zip
mkdir -p "$D/vendor" "$D/registry" "$D/aus" "$D/proj" "$D/proj2" "$D/root/system/bin" "$D/root/system/lib64"; cd "$D"
unzip -o -q "$Z" vendor.img system.img -d .
for p in /lib64/libusf.so /lib64/sensors.usf.so /firmware/aoc.bin /etc/init/init.usf.rc; do
  debugfs -R "dump $p vendor/$(basename $p)" vendor.img 2>/dev/null
done
debugfs -R "rdump /etc/sensors registry" vendor.img 2>/dev/null
python3 - <<'P'
import os, re, subprocess
R = 'root/system/lib64'
def dump(img, src, dst):
    subprocess.run(['debugfs', '-R', f'dump {src} {dst}', img], capture_output=True)
    if os.path.exists(dst) and not os.path.getsize(dst): os.unlink(dst)
    return os.path.exists(dst)
dump('system.img', '/system/bin/bootstrap/linker64', 'root/system/bin/linker64')
for l in ('libc.so', 'libm.so', 'libdl.so', 'libdl_android.so'):
    dump('system.img', f'/system/lib64/bootstrap/{l}', f'{R}/{l}')
todo, fertig = ['libusf.so'], {'libc.so', 'libm.so', 'libdl.so', 'libdl_android.so'}
while todo:
    l = todo.pop()
    if l in fertig: continue
    fertig.add(l)
    if not any(dump(i, s + l, f'{R}/{l}') for i, s in (('vendor.img', '/lib64/'), ('system.img', '/system/lib64/'))):
        print('fehlt:', l); continue
    o = subprocess.run(['readelf', '-dW', f'{R}/{l}'], capture_output=True, text=True).stdout
    todo += re.findall(r'NEEDED.*\[(.+?)\]', o)
P
chmod +x root/system/bin/linker64; rm -f vendor.img system.img
[ "$1" = rea ] || exit 0
GH=$(command -v ghidra-analyzeHeadless || echo /opt/ghidra/support/analyzeHeadless)
for p in libusf.so sensors.usf.so; do
  "$GH" "$D/proj" hal -import "vendor/$p" -overwrite -scriptPath "$S" -postScript Alle.java "$D/aus/$p.c" > "aus/$p.log" 2>&1
done
python3 -I "$S/mkelf.py" vendor/aoc.bin a32b.elf
"$GH" "$D/proj2" aoc -import a32b.elf -overwrite -scriptPath "$S" -postScript Alle.java "$D/aus/a32b.c" > aus/a32b.log 2>&1
