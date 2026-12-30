"""Compare complete unpacked input with the SHA512-checked tarball."""
import sys, tarfile, os
from pathlib import Path
k = Path(sys.argv[1])
actual = {str(Path(d, f).relative_to(k.parent)) for d, dirs, files in os.walk(k) for f in dirs+files}
actual.add(k.name)
with tarfile.open(str(k)+'.tar.gz', 'r|gz') as t:
    for m in t:
        actual.remove(m.name)
        f = k.parent/m.name
        if m.issym():
            ok = os.readlink(f) == m.linkname
        elif f.is_symlink():
            ok = False
        elif m.isfile():
            ok = (f.is_file() and bool(f.stat().st_mode & 0o111) == bool(m.mode & 0o111)
                  and f.read_bytes() == t.extractfile(m).read())
        else:
            ok = m.isdir() and f.is_dir()
        if not ok:
            sys.exit('source mismatch: '+m.name)
if actual:
    sys.exit('extra source files: '+str(sorted(actual)[:5]))
print('Source tree OK')
