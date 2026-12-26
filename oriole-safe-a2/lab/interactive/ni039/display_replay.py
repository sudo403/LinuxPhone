"""One investigated boundary. Never edit a source session or infer consent."""
import hashlib
import json
from pathlib import Path
import subprocess as sp
import tempfile
from . import evidence as ev
from .summary import Journal, dump
from safe.installer import require

BASE='af2a0fe813df907f390711006f50298f7c1fb4aa'
# Aggregate fingerprint of the reviewed local inputs, not a cached verdict.
INPUTS='d6d9edd306c892d6614c2cbb34fedf0dc8c2d0aa339ab4c1117de05767a87c6e'
PREFIX=tuple(ev.ORDER[:8])


def boundary(saved,plan):
    require(saved['source']=='physical-program' and saved['status']=='STOP' and
            saved['reason']=='расхождение session-status' and
            saved['steps']['display']['reason']==saved['reason'] and
            list(saved['steps'])==ev.ORDER and
            [r['status'] for r in saved['steps'].values()]==['PASS']*7+['STOP']+['BLOCKED']*5,
            'нужна исходная остановка проверки Display')
    require(saved['program']=={k:v for k,v in plan.items() if k!='host_revision'} and
            plan['kits']['NI-03.9.1']['revision']==BASE,'изменение исходной программы')
    require(plan['steps'][8][0]=='devfreq','порядок испытаний')


def inventory(prior):
    from .suite import sources
    data={n:ev.sha(prior/n) for n in ('suite.json','events.jsonl')}
    for stage in PREFIX:
        d=(prior/stage).resolve(strict=True)
        require(d.parent==prior.parent and d.name.startswith('ni.'),'каталог программы')
        data[stage]=dict(sources=sources(d),stream=ev.sha(ev.stream(d)),
                         shadow=ev.sha(prior/(stage+'.shadow.jsonl')))
    return hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()


def replay(app,prior,plan,identity):
    from . import suite
    saved=ev.load(prior/'suite.json')
    boundary(saved,plan)
    logs=app.P/'logs'
    require(prior==suite.recent(logs) and inventory(prior)==INPUTS,'смена исходных свидетельств')
    runs=ev.history(logs)
    expected=[logs/saved['steps'][k]['run'] for k in PREFIX]
    require(runs[-7:]==expected[1:] and suite.history(logs)==expected,
            'более поздний запуск или другая цепочка')
    require([d for _,d in ev.chain(logs,identity,BASE,'devfreq')]==expected,
            'не подтверждён полный префикс')
    require(ev.gate34.eligible34(logs,identity,'goff',BASE),'не подтверждена пара Probe и Display')
    folder=Path(tempfile.mkdtemp(dir=logs,prefix='replay-391-'))
    j=Journal(logs,plan,True,folder=folder)
    info=dict(previous=prior.name,previous_status='STOP',inputs_sha256=INPUTS,
              previous_review='Повторный анализ ACM с проверкой режима. Исходный STOP сохранён.',
              analysis=folder.name,next_stage='devfreq')
    j.data.update(source='offline-replay',repair=info)
    prefix=[]
    for stage,d in zip(PREFIX,expected):
        row=saved['steps'][stage]
        require((prior/stage).samefile(d),'подмена ссылки')
        proof=ev.verify(d,stage,identity,BASE,export=folder/('decoded-'+stage))
        regenerated=sorted((folder/('decoded-'+stage)).glob('*.json'))
        require(all(ev.load(f)==ev.load(d/f.name) for f in regenerated),'повторный JSON '+stage)
        proof['matching_json']=len(regenerated)
        if stage in ('probe','display'):
            proof['marks']=len(ev.load(d/'gpu-diagnostics.json')['marks'])
        actual=suite.sources(d)
        if stage!='display':
            require(row['sources']==actual and row['stream_sha256']==proof['stream_sha256']
                    and row['shadow_sha256']==ev.sha(prior/(stage+'.shadow.jsonl')),
                    'источник PASS изменился')
        shadow=folder/(stage+'.shadow.jsonl')
        with ev.stream(d).open('rb') as src,shadow.open('xb') as dst:
            sp.run([ev.TOOLS/'observe'],stdin=src,stdout=dst,check=True,timeout=30)
        with shadow.open() as f:
            batches=[json.loads(line) for line in f]
        require(all(not x['faults'] and not x['policy_alerts'] for x in batches if x.get('clock')=='batch')
                and [x['faults'] for x in batches if not x.get('clock')]==[['USB']],
                'проблема с повторным разбором Shadow')
        proof['repeated_batches']=sum(1 for x in batches if x.get('repeated'))
        j.attach(stage,d)
        j.rows[stage]['sources']=actual
        j.result(stage,dict(proof),shadow)
        prefix.append((stage,d,proof,shadow))
    require(inventory(prior)==INPUTS,'смена данных при проверке')
    j.data.update(status='REPLAY_VERIFIED',reason='Проверено 8 исходных сессий. Пять новых этапов не выполнялись.')
    j.render()
    dump(folder/'SHA256SUMS',''.join(ev.sha(p)+'  '+str(p.relative_to(folder))+'\n'
         for p in sorted(folder.rglob('*')) if p.is_file() and not p.is_symlink()))
    print('Повторный анализ ·',folder/'REPORT.html',flush=True)
    return prefix,info
