"""Decode a complete bounded frame from a pre-recorded lab stream, never open a device."""
from pathlib import Path
import json, sys
import layout


def parse(data,virtual=False):
    if len(data)>8<<20:raise ValueError('budget')
    lines=data.replace(b'\r\n',b'\n').splitlines()
    current=None
    last=None
    for line in lines:
        if line==b'UFS52 BEGIN':current=[]
        elif current is not None:
            if line==b'UFS52 END':
                last=current
                current=None
            elif len(line)>119 or not line.startswith((b'NI050 ',b'NI052 ')) or len(current)>2048:
                current=None
            else:current.append(line.decode('ascii'))
    if not last:raise ValueError('missing frame')
    if any(s.startswith(('NI050 DENY','NI050 STOP','NI050 BLOCKED','NI052 STOP','NI052 READ failed','NI050 INVALID')) for s in last):
        return dict(state='BLOCKED',events=[s.split()[1] for s in last if not s.startswith('NI050 ALLOW')])
    return layout.parse(last,virtual=virtual)


if __name__=='__main__':
    p=Path(sys.argv[1])
    if not p.is_file() or p.is_symlink() or p.stat().st_size>8<<20:raise ValueError('regular bounded file only')
    print(json.dumps(parse(p.read_bytes(),sys.argv[2:]==['--virtual']),indent=2))
