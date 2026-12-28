"""Read-only telemetry over an already authenticated NI-05.2 NCM session."""
import json
import subprocess as sp
import time

KEYS = 'uart16_bound serdev_bound hci_count hci_uart16 rfkill_count soft_blocked hard_blocked adapter powered'.split()

# No agents, discovery, device or adapter names, identifiers or automatic D-Bus activation.
WORKER = r'''
import json
from pathlib import Path
import subprocess as sp


def snapshot(root):
    def read(file):
        try:
            return file.read_text().strip()
        except OSError:
            return ''
    uart = root/'bus/platform/devices/175b0000.serial'
    radios = [p for p in (root/'class/rfkill').glob('rfkill[0-9]*') if read(p/'type') == 'bluetooth']
    controllers = [p for p in (root/'class/bluetooth').glob('hci*') if p.name[3:].isdecimal()]
    if not (uart.exists() or radios or controllers):
        return {}
    def on_uart(path):
        return uart.name in path.resolve().parts
    def blocked(key):
        flags = [read(x/key) for x in radios]
        return 1 if '1' in flags else 0 if flags and all(x == '0' for x in flags) else -1
    serial = [p for p in (root/'bus/serial/devices').glob('*') if on_uart(p)]
    powered = -1
    if len(controllers) == 1 and controllers[0].name == 'hci0' and on_uart(controllers[0]):
        try:
            reply = sp.check_output(['/usr/bin/busctl','--system','--auto-start=no','--timeout=750ms',
                        'get-property','org.bluez','/org/bluez/hci0','org.bluez.Adapter1','Powered'],
                        timeout=1, stderr=sp.DEVNULL).strip()
            powered = {b'b true':1,b'b false':0}.get(reply,-1)
        except (OSError,sp.SubprocessError):
            pass
    return dict(uart16_bound=int((uart/'driver').is_dir()),
                serdev_bound=int(any((p/'driver').is_dir() for p in serial)),
                hci_count=len(controllers),hci_uart16=sum(map(on_uart,controllers)),
                rfkill_count=len(radios),soft_blocked=blocked('soft'),hard_blocked=blocked('hard'),
                adapter=int(powered>=0),powered=powered)


if __name__ == '__main__':
    print(json.dumps(snapshot(Path('/sys'))))
'''


def probe(net):
    try:
        until = time.monotonic() + 2.9
        cmd = ['/usr/bin/ssh','-T',*net.options(),net.target(),'/usr/bin/python3 -IB -']
        left = until - time.monotonic()
        if left <= 0:
            return {}
        p = sp.run(cmd, input=WORKER.encode(), stdout=sp.PIPE, stderr=sp.DEVNULL, timeout=left, check=True)
        if len(p.stdout) > 512:
            return {}
        data = json.loads(p.stdout)
        if (type(data) is dict and set(data) == set(KEYS)
                and all(type(val) is int and -1 <= val <= (64 if key in
                    ('hci_count','hci_uart16','rfkill_count') else 1) for key,val in data.items())):
            return data
    except Exception:
        return {}
    return {}
