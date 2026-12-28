"""Read-only historical review and controlled replay through the NI-05 receiver.
Run from oriole-safe-a2 with PYTHONPATH=. Only aggregate timings leave tempdir.
"""
import argparse
import base64
import contextlib
import json
import os
from pathlib import Path
import select
import tempfile
import time
from unittest.mock import patch

from lab.interactive.monitor import ACMReader, Log, Wire
from lab.interactive.ni039.evidence import receipt, stream
from safe.installer import Stop


def review(path):
    try:
        with path.open() as f:
            receipt(f)
        verdict='fresh'
    except Stop as e:
        verdict=str(e)
    frames=[]
    with path.open() as f:
        for line in f:
            obj=json.loads(line)
            if obj['source']=='phone' and 'acm_rx_ns' in obj:
                data=base64.b64decode(obj['raw'],validate=True) if 'raw' in obj else obj['text'].encode()
                frames.append((obj['acm_rx_ns'],obj['monotonic_ns'],data))
    if not frames:
        return dict(original=verdict,blocks=0),[]
    stale=[t for t,w,_ in frames if w-t>1500000000]
    first=stale[0] if stale else max(frames,key=lambda r:r[1]-r[0])[0]
    burst=[r for r in frames if first-2000000000<=r[0]<first+500000000]
    return dict(original=verdict,blocks=len(frames),stale=len(stale),
        peak_ms=max(w-t for t,w,_ in frames)/1e6,
        received_prior_500ms=sum(first-500000000<=t<first for t,_,_ in frames),
        logged_prior_500ms=sum(first-500000000<=w<first for _,w,_ in frames)),burst


def simulate(burst,legacy):
    class Source(ACMReader):
        def read(self):
            # Preserve original segmentation and inter-arrival times, removing
            # tty and device scheduling from the experiment.
            start=time.monotonic_ns()
            for t,_,data in burst:
                when=start+t-burst[0][0]
                delay=when-time.monotonic_ns()
                if delay>0:time.sleep(delay/1e9)
                self.last=time.monotonic_ns()
                self.pending.put_nowait((self.last,data))
                self.total+=len(data)
                self.peak=max(self.peak,self.pending.qsize())
                os.eventfd_write(self.notify,1)
            self.end='tty EOF'
            self.ended=time.monotonic_ns()
            os.eventfd_write(self.notify,1)

    real=os.fdatasync
    def delayed(fd):
        time.sleep(.0016) # model per-barrier cost, not an estimate of disk latency
        real(fd)

    with tempfile.TemporaryDirectory() as tmp, open(os.devnull,'w') as sink, contextlib.redirect_stdout(sink):
        log=Log(Path(tmp))
        if legacy:log.batch=contextlib.nullcontext
        wire=Wire(log,None)
        with patch('os.fdatasync',delayed):
            reader=Source(None)
            while select.select([reader.notify],[],[],6)[0] and reader.receive(wire):pass
            reader.close(wire)
            log.close()
        assert reader.end=='tty EOF' and reader.total==sum(len(data) for _,_,data in burst)
        path=log.run/'events.jsonl'
        output,copy=review(path)
        assert output['blocks']==len(burst)
        with path.open() as f:
            payloads=[base64.b64decode(r['raw']) if 'raw' in r else r['text'].encode()
                      for r in map(json.loads,f) if r['source']=='phone']
        assert payloads==[r[2] for r in burst]
        return dict(peak_ms=output['peak_ms'],blocks=len(burst),bytes=reader.total,
                    sync=log.sync_count,queue=reader.peak,transport=output['original'])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('run',type=Path)
    parser.add_argument('--burst',action='store_true')
    args=parser.parse_args()
    result,sample=review(stream(args.run))
    print(json.dumps(result,ensure_ascii=False),flush=True)
    if args.burst:
        for label,legacy in [('per-record',True),('group',False)]:
            print(label,json.dumps(simulate(sample,legacy),ensure_ascii=False),flush=True)
