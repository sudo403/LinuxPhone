"""Replay historical desktop data into a fresh, private, non-authorizing report."""
from pathlib import Path
import json
import os
import sys
from . import evidence as ev
from .summary import Journal, dump, sample_log, metrics


def replay(run,out):
    os.umask(0o077)
    path=ev.stream(run)
    digest=ev.sha(path)
    config=ev.load(run/'ni03.json')
    if config['release']!='NI-04.2' or not (run/'stop.txt').is_file():
        raise ValueError('expected an incomplete NI-04.2 session')
    out.mkdir(mode=0o700)
    journal=Journal(out.parent,{'desktop':True,'limits':'Офлайн-разбор NI-04.2. Исходный STOP сохранён.'},dry=True,folder=out)
    journal.data.update(status='STOP',source='offline-replay',reason='Android INCOMPLETE')
    ev.report.one(path,out/'decoded-gpu')
    row=journal.rows['gpu']
    row.update(status='STOP',run=run.name,android='INCOMPLETE',stream_sha256=digest)
    with path.open() as f:
        rows=[[r['us'],r['zones'],r['telemetry']['MHz'],r['telemetry']['gpu_MHz'],r['linux']['cooling']]
              for r in ev.records(f) if not r.get('loss') and not r['proxy'] and
              all(type(v) is int for v in r['zones'].values())]
    row['unverified_partial']=metrics(rows)
    journal.temperatures('gpu',row,run,rows,True)
    dump(out/'gpu.samples.json',json.dumps(list(sample_log(rows))))
    journal.render()
    assert digest==ev.sha(path)
    print(row['termination'],row['unverified_partial']['peaks_mC'],out/'REPORT.html')


if __name__=='__main__':
    replay(*(Path(x).resolve() for x in sys.argv[1:]))
