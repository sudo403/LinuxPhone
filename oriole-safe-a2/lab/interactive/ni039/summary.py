"""Private, incremental evidence index. Cached results never authorize boot."""
from collections import Counter
from html import escape
import json
import os
from pathlib import Path
import time
from . import evidence as ev


def dump(path,text):
    tmp=path.with_suffix(path.suffix+'.new')
    with tmp.open('w') as out:
        out.write(text)
        out.flush()
        os.fsync(out.fileno())
    os.replace(tmp,path)
    d=os.open(path.parent,os.O_DIRECTORY)
    try:
        os.fsync(d)
    finally:
        os.close(d)


def metrics(samples):
    if not samples:
        return {}
    return dict(peaks_mC={k:max(row[1][k] for row in samples) for k in samples[0][1]},
                cpu_peak_MHz=[max((s[2][i] for s in samples if s[2][i]!=None),default=None)
                              for i in (0,4,6)],
                gpu_peak_MHz=max((s[3] for s in samples if s[3]!=None),default=None),
                cooling=sorted({s[4] for s in samples if s[4]!=None}))


class Journal:
    def __init__(self,logs,plan,dry=False,*,folder=None):
        self.folder=folder or logs/time.strftime('hardware-suite-%Y%m%d-%H%M%S')
        if folder is None:
            self.folder.mkdir(mode=0o700)
        else:
            ev.require(dry and folder.parent==logs and not folder.is_symlink() and
                       not any(folder.iterdir()),'нужен новый каталог офлайн-проверки')
        self.data=dict(source='offline' if dry else 'physical-program',program=plan,
                       status='WAITING',steps={s:dict(status='SKIPPED' if dry else 'WAITING') for s in ev.ORDER})
        self.rows=self.data['steps']
        if dry:
            (self.folder/'offline').touch()
        self.render()

    def event(self,status,detail):
        print(status,'·',detail,flush=True)
        with (self.folder/'events.jsonl').open('a') as f:
            print(json.dumps(dict(time_ns=time.time_ns(),mono_ns=time.monotonic_ns(),
                                  status=status,detail=detail),ensure_ascii=False),file=f)
            f.flush()
            os.fsync(f.fileno())

    def attach(self,stage,run):
        (self.folder/stage).symlink_to(Path('..')/run.name,target_is_directory=True)
        self.rows[stage]['run']=run.name
        self.event('RUNNING',stage+' · '+str(run))
        self.render()

    def result(self,stage,proof,shadow):
        s=self.rows[stage]
        samples=proof.pop('samples')
        s.update(proof,**{k:v for k,v in metrics(samples).items() if k!='peaks_mC'})
        s.update(shadow_sha256=ev.sha(shadow))
        counts=Counter()
        decisions={}
        with shadow.open() as f:
            for line in f:
                row=json.loads(line)
                counts[row['action']]+=1
                if row.get('clock')=='batch':
                    decisions.setdefault(row['us'],[row['action'],(row.get('nura') or {}).get('level')])
        ev.require(bool(counts) and all(r[0] in decisions for r in samples),'неполный поток Shadow')
        samples=[r+decisions[r[0]] for r in samples]
        s['shadow']=dict(counts)
        if stage in ('goff','gpu'):
            s['manual']='Оценка владельцем тача, клавиатуры и интерфейса отдельно'
        dump(self.folder/(stage+'.samples.json'),json.dumps(samples))
        s['status']='PASS'
        self.event('PASS',stage+' · проверены ACM, CPUFreq и Android')
        self.render()

    def stop(self,stage,reason):
        self.data.update(status='STOP',reason=reason)
        if stage and self.rows[stage]['status']!='PASS':
            r=self.rows[stage]
            r.update(status='STOP',reason=reason)
            if 'run' in r:
                folder=self.folder.parent/r['run']
                r['android']='проверено launcher' if (folder/'result.txt').is_file() else 'INCOMPLETE'
                r['verdict']='FAIL' if (folder/'stop.txt').exists() or 'защит' in reason else 'INCOMPLETE'
            # Show recorded peaks for aborted runs, never promote partial data.
            if 'run' in r:
                try:
                    path=ev.stream(self.folder.parent/r['run'])
                    with path.open() as f:
                        for line in f:
                            event=json.loads(line)
                            if event['source']=='acm-rx':
                                r['unverified_acm']=json.loads(event['text'])
                    rows=[[x['us'],x['zones'],x['telemetry']['MHz'],x['telemetry']['gpu_MHz'],x['linux']['cooling']]
                          for x in ev.records(path.open()) if not x.get('loss') and not x['proxy'] and
                          all(type(z) is int for z in x['zones'].values())]
                    r['unverified_partial']=metrics(rows)
                    r['last_guards']=ev.admissions(path)[-4:]
                    if r['last_guards'] and not r['last_guards'][-1]['denied']:
                        r['guard_note']='Последний допуск выдан. Время чтения metrics клиентом неизвестно.'
                    dump(self.folder/(stage+'.samples.json'),json.dumps(rows))
                    if stage!='power361':
                        try:
                            frames,windows=ev.protocol392.read(path)
                            r['unverified_frames']=frames
                            r['closure_recorded']=[v[0] for v in frames]==['F392','ACK392','R392']
                        except Exception as exc:
                            r['closure_error']=str(exc)[:200]
                            raise
                    if stage=='devfreq':
                        snapshots,scenes,_=ev.extra(path)
                        marks=ev.load(folder/'gpu-diagnostics.json')['marks']
                        r['unverified_windows']=ev.protocol392.analyze(windows,scenes[0],
                            {v*1000 for v in snapshots[0]['opp_khz']['g3d']},marks[0]['mono_us'])
                except Exception:
                    r['partial']='INCOMPLETE'
        for row in self.rows.values():
            if row['status']=='WAITING':
                row['status']='BLOCKED'
        self.event('STOP',reason)
        self.render()

    def render(self):
        d=self.data
        dump(self.folder/'suite.json',json.dumps(d,ensure_ascii=False,indent=2)+'\n')
        md=['# NI-03.9.2 · '+d['status']+' · '+d['source'],d.get('reason',''),
            'PASS означает проверку этапа. Разрешения на смену политики нет. Shadow — анализ, EM и аварийные IRQ требуют отдельного доказательства.']
        if d.get('repair'):
            md.append('Источник · '+d['repair']['previous']+' · '+d['repair']['previous_review'])
        blocks=[]
        plots={}
        for k,r in self.rows.items():
            title=r['status']+' · '+ev.PLAN[k][1]
            details=json.dumps({a:b for a,b in r.items() if a not in ('snapshots','status')},ensure_ascii=False,indent=2)
            md+=['## '+title,'    '+details.replace('\n','\n    ')]
            link=''
            if 'run' in r:
                link=f'<a href="{k}/session-report.html">ACM и графики</a> · <a href="{k}.shadow.jsonl">Shadow</a>'
                if d['source']=='offline-replay':
                    link+=f' · <a href="decoded-{k}/session-report.html">Пересобранный отчёт</a>'
            blocks.append(f'<details><summary>{escape(title)}</summary>{link}<pre>{escape(details)}</pre></details>')
            file=self.folder/(k+'.samples.json')
            if file.exists():
                plots[k]=ev.load(file)
        dump(self.folder/'REPORT.md','\n\n'.join(md)+'\n')
        header='<meta charset=utf-8><title>NI-03.9.2</title><style>body{font:16px system-ui;background:#102338;color:#def;max-width:970px;margin:2em auto}a{color:#6ee}details,select{padding:10px}summary{cursor:pointer}pre{overflow:auto}canvas{width:100%}</style>'
        page=header+'<h1>'+escape(md[0])+'</h1><p>'+escape(md[1]+' '+md[2])+'</p>'
        if d.get('repair'):
            page+='<p>'+escape(md[3])+'</p>'
        page+='<select id="stage"></select> <select id="field"></select> <output id="value"></output><canvas width="940" height="230"></canvas>'
        page+=''.join(blocks)+'<a href="suite.json">JSON · IRQ, топология и SHA256</a>'
        page+='<script>const data='+json.dumps(plots).replace('<','\\u003c')+SCRIPT
        dump(self.folder/'REPORT.html',page)


SCRIPT=""";
const c=document.querySelector('canvas'),ctx=c.getContext('2d'),o=document.querySelector('output');
for(let k in data)stage.add(new Option(k,k));
for(let k of ['big','mid','little','bat','g3d','tpu','isp','CPU0','CPU4','CPU6','GPU','cooling'])field.add(new Option(k,k));
let pts=[];
function draw(){
 let rows=data[stage.value]||[],k=field.value;
 ctx.clearRect(0,0,c.width,c.height);o.value='';pts=[];
 if(!rows.length)return;
 let span=Math.max(1,rows.at(-1)[0]-rows[0][0]);
 for(let [t,z,cpu,gpu,s,decision,nura] of rows){
  let v=k=='cooling'?s:k=='GPU'?gpu:k.startsWith('CPU')?cpu[+k[3]]:z[k]/1000;
  if(Number.isFinite(v))pts.push([(t-rows[0][0])/span*902+15,v,(t-rows[0][0])/1e6,decision,nura]);
 }
 let peak=pts.reduce((m,p)=>Math.max(m,p[1]),1);
 ctx.fillStyle='#77f0d0';ctx.fillText('max '+peak,10,12);
 for(let [x,v] of pts)ctx.fillRect(x,210-v/peak*185,3,3)
}
c.onmousemove=e=>{let p=pts.slice().sort((a,b)=>Math.abs(a[0]-e.offsetX*c.width/c.clientWidth)-Math.abs(b[0]-e.offsetX*c.width/c.clientWidth))[0];if(p)o.value=p[2].toFixed(3)+' s · '+p[1]+(field.value=='cooling'?'':/^(CPU|GPU)/.test(field.value)?' MHz':' °C')+' · Nura '+(p[4]??'—')+' · Shadow '+(p[3]??'—')};
stage.onchange=field.onchange=draw;draw()</script>"""
