"""Read a copy of an append-only file on the laptop. No transport handles."""
import json
import os
import subprocess as sp
import threading
import time
from . import evidence as ev


class Live:
    def __init__(self, path, out, label):
        self.path,self.out,self.label=path,out,label
        self.done=threading.Event()
        self.error=None
        self.thread=threading.Thread(target=self.run,daemon=True)
        self.thread.start()

    def run(self):
        try:
            with self.path.open('rb') as src,self.out.open('xb') as dst,sp.Popen(
                    [ev.TOOLS/'observe'],stdin=sp.PIPE,stdout=dst,start_new_session=True) as proc:
                self.proc=proc
                with proc.stdin:
                    while True:
                        chunk=src.read(65536)
                        if chunk:
                            proc.stdin.write(chunk)
                            proc.stdin.flush()
                        elif self.done.is_set():
                            break
                        else:
                            self.done.wait(.2)
                if proc.wait(timeout=10):
                    raise RuntimeError('observe')
                os.fsync(dst.fileno())
        except Exception as exc:
            self.error=type(exc).__name__

    def show(self,elapsed):
        if self.error:
            raise RuntimeError('Shadow '+self.error)
        if not self.out.exists():
            return
        with self.out.open('rb') as f:
            f.seek(max(0,self.out.stat().st_size-262144))
            lines=f.read().split(b'\n')
        if len(lines)<2:
            return
        row=json.loads(lines[-2])
        if 'telemetry' not in row:
            print(self.label,'ACM',row.get('faults'),flush=True)
            return
        t=row['telemetry']
        age=(time.monotonic_ns()-t['rx_ns'])/1e9
        z=' '.join(f"{k}={v['C']:g}" for k,v in row['zones'].items())
        print(f"{self.label} {int(elapsed)}s · ACM {age:.1f}s · {z} °C · CPU {t['MHz']} GPU {t['gpu_MHz']} MHz"
              f" · cooling {row['linux']['cooling']} Nura {(row['nura'] or {}).get('level')} limited {row['limited']}"
              f" · Shadow {row['action']}",flush=True)
        # Only the actual controller and stream faults can veto advancement.
        if (row['limited'] or t['reason'] not in (0,1) or row['policy_alerts'] or
                (row['clock']=='batch' and ('stale' in row['faults'] or
                  any(x.startswith('invalid:') for x in row['faults'])))):
            raise RuntimeError('защита/CPUFreq/датчики · дождитесь Android')

    def close(self):
        self.done.set()
        self.thread.join(15)
        if self.thread.is_alive() and hasattr(self,'proc'):
            self.proc.kill()
        ev.require(not self.error and not self.thread.is_alive() and self.out.stat().st_size,
                   'журнал Shadow не завершён')
