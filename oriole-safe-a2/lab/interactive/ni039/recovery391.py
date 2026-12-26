"""Read-only eligibility for the specific NI-03.9 Power/thermA/thermB boundary."""
import subprocess as sp
import sys
from . import evidence as ev
from safe.installer import require

BASE_REV='5851ab310215b55da684daa6eaa847354cc274a3'
BASE_BOOT='88bc91f59193d703d92f60205ff59741d9deade2bcf3644a46f3972868ddcf33'
# Never load a mix of the two launchers. Reconstruct old attestations using
# the pinned previous release's decoder, offline, without touching its logs.
READ_OLD = """
import sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from lab.interactive import launcher as a
from lab.interactive.ni039 import suite as s
p=s.program(a)
j=Path(sys.argv[2])
assert s.recent(a.P/'logs')==j and p['kits']['NI-03.9']['revision']==sys.argv[3]
prefix=s.restore(a.P/'logs',j,p,a.read(a.BASE/'baseline.json')['id'],sys.argv[3])
assert [k for k,*_ in prefix]==['power361','power','thermA']
"""


def old_boundary(logs,prior,identity):
    saved=ev.load(prior/'suite.json')
    steps=saved['steps']
    require(saved['source']=='physical-program' and saved['status']=='STOP' and
            [steps[k]['status'] for k in ev.ORDER]==['PASS']*3+['STOP']+['BLOCKED']*9,
            'не та точка остановки')
    old=saved['program']['kits']['NI-03.9']
    require(old['revision']==BASE_REV and old['sha256']['boot.img']==BASE_BOOT,'нет исходной NI-03.9')
    attempts=ev.history(logs)
    require(len(attempts)>=4,'нет исходных испытаний')
    for k,d in zip(ev.ORDER[:4],attempts[-4:]):
        require(steps[k]['run']==d.name and (prior/k).samefile(d),'смена последовательности · '+k)
    d=attempts[-1]
    release=ev.load(d/'ni03.json')
    require(release['revision']==BASE_REV and release['wire39']=='thermB'
            and release['mode']=='power' and release['release']=='NI-03.9'
            and release['transport']=='physical-usb' and (d/'attempt').read_text().strip()=='NI-03.9',
            'ошибочная привязка thermB')
    ev.baseline(d,identity)
    before,after=[ev.load(d/(k+'.json')) for k in ('android','after')]
    for row in (before,after):
        ev.require_android(row,identity)
    require(all(before.get(k)==after.get(k) for k in before.keys()|after.keys() if k not in ('ota','battery'))
            and (d/'result.txt').read_text().strip() and not (d/'stop.txt').exists(),'Android не подтверждён')
    path=ev.stream(d)
    shots,_,_=ev.extra(path)
    require(len(shots)==3 and all(x['wire']=='thermB' for x in shots),'нет снимков thermB')
    ops,life=ev.stability351.wire_records(path)
    require(ops==ev.load(d/'cpufreq-operations.json') and life==ev.load(d/'lifecycle.json')
            and life and ops and all(not p['error'] and not p['timing_error'] and
            not p.get('wire_conflict') and p['transition_state'] in ('PENDING','CONFIRMED','EXTERNAL_LIMIT')
            and 0<=p['transition_age_us']<=1000000 and 0<=p['mono_us']-p['sensor_us']<=1500000 for p in ops),
            'ошибка X036')
    for i in (0,4,6):
        records=[p for p in ops if p['policy_id']==i]
        require(records and records[-1]['transition_state']=='CONFIRMED' and not records[-1]['pending_max'],
                'нет подтверждения policy'+str(i))
    require([x['return_reason'] for x in life if x.get('return_reason')]==[7] and
            life[-1].get('gpu_status')==77 and ev.load(d/'session-status.json')['power_status']==77,
            'требуется отдельный разбор иной причины STOP')
    with path.open() as f:
        records=list(ev.records(f))
    require([r['loss'] for r in records if 'loss' in r]==['USB'],'потеря данных')
    rows=[r for r in records if 'loss' not in r and not r['proxy']]
    require(rows and rows[-1]['telemetry']['reason']==7 and
            all(r['limited']==0 and r['telemetry']['reason'] in (0,7) and
                0<=r['now_us']-r['us']<=1500000 and all(type(v) is int and
                (-40000<=v<42000 if k=='bat' else 0<=v<70000) for k,v in r['zones'].items()) for r in rows)
            and all(0<=b['us']-a['us']<=1500000 for a,b in zip(rows,rows[1:])),
            'тепловая защита или потеря телеметрии')
    return dict(previous=prior.name,stop='thermB · status 77 · reason 7',stream=ev.sha(path),
                previous_boot=BASE_BOOT,previous_review='Исправлен порядок чтения часов. Точный источник старого 77 не записан.')


def requalify(app,prior,plan,identity,rev):
    logs=app.P/'logs'
    old=app.V.with_name('oriole-interactive-03.9')
    src=app.P/'work/ni039/src/oriole-safe-a2'
    require((old/'REVISION').read_text().strip()==BASE_REV and
            sp.check_output(['git','rev-parse','HEAD'],cwd=src,text=True).strip()==BASE_REV and
            not sp.check_output(['git','status','--porcelain'],cwd=src),'изменена исходная NI-03.9')
    info=old_boundary(logs,prior,identity)
    sp.run([sys.executable,'-IB',src/'lab/interactive/launcher.py','check'],cwd=old,
           stdin=sp.DEVNULL,check=True)
    sp.run([sys.executable,'-IB','-c',READ_OLD,str(src),str(prior),BASE_REV],stdin=sp.DEVNULL,check=True)
    for name in ('Image','nura.sqfs','kernel.config','ram-overlays.img','vendor_boot.img','gs101-oriole.dtb'):
        require(ev.sha(old/name)==ev.sha(app.V/name),'изменилась аппаратная база '+name)
    saved=ev.load(prior/'suite.json')
    require(saved['program']['kits']['NI-03.6.1']==plan['kits']['NI-03.6.1'] and
            saved['program']['baseline']==plan['baseline'] and saved['program']['stock']==plan['stock'],
            'изменена базовая сборка или baseline')
    # Only the unchanged 03.6.1 is eligible. Never give the new supervisor
    # credit for a test performed with the previous boot.img.
    d=logs/saved['steps']['power361']['run']
    proof=ev.verify(d,'power361',identity,rev)
    require(ev.chain(logs,identity,rev,'power')==[('power361',d)],'обнаружена другая попытка')
    return [('power361',d,proof,prior/'power361.shadow.jsonl')],info
