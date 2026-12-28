"""Aggregate read-only records. Output deliberately excludes wall time and device identity."""
import csv, json, statistics
from pathlib import Path
here=Path(__file__).resolve().parent
p=here.parents[3]
w=here.parents[1]


def sample(d):
    def load(name):return json.loads((d/(name+'.json')).read_text())
    pm=[s['pm_detail'] for s in load('driver-report') if s.get('pm_detail')]
    pw=load('power-report')
    assert all(0<=r['raw']<65535 and r['cycles']==(r['raw']+50)//100+655*r['overflow'] for r in pm)
    assert all(r['task']==11520 and r['design_mah']==4524 for r in pm)
    def series(rows,keys):
        result={}
        for key in keys.split():
            a=[x[key] for x in rows if x.get(key) is not None]
            result[key]=[a[0],min(a),statistics.median(a),max(a),a[-1]]
        return result
    return dict(release=(d/'attempt').read_text().strip(),pm_rows=len(pm),power_rows=len(pw),
                pm=series(pm,'raw overflow cycles full_mah design_mah rem_mah boot_capnom_raw health10'),
                power=series(pw,'battery mA mV dC online'),remaining_above_full=sum(x['rem_mah']>x['full_mah'] for x in pm))


def window():
    d=p/'logs/NI-05.1-20261228-203910-analysis'
    with (d/'frames.csv').open() as f:
        rows=[r for r in csv.DictReader(f) if 557000000<=int(r['mono_us'])<580000000]
    close=min(rows,key=lambda r:abs(int(r['mono_us'])-572854000))
    return dict(windows=len(rows),nearest=close,worst_p95_ms=max(float(r['p95_ms']) for r in rows if r['p95_ms']),
                worst_p99_ms=max(float(r['p99_ms']) for r in rows if r['p99_ms']),median_fps=statistics.median(float(r['fps']) for r in rows if r['fps']))


if __name__=='__main__':
    print(json.dumps(dict(order=['first','min','median','max','last'],
            battery=[sample(p/'logs'/s) for s in ('ni.hfvjmccn','ni.xbvsyhya')],
            ui=window()),indent=2))
