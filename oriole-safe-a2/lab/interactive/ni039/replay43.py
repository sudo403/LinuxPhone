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
    android='INCOMPLETE'
    if config['release'] in ('NI-04.3','NI-04.4'):
        before,after=[ev.load(run/(k+'.json')) for k in ('android','after')]
        identity=before['id']
        ev.baseline(run,identity)
        for item in (before,after):
            ev.require_android(item,identity)
        if ((run/'stop.txt').exists() or not (run/'result.txt').read_text().strip() or
            any(before.get(k)!=after.get(k) for k in before.keys()|after.keys() if k not in ('battery','ota'))):
            raise ValueError('incomplete return')
        android='VERIFIED · OTA '+(after.get('ota') or 'UNKNOWN')
    elif config['release']!='NI-04.2' or not (run/'stop.txt').is_file():
        raise ValueError('expected NI-04.2, NI-04.3 or NI-04.4')
    out.mkdir(mode=0o700)
    journal=Journal(out.parent,{'desktop':True,'limits':'Офлайн-разбор '+config['release']+'. Исходный STOP сохранён. '+android},dry=True,folder=out)
    journal.data.update(status='STOP',source='offline-replay',reason='Android '+android)
    ev.report.one(path,out/'decoded-gpu')
    row=journal.rows['gpu']
    row.update(status='STOP',run=run.name,android=android,stream_sha256=digest)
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
