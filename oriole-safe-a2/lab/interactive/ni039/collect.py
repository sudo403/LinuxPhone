"""Invoked only in the guest. No temperature reads. Two metadata snapshots."""
import base64
import json
import os
import sys
import time
import zlib
from pathlib import Path

sys.path.insert(0, '/usr/local/lib/ni039')
from capture import capture


def publish(index, record, directory):
    raw = json.dumps(record, separators=(',', ':'), allow_nan=False).encode()
    data = base64.b64encode(zlib.compress(raw))
    if len(data)>3600:
        raise ValueError('snapshot exceeds ACM budget')
    out = directory / str(index)
    with (directory/'tmp').open('xb') as f:
        f.write(data)
    os.replace(directory/'tmp',out)


if __name__=='__main__':
    assert os.getuid()==65534
    run=Path('/run/nura')
    for _ in range(100):
        if (run/'metrics').exists():
            break
        time.sleep(.1)
    stage=(run/'trial39').read_text()
    for i,delay in enumerate((0,5,9)):
        time.sleep(delay)
        r=capture(Path('/'))
        # Kernel counts only. Never read temp or program any cooling state.
        nodes=list(Path('/sys/bus/platform/drivers/gs101-acpm-tmu').glob('*/ni04_status'))
        if len(nodes)==1:
            values=list(map(int,nodes[0].read_text().split()))
            if len(values)==10:
                r['native']=dict(actors=values[0],errors=values[1],irq=values[2:4],samples=values[4:])
        r.update(wire=stage,index=i)
        publish(i,r,Path('/run/ni039'))
