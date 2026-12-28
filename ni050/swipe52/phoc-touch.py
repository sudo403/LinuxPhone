import sys,time,subprocess
from pathlib import Path
stage=Path(sys.argv[1])
for i in range(510):
    log=stage/'serial.private'
    msg=log.read_text(errors='ignore') if log.exists() else ''
    if 'SWP52_READY' in msg:
        break
    if 'Kernel panic' in msg or 'SWP52_FAIL' in msg:
        raise SystemExit(1)
    time.sleep(1)
else:
    raise SystemExit(2)
time.sleep(3)
subprocess.run([sys.executable,'-IB',str(Path(__file__).with_name('phoc-qmp.py')),*sys.argv[1:]],check=True)
