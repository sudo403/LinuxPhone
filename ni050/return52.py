"""Summarize the diskless boot test without exporting a raw console."""
from pathlib import Path
import sys
import hashlib
import json
import re

w = Path(__file__).resolve().parents[2]
root = w.parents[1]/'outputs/oriole-interactive-05.2'
run = Path(sys.argv[1]).resolve(strict=True)
if run.parent!=w or not run.name.startswith('vm-ram.'):
    raise ValueError('unknown VM directory')
result = {}
for name in ('connectivity','desktop'):
    log = (run/(name+'.log')).read_text(errors='replace')
    if ('TIMER guards OK' not in log or log.count('Restarting system')!=1 or
            re.search(r'TIMER STOP|Kernel panic|Oops:|BUG:|initramfs unpacking failed',log)):
        raise ValueError('missing restart or guest fault')
    stamps = []
    for key in ('entry','request'):
        t, = re.findall(r'TIMER '+key+r'_ns +(\d+)',log)
        stamps.append(int(t))
    delta = (stamps[1]-stamps[0])/1e6
    if not 12000<=delta<30000:
        raise ValueError('unexpected exit time')
    item = dict(request_ms=round(delta,3),restart=True,hardware=False)
    for f in ('Image','boot.img','init','generic.cpio.lz4'):
        with (root/name/f).open('rb') as stream:
            item[f]=hashlib.file_digest(stream,'sha256').hexdigest()
    result[name]=item
(root/'vm-tests/return.json').write_text(json.dumps(result,indent=2)+'\n')
