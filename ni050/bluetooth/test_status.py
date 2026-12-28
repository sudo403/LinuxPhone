"""Synthetic sysfs trees and D-Bus responses only. No actual SSH or hardware."""
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parent))
import status


def check():
    module={'__name__':'fixture'}
    exec(status.WORKER, module)
    snap=module['snapshot']
    with tempfile.TemporaryDirectory() as d, patch.object(sp,'check_output') as read:
        root=Path(d)
        assert snap(root)=={}
        uart=root/'bus/platform/devices/175b0000.serial'
        (uart/'driver').mkdir(parents=True)
        assert snap(root)['uart16_bound']==1 and snap(root)['powered']==-1
        child=uart/'serial0/serial0-0'
        (child/'driver').mkdir(parents=True)
        serial=root/'bus/serial/devices'
        serial.mkdir(parents=True)
        (serial/'serial0-0').symlink_to(child)
        hci=root/'class/bluetooth/hci0'
        hci.parent.mkdir(parents=True)
        hci.symlink_to(serial)
        assert snap(root)['hci_uart16']==0 and snap(root)['adapter']==0
        read.assert_not_called()
        hci.unlink()
        hci.symlink_to(child)
        for i,kind in enumerate(('wlan','bluetooth')):
            radio=root/'class/rfkill'/f'rfkill{i}'
            radio.mkdir(parents=True)
            (radio/'type').write_text(kind)
            (radio/'soft').write_text(str(i))
            (radio/'hard').write_text(str(1-i))
        read.return_value=b'b false\n'
        data=snap(root)
        assert data==dict(zip(status.KEYS,[1,1,1,1,1,1,0,1,0]))
        assert '--auto-start=no' in read.call_args.args[0] and read.call_args.kwargs['timeout']==1
        read.return_value=b'b true\n'
        assert snap(root)['powered']==1
        read.side_effect=sp.TimeoutExpired('busctl',1)
        assert snap(root)['powered']==-1
        (radio/'hard').unlink()
        assert snap(root)['hard_blocked']==-1
    net=SimpleNamespace(options=lambda:[],target=lambda:'synthetic')
    with patch.object(sp,'run') as run:
        run.return_value.stdout=json.dumps(data).encode()
        assert status.probe(net)==data and 0<run.call_args.kwargs['timeout']<3
        for bad in [dict(data,name='blocked'),dict(data,powered='1'),dict(data,powered=True),
                    dict(data,hci_count=999),{},None]:
            run.return_value.stdout=json.dumps(bad).encode()
            assert status.probe(net)=={}
        run.side_effect=sp.TimeoutExpired('ssh',3)
        assert status.probe(net)=={}
    print('PASS UART16, HCI ancestry, rfkill, no D-Bus activation, power, timeouts and numeric telemetry')


if __name__=='__main__':
    check()
