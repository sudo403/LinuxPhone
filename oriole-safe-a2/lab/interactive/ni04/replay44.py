"""Extract just the last five seconds of Big readings for the diskless VM."""
import json
from pathlib import Path
import sys
from lab.interactive.ni039.daily import fast

def extract(run):
    path,=run.glob('*/events.jsonl')
    points,rejected=fast(path)
    end=358708499
    window=[(t//1000,v[0]) for t,v in points if end-5000000<t<end]
    assert not rejected and len(window)>12 and window[-1][1]==85000
    assert 'NI042 critical big-thermal 90000 mC' in (run/'phone-kmsg.txt').read_text()
    for t,temp in window+[(end//1000,90000)]:
        print('{%d,%d},'%(t,temp))

if __name__=='__main__':
    extract(Path(sys.argv[1]))
