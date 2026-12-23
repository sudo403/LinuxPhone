# Baut ein minimales bionic-Wurzelverzeichnis für Android-Programme aus den Stock-Abbildern.
import os, subprocess, sys
S = sys.argv[1]            # Scratchpad
ROOT = sys.argv[2]         # Ziel
progs = sys.argv[3:]       # z. B. vendor:/bin/hw/lhd
IMG = {'vendor': S + '/vendor-img/vendor.img', 'system': S + '/sys-img/system.img',
       'apexrt': S + '/sys-img/apex-rt/apex_payload.img'}
DST = {'vendor': '/vendor', 'system': '/system', 'apexrt': '/apex/com.android.runtime'}
SEARCH = [('vendor', '/lib64'), ('system', '/system/lib64'), ('apexrt', '/lib64/bionic'), ('apexrt', '/lib64')]
def dbg(img, cmd):
    return subprocess.run(['debugfs', '-R', cmd, IMG[img]], capture_output=True, text=True).stdout
def exists(img, path):
    o = dbg(img, 'stat ' + path)
    return 'Inode:' in o, ('Type: symlink' in o), o
def dump(img, path, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    subprocess.run(['debugfs', '-R', 'dump %s %s' % (path, dst), IMG[img]], capture_output=True)
def target(img, path):
    rel = path[len('/system'):] if img == 'system' and path.startswith('/system') else path
    return ROOT + DST[img] + rel
def needed(f):
    o = subprocess.run(['readelf', '-d', f], capture_output=True, text=True).stdout
    return [l.split('[')[1].split(']')[0] for l in o.splitlines() if '(NEEDED)' in l]
done, missing, queue = {}, [], []
for p in progs:
    img, path = p.split(':', 1)
    dst = target(img, path); dump(img, path, dst); os.chmod(dst, 0o755); queue.append(dst)
while queue:
    f = queue.pop()
    for lib in needed(f):
        if lib in done or lib in missing: continue
        for img, d in SEARCH:
            ok, sym, o = exists(img, d + '/' + lib)
            if ok and not sym:
                dst = target(img, d + '/' + lib); dump(img, d + '/' + lib, dst)
                done[lib] = img + ':' + d; queue.append(dst); break
        else:
            missing.append(lib)
# Linker
dump('apexrt', '/bin/linker64', ROOT + '/apex/com.android.runtime/bin/linker64'); os.chmod(ROOT + '/apex/com.android.runtime/bin/linker64', 0o755)
os.makedirs(ROOT + '/system/bin', exist_ok=True)
if not os.path.lexists(ROOT + '/system/bin/linker64'):
    os.symlink('/apex/com.android.runtime/bin/linker64', ROOT + '/system/bin/linker64')
# Ohne /linkerconfig sucht der Linker nur in /system/lib64 und /vendor/lib64:
# alles aus der Runtime-APEX dort verlinken (libc, libm, libdl, libdl_android …)
for lib, src in done.items():
    if src.startswith('apexrt:'):
        l = ROOT + '/system/lib64/' + lib
        if not os.path.lexists(l): os.symlink('/apex/com.android.runtime' + src.split(':', 1)[1] + '/' + lib, l)
print('Bibliotheken:', len(done)); print('fehlend:', missing)
for k, v in sorted(done.items()): print('  ', v, k)
