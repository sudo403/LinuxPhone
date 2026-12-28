"""Only the synthetic QEMU instance produced by gui.py. Hold the Phosh bar or retry the guest MobileSettings shortcut."""
import json
import os
from pathlib import Path
import socket
import sys
import time
from PIL import Image

base = Path(os.environ.get('P', Path.home()/'Apps/LinuxPhone'))/'work/ni050/mesa'
vm = Path(sys.argv[1]).resolve(strict=True)
if vm.name!='vm' or vm.parent.parent != base.resolve() or not vm.parent.name.startswith('gui.'):
    raise ValueError(vm)
if json.loads((vm/'full-result.json').read_text())['physical_gs101'] is not False:
    raise ValueError(vm)
sock = socket.socket(socket.AF_UNIX)
sock.settimeout(4)
sock.connect(str(vm/'qmp.sock'))
f = sock.makefile('r')
assert 'QMP' in json.loads(f.readline())


def cmd(op, **args):
    sock.sendall(json.dumps(dict(execute=op,arguments=args)).encode()+b'\n')
    while True:
        data = json.loads(f.readline())
        if 'error' in data:
            raise RuntimeError(data['error'])
        if 'return' in data:
            return data['return']


def event(kind, **args):
    cmd('input-send-event', events=[dict(type=kind, data=args)])


cmd('qmp_capabilities')
def snapshot(name):
    cmd('screendump', filename='/tmp/q/extra.ppm')
    with Image.open(vm/'extra.ppm') as im:
        im.save(vm/(name+'.png'))
        return im.copy()


mobile = len(sys.argv)>2 and sys.argv[2]=='--mobile'
if mobile:
    # Click only if this guest is displaying the same launcher tile.
    with Image.open(vm/'boot1.png') as home:
        region = (555,556,710,716)
        if snapshot('before-mobile').crop(region).tobytes() != home.crop(region).tobytes():
            raise SystemExit('Launcher is not visible')
coords=(0.875, 0.387) if mobile else (0.5, 0.991)
for axis, value in zip('xy', coords):
    event('abs', axis=axis, value=int(value*32767))
time.sleep(.3)
event('btn',button='left',down=True)
time.sleep(.22 if mobile else 1.8)
event('btn',button='left',down=False)
if mobile:
    for i in range(1,6):
        time.sleep(9)
        snapshot('mobile-retry-'+str(i))
else:
    time.sleep(6)
    snapshot('bar')
