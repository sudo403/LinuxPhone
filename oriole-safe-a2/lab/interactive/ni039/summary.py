"""Private, incremental evidence index. Cached results never authorize boot."""
from html import escape
import json
import os
import re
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


def sample_log(rows,gap=1500000):
    """Per-zone °C/s and elapsed-time means in m°C. Never span lost data."""
    from collections import deque
    history=deque()
    for row in rows:
        t,values=row[:2]
        if history and history[-1]==(t,values):
            continue
        rate,means={},{}
        if history:
            prev,old=history[-1]
            if 0<t-prev<=gap and old.keys()==values.keys():
                rate={z:round((v-old[z])*1000/(t-prev),3) for z,v in values.items()}
            else:
                history.clear()
        history.append((t,values))
        while len(history)>1 and history[1][0]<=t-30000000:
            history.popleft()
        for sec in (5,30):
            start=t-sec*1000000
            if history[0][0]>start:
                continue
            sums=dict.fromkeys(values,0)
            end=t
            for stamp,temps in reversed(history):
                weight=end-max(start,stamp)
                for z,v in temps.items():
                    sums[z]+=v*weight
                if stamp<=start:
                    break
                end=stamp
            means[str(sec)]={z:round(v/(t-start)) for z,v in sums.items()}
        yield [*row,rate,means]


def thermal_detail(folder,rows):
    """Derived values only. Never infer through a gap or decide admission."""
    stats={}
    if rows:
        for z in rows[0][1]:
            rates=[(b[1][z]-a[1][z])*1000/(b[0]-a[0]) for a,b in zip(rows,rows[1:])
                   if 0<b[0]-a[0]<=1500000]
            tail=[r for r in rows if rows[-1][0]-r[0]<=30000000]
            covered=(tail[-1][0]-tail[0][0]>=28000000 and
                     all(0<b[0]-a[0]<=1500000 for a,b in zip(tail,tail[1:])))
            temps=[r[1][z] for r in tail]
            stats[z]=dict(peak_mC=max(r[1][z] for r in rows),
                          fastest_C_s=round(max(rates),2) if rates else None,
                          slowest_C_s=round(min(rates),2) if rates else None,
                          last30_range_mC=max(temps)-min(temps) if covered else None,
                          last30_delta_mC=temps[-1]-temps[0] if covered else None)
    states,gov={},{}
    counts=[]
    if (folder/'usb-summary.txt').is_file():
        with (folder/'usb-summary.txt').open(errors='replace') as f:
            for line in f:
                entry=re.search(r' THERMAL cooling_device\d+ type=(\S+) state=(\d+) us=',line)
                if entry:
                    states.setdefault(entry[1],set()).add(int(entry[2]))
                entry=re.search(r' THERMAL thermal_zone\d+ type=(\S+) governor=(\S+) us=',line)
                if entry:
                    gov.setdefault(entry[1],set()).add(entry[2])
                entry=re.search(r' THERMAL TMU us=(\d+) counts=((?:\d+ ){9}\d+)$',line)
                if entry:
                    counts.append([int(entry[1]),*map(int,entry[2].split())])
    return dict(zones=stats,cooling_states={k:sorted(v) for k,v in states.items()},
                governors={k:sorted(v) for k,v in gov.items()},
                tmu_last_us_actors_errors_irq_samples=counts[-1] if counts else None)


class Journal:
    def __init__(self,logs,plan,dry=False,*,folder=None):
        self.folder=folder or logs/time.strftime('ni052-suite-%Y%m%d-%H%M%S')
        if folder is None:
            self.folder.mkdir(mode=0o700)
        else:
            ev.require(dry and folder.parent==logs and not folder.is_symlink() and
                       not any(folder.iterdir()),'нужен новый каталог офлайн-проверки')
        self.data=dict(source='offline' if dry else 'physical-program',program=plan,
                       status='WAITING',steps={s:dict(status='SKIPPED' if dry else 'WAITING') for s in (['gpu'] if plan.get('desktop') else ev.ORDER)})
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

    def temperatures(self,stage,row,folder,samples,partial=False):
        from .daily import supplement
        thermal=thermal_detail(folder,samples)
        data={}
        end=supplement(folder,samples,thermal,data)
        row['termination']=end
        if end.get('initiator') or end['code'] in ('kernel','graphics'):
            self.data.update(status='STOP',validation_error=self.data.get('reason'),reason=end['description'])
            row.update(status='STOP',verdict='STOP',reason=end['description'])
        key='thermal_partial' if partial else 'thermal'
        row[key]=thermal
        target=row['unverified_partial'] if partial else row
        target['peaks_mC']={z:v['peak_mC'] for z,v in thermal['zones'].items()}
        if partial and end['code']!='unknown':
            row['category']=end['description']
        dump(self.folder/(stage+'.detail.json'),json.dumps(data))

    def result(self,stage,proof):
        s=self.rows[stage]
        samples=proof.pop('samples')
        s.update(proof,**{k:v for k,v in metrics(samples).items() if k!='peaks_mC'})
        if stage=='gpu':
            if 'run' in s:
                try:
                    self.temperatures(stage,s,self.folder.parent/s['run'],samples)
                except (OSError,ValueError):
                    s['thermal']='INCOMPLETE'
            s['manual']='Оценка владельцем тача, клавиатуры и интерфейса отдельно'
        dump(self.folder/(stage+'.samples.json'),json.dumps(list(sample_log(samples))))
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
                r['verdict']='INCOMPLETE'
                if (folder/'collector-failed').exists() or (folder/'report-error.txt').exists():
                    r['category']='diagnostics'
                elif 'защит' in reason or 'EMERGENCY_STOP' in reason:
                    r.update(category='safety event',verdict='STOP')
                elif 'возврат' in reason or 'Android changed' in reason:
                    r['category']='device state unverified'
                elif (folder/'stop.txt').exists():
                    r['category']='launch or OS failure'
                else:
                    r['category']='insufficient evidence'
            # Show recorded peaks for aborted runs, never promote partial data.
            if 'run' in r:
                try:
                    path=ev.stream(self.folder.parent/r['run'])
                    with path.open() as f:
                        for line in f:
                            event=json.loads(line)
                            if event['source']=='acm-rx':
                                r['unverified_acm']=json.loads(event['text'])
                    with path.open() as f:
                        rows=[[x['us'],x['zones'],x['telemetry']['MHz'],x['telemetry']['gpu_MHz'],x['linux']['cooling']]
                          for x in ev.records(f) if not x.get('loss') and not x['proxy'] and
                          all(type(z) is int for z in x['zones'].values())]
                    r['unverified_partial']=metrics(rows)
                    self.temperatures(stage,r,folder,rows,True)
                    r['last_guards']=ev.admissions(path)[-4:]
                    if r['last_guards'] and not r['last_guards'][-1]['denied']:
                        r['guard_note']='Последний допуск выдан. Время чтения metrics клиентом неизвестно.'
                    dump(self.folder/(stage+'.samples.json'),json.dumps(list(sample_log(rows))))
                    try:
                        frames,windows=ev.protocol392.read(path)
                        r['unverified_frames']=frames
                        r['closure_recorded']=[v[0] for v in frames]==['F04']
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
        self.event('STOP',self.data['reason'])
        self.render()

    def render(self):
        d=self.data
        dump(self.folder/'suite.json',json.dumps(d,ensure_ascii=False,indent=2)+'\n')
        try:
            self.optional_report(d)
        except Exception as exc:
            print("Диагностика HTML недоступна",type(exc).__name__)

    def optional_report(self,d):
        md=['# NI-05.2 · '+d['status']+' · '+d['source'],d.get('reason',''),
            'PASS означает проверку этапа. '+d['program'].get('limits','')+
            ' EM и аварийные IRQ требуют отдельного доказательства.']
        if d.get('repair'):
            md.append('Источник · '+d['repair']['previous']+' · '+d['repair']['previous_review'])
        blocks=[]
        plots={}
        fast={}
        for k,r in self.rows.items():
            title=r['status']+' · '+('Phosh · RAM' if d['program'].get('desktop') else ev.PLAN[k][1])
            if k=='gpu' and 'run' in r:
                net=r.get('network') or {}
                signals=net.get('hardware52',{})
                if signals:
                    def flag(value):
                        return 'да' if value is True else 'нет' if value is False else 'нет данных'
                    audio=signals.get('audio',{})
                    wlan=signals.get('wlan',{})
                    panel=signals.get('sensors',{})
                    fields=[('PipeWire Pulse',audio.get('pipewire_pulse')),('WirePlumber',audio.get('wireplumber')),
                            ('USB через SSH выбран',audio.get('relay_default')),
                            ('UPower видит батарею',panel.get('battery_exported'))]
                    if d['program'].get('profile')=='connectivity':
                        ctrl=signals.get('bluetooth',{})
                        def bit(name):
                            value=ctrl.get(name)
                            return bool(value) if type(value) is int and value>=0 else None
                        fields=[('UART16',bit('uart16_bound')),('HCI через UART16',bit('hci_uart16')),
                                ('BlueZ Adapter1',bit('adapter')),('rfkill hardware',bit('hard_blocked')),
                                ('исходный маршрут USB',net.get('initial_usb_verified')),
                                ('Wi-Fi · отдельный маршрут, HTTPS, APK и IRQ',wlan.get('ok')),
                                ('BlueZ',audio.get('bluez_active')),('Bluetooth включён',audio.get('bt_powered')),
                                ('A2DP выбран',audio.get('a2dp_default'))]+fields
                    status=' · '.join(key+' — '+flag(value) for key,value in fields)
                    md.extend(['','Последняя проба оборудования',status])
                    blocks.append('<h2>Последняя проба оборудования</h2><p>'+escape(status)+'</p>'
                                  '<p>PASS этапа не доказывает слышимость звука или работу радиоканала.</p>')
                thermal=r.get('thermal') or r.get('thermal_partial')
                if isinstance(thermal,dict):
                    def degrees(mc):
                        return '—' if mc is None else f'{mc/1000:.2f}'
                    cause = thermal.get('termination',{}).get('description','нет данных')
                    for driver in thermal.get('termination',{}).get('kernel',{}).get('driver_errors',[])[:12]:
                        blocks.append('<p>Отдельная ошибка инициализации · '+escape(driver['message'])+'</p>')
                    if thermal.get('termination',{}).get('initiator'):
                        blocks.append(f'<p>Проверка непрерывности отдельно от причины. Разрывов heartbeat более 1,5 с · {len(thermal["heartbeat_gaps_us"])}. '
                                      f'Отметок потери USB · {thermal["usb_losses"]}. '
                                      f'Признак Android · {escape(", ".join(thermal["bootreason_hints"]) or "нет")}. '
                                      'Конечный механизм сброса неизвестен. Разовые показания ядра учитываются только в пике.</p>')
                    blocks.append(f'<h2>{escape(cause)}</h2><p>Получено сообщений IRQ · {thermal.get("irq_observed",0)}</p>'
                                  '<table><caption>Температуры в °C. Окна показывают наибольшее среднее.</caption>'
                                  '<tr><th>Зона</th><th>Пик</th><th>Средняя</th><th>5 с</th><th>30 с</th>'
                                  '<th>Порог</th><th>Время ≥ порога, с</th><th>Разрывы</th></tr>')
                    for zone,info in thermal['zones'].items():
                        fields=('peak_mC','mean_mC','max_mean5_mC','max_mean30_mC','threshold_mC')
                        cells=''.join(f'<td>{degrees(info.get(field))}</td>' for field in fields)
                        blocks.append(f'<tr><th>{escape(zone)}</th>{cells}<td>{info.get("at_or_above_s","—")}</td>'
                                      f'<td>{info.get("gap_count","—")}</td></tr>')
                        delta=info.get('last30_delta_mC')
                        note='нет непрерывных 30 с' if delta is None else f"за последние ≈30 с {delta/1000:+.1f} °C, размах {info['last30_range_mC']/1000:.1f} °C"
                        md.append(f"{zone} · пик {info['peak_mC']/1000:.1f} °C · {note}")
                        if info.get("mean_mC") is not None:
                            md.append(f"Средняя {info['mean_mC']/1000:.2f} °C · ≥ {info['threshold_mC']/1000:g} °C за {info['at_or_above_s']} с · пропуски {info['gap_count']}")
                    blocks.append('</table><p>Время оценено только по непрерывным интервалам. Разрыв сбрасывает окно.</p>')
                    for b in thermal.get('cpu_bursts',[]):
                        blocks.append(f'<p>CPU · {b["us"]/1e6:.3f} с · {escape(b["exe"])} '
                                      f'PID {b["pid"]} · {b["cpu_pct"]}% одного ядра · RSS {b["rssKiB"]} КиБ</p>')
                    for cpu,freq in thermal.get('cpu_kHz',{}).items():
                        ceilings=' / '.join(str(x/1000) for x in freq['ceilings'])
                        if ceilings:
                            blocks.append(f'<p>CPU{cpu} · пик текущей частоты {freq["current_peak"]/1000:g} МГц'
                                          f' · наблюдавшиеся потолки {ceilings} МГц</p>')
                    for device,states in thermal.get('cooling_states',{}).items():
                        blocks.append(f'<p>{escape(device)} · состояния охлаждения {states}</p>')
            details=json.dumps({a:b for a,b in r.items() if a not in ('snapshots','status')},ensure_ascii=False,indent=2)
            md+=['## '+title,'    '+details.replace('\n','\n    ')]
            link=''
            if 'run' in r:
                link=f'<a href="{k}/session-report.html">ACM и графики</a>'
                if d['source']=='offline-replay':
                    link=f'<a href="decoded-{k}/session-report.html">Пересобранный отчёт</a>'
            blocks.append(f'<details><summary>{escape(title)}</summary>{link}<pre>{escape(details)}</pre></details>')
            file=self.folder/(k+'.samples.json')
            if file.exists():
                plots[k]=ev.load(file)
                detail=self.folder/(k+'.detail.json')
                if detail.is_file():
                    fast[k]=ev.load(detail)['temperature_us_mC_mean5_mean30']
                    blocks.append(f'<a href="{k}.detail.json">Измерения, IRQ и частоты CPU в кГц</a>')
        dump(self.folder/'REPORT.md','\n\n'.join(md)+'\n')
        header='<meta charset=utf-8><title>NI-05.2</title><style>body{font:16px system-ui;background:#102338;color:#def;max-width:970px;margin:2em auto}a{color:#6ee}details,select{padding:10px}summary{cursor:pointer}pre{overflow:auto}canvas{width:100%}td,th{padding:.4em;text-align:right;border-bottom:1px solid #365267}</style>'
        page=header+'<h1>'+escape(md[0])+'</h1><p>'+escape(md[1]+' '+md[2])+'</p>'
        if d.get('repair'):
            page+='<p>'+escape(md[3])+'</p>'
        page+='<select id="stage"></select> <select id="field"></select> <output id="value"></output><canvas width="940" height="230"></canvas>'
        page+=''.join(blocks)+'<a href="suite.json">JSON · IRQ, топология и SHA256</a>'
        page+='<script>const fast='+json.dumps(fast)+',data='+json.dumps(plots).replace('<','\\u003c')+SCRIPT
        dump(self.folder/'REPORT.html',page)


SCRIPT=""";
const c=document.querySelector('canvas'),ctx=c.getContext('2d'),o=document.querySelector('output');
for(let k in data)stage.add(new Option(k,k));
for(let k of ['big','mid','little','bat','g3d','tpu','isp','CPU0','CPU1','CPU2','CPU3','CPU4','CPU5','CPU6','CPU7','GPU','cooling'])field.add(new Option(k,k));
for(let z of ['big','mid','little','bat','g3d','tpu','isp'])
 for(let s of [5,30])field.add(new Option(z+' · средняя '+s+' c',s+'_'+z));
let pts=[];
function draw(){
 let rows=data[stage.value]||[],k=field.value;
 ctx.clearRect(0,0,c.width,c.height);o.value='';pts=[];
 if(!rows.length)return;
 let span=Math.max(1,rows.at(-1)[0]-rows[0][0]);
 for(let [t,z,cpu,gpu,s,rate,means] of rows){
  let [sec,zone]=k.split("_");
  let v=zone?means?.[sec]?.[zone]/1000:k=='cooling'?s:k=='GPU'?gpu:k.startsWith('CPU')?cpu[+k[3]]:z[k]/1000;
  if(Number.isFinite(v))pts.push([(t-rows[0][0])/span*902+15,v,(t-rows[0][0])/1e6,rate,means]);
 }
 // Use every distinct sensor time. No averaging over graph pixels.
 let [window,name]=k.split('_'), source=fast[stage.value]?.[name||k];
 if(source?.length){
   let i=name?(window=='5'?2:3):1, start=source[0][0], width=Math.max(1,source.at(-1)[0]-start);
   pts=source.filter(p=>Number.isFinite(p[i])).map(p=>[(p[0]-start)/width*902+15,p[i]/1000,(p[0]-start)/1e6,{},{}]);
 }
 let peak=pts.reduce((m,p)=>Math.max(m,p[1]),1);
 ctx.fillStyle='#77f0d0';ctx.fillText('max '+peak,10,12);
 for(let [x,v] of pts)ctx.fillRect(x,210-v/peak*185,3,3)
}
c.onmousemove=e=>{let p=pts.slice().sort((a,b)=>Math.abs(a[0]-e.offsetX*c.width/c.clientWidth)-Math.abs(b[0]-e.offsetX*c.width/c.clientWidth))[0];if(p)o.value=p[2].toFixed(3)+' s · '+p[1]+(field.value=='cooling'?'':/^(CPU|GPU)/.test(field.value)?' MHz':' °C')};
stage.onchange=field.onchange=draw;draw()</script>"""
