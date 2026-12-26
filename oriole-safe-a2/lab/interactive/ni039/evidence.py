"""Physical evidence. Never accept a summary in lieu of the original ACM stream."""
import base64
import hashlib
import json
import os
import sys
import tempfile
import zlib
from pathlib import Path
from . import protocol392
from safe.installer import require, BUILD, BL, RADIO
from safe.ram_preflight import VBMETA, unique, review, SLOTS, slot_errors
from lab.interactive import report, gate34, stability351

TOOLS=Path(__file__).resolve().parents[4]/'research/ni038'
sys.path.insert(0,str(TOOLS))
from topology import runtime
from telemetry import records

PREV='b1f0beed33454dec9a4939c0141fa47724b3bbac'
OLD_BUILD='e31c5095141f23557d0abb1e0d2fdcb3d1e3302da60bdc966b4a7912a04166ea'
# Each name is an independent physical session. E and F reuse the respective
# GPU scene and owner-driven offline interaction, H is checked after every boot.
PLAN={
 'power361':('power','NI-03.6.1 Power Probe'),
 'power':('power','NI-03.9.2 Power Probe'),
 'thermA':('power','A · покой'),
 'thermB':('power','B · датчики и свежесть'),
 'thermC':('power','C · привязки и IRQ'),
 'thermD':('power','D · CPUFreq и QoS'),
 'probe':('probe','GPU Probe'),
 'display':('display','GPU Display Probe'),
 'devfreq':('probe','E · GPU Devfreq + GLES'),
 'goff':('goff','F · Native Desktop Offline'),
 'thermG':('power','G · восстановление и контроль Android'),
 'netprobe':('gpu','USB Network Probe'),
 'gpu':('gpu','Native Desktop Online')}
ORDER=list(PLAN)


def load(path):
    require(path.is_file() and not path.is_symlink(),'нет оригинала '+path.name)
    return json.loads(path.read_text(),object_pairs_hook=unique)


def sha(path):
    require(path.is_file() and not path.is_symlink(),'файл '+path.name)
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def require_android(android,identity):
    expected=dict(id=identity,product='oriole',slot='a',verified='orange',vbstate='unlocked',
                  virtual_ab='true',dynamic='true',dtbo_idx='0',locked=False,bootloader=BL,
                  radio=RADIO,vbmeta_digest=VBMETA,build=BUILD,boot_completed='1')
    for key,value in expected.items():
        require(android.get(key)==value,'Android A2 / '+key)
    require(android.get('ota') in (None,'idle'),'OTA')


def stream(d):
    paths=list(d.glob('*/events.jsonl'))
    require(len(paths)==1 and not paths[0].is_symlink() and not paths[0].parent.is_symlink(),
            'требуется единственный исходный поток ACM')
    return paths[0]


def receipt(path):
    # Preserve write chronology separately from tty receive time. A clean
    # queue drain is diagnostic evidence only, never a substitute for L351.
    last=size=lag=0
    stats=None
    for line in path:
        obj=json.loads(line,object_pairs_hook=unique)
        if obj['source']=='phone':
            rx=obj.get('acm_rx_ns')
            require(stats is None and type(rx) is int and 0<rx<=obj['monotonic_ns']
                    and rx>=last,'хронология приёма ACM')
            lag=max(lag,obj['monotonic_ns']-rx)
            last=rx
            size+=len(base64.b64decode(obj['raw'],validate=True) if 'raw' in obj else obj['text'].encode())
        elif obj['source']=='acm-rx':
            require(stats is None,'повтор итога ACM')
            stats=json.loads(obj['text'],object_pairs_hook=unique)
            require(stats['end']=='tty EOF' and stats['bytes']==size>0 and stats['last_ns']==last
                    and last<=stats['end_ns']<=obj['monotonic_ns'],'потеря данных ACM')
    require(stats is not None,'нет итога приёма ACM')
    require(lag<=1500000000,'устаревшая очередь ACM')
    return dict(stats,lag_ns=lag,silence_ns=stats['end_ns']-last)


def extra(path):
    meta,scenes,intents,wire,decoded={},set(),set(),[],[]
    previous=-1
    tail=''
    closed=False
    connected=0
    with path.open() as f:
        for line in f:
            e=json.loads(line,object_pairs_hook=unique)
            require(line.endswith('\n') and e['monotonic_ns']>=previous and not closed,'хронология журнала')
            previous=e['monotonic_ns']
            if e['source']=='event':
                if e['text'].startswith('connected '):
                    connected+=1
                    tail=''
                require(not e['text'].startswith(('acm-incomplete','boot-id-changed','heartbeat-missing','silent-20s','kernel stream lost')), 'обрыв ACM')
                closed=e['text']=='session-stop'
            if e['source']=='ni039':
                decoded.append(e['text'])
            if e['source']!='phone':
                continue
            chunk=base64.b64decode(e['raw'],validate=True).decode(errors='replace') if 'raw' in e else e['text']
            lines=(tail+chunk).split('\n')
            tail=lines.pop()[-4096:]
            for raw in lines:
                if raw.startswith('N39 '):
                    wire.append(raw.rstrip('\r'))
    require(closed and connected==1 and wire==decoded,'потеря ACM / незакрытый журнал / N39')
    for row in wire:
        _,kind,*data=row.split()
        if kind=='meta':
            index=int(data[0])
            dec=zlib.decompressobj()
            buf=dec.decompress(base64.b64decode(data[1],validate=True),32768)
            require(dec.eof and not dec.unused_data and index not in meta,'повреждение снимка')
            meta[index]=json.loads(buf,object_pairs_hook=unique)
            require(meta[index].get('index')==index,'индекс N39')
        elif kind=='scene':
            scenes.add(tuple(map(int,data)))
        elif kind=='intent':
            intents.add(int(data[0]))
        else:
            raise ValueError('unknown N39')
    return [meta[k] for k in sorted(meta)],sorted(scenes),sorted(intents)


def series(path):
    result=[]
    seen=False
    last_publication=-1
    with path.open() as f:
        for frame in records(f):
            if 'loss' in frame:
                require(frame['loss']=='USB','потеря или разрыв телеметрии')
                continue
            if frame['proxy']:
                require(not seen,'потеря метки датчиков')
                continue
            seen=True
            t=frame['us']
            require(frame['now_us']>last_publication,'повтор или откат часов публикации')
            last_publication=frame['now_us']
            require(0<t and 0<=frame['now_us']-t<=1500000,'просроченный пакет')
            z=frame['zones']
            require(all(type(v) is int and (-40000<=v<42000 if k=='bat' else 0<=v<70000)
                        for k,v in z.items()),'недостоверный датчик или тепловая защита')
            m=frame['telemetry']
            require(frame['limited']==0 and m['reason'] in (0,1) and m['available_kB']>=65536 and
                    15<m['battery']<=100,'защита / память / заряд')
            if result:
                require(0<=t-result[-1][0]<=1500000,'пропуск датчика')
                if result[-1][0]==t:
                    require(result[-1][1]==z,'разные данные одной метки')
                    continue
            result.append([t,z,m['MHz'],m['gpu_MHz'],frame['linux']['cooling']])
    require(len(result)>=2,'нет ряда после handoff')
    return result


def baseline(d,identity):
    data={k:load(d/(k+'.json')) for k in ('stock','android','before','now','baseline')}
    b=data['baseline']
    require(b.get('id')==identity and b.get('locked') is True and b.get('product')=='oriole'
            and not slot_errors(b) and data['stock']['dtbo_idx']=='0'
            and not review(dict(data,id=identity,backup='verified',usb='qualified',recovery='verified'),'ram')
            and data['now']['max_download']>=67108864 and
            all(data['now'][k]==b[k] for k in (*SLOTS,'max_download')),'baseline / слот / board / RAM')
    for k in ('android','after'):
        require(load(d/(k+'-details.json'))['ro.build.fingerprint']==load(d/(k+'.json'))['fingerprint'],
                'fingerprint '+k)


def check_mode(stage,cfg,snapshots,scenes):
    # stage comes from the ordered program, not from ni03.json.
    require(stage in PLAN and cfg.get('mode')==PLAN[stage][0],'режим вне плана')
    if stage=='power361':
        require(not snapshots and not scenes and cfg.get('wire39') in (None,'power'),'N39 в старой пробе')
        return
    require(cfg.get('wire39')==stage and snapshots and len(snapshots)<=3 and
            all(r['wire']==stage and type(r['index']) is int and r['index']==i and
                0<r['start_us']<=r['us'] and (i==0 or snapshots[i-1]['us']<r['start_us'])
                for i,r in enumerate(snapshots)),'нет привязанных снимков N39')
    require(len(scenes)==int(stage=='devfreq'),'сцена не соответствует этапу')


def ota_status(d):
    states=[]
    for name in ('android','after'):
        extra=load(d/(name+'-details.json'))
        state=extra['update_engine']
        require(state in (None,'UPDATE_STATUS_IDLE'),'активное или неоднозначное OTA')
        record=load(d/(name+'.json'))['ota']
        require(record==('idle' if name=='android' or state else None),'противоречивый статус OTA')
        states.append(state or 'UNKNOWN')
    return states


def scene_evidence(scene,snapshots,samples,marks,flight):
    # scene39 brackets 60 glFinish calls. Its frequency fields are endpoints,
    # not extrema. Only the counter can reveal transitions between them.
    a,b,j0,j1,u0,u1,n,start,end,hz0,hz1=scene
    opp={v*1000 for v in snapshots[0]['opp_khz']['g3d']}
    require(n==60 and 0<a<b and 0<b-a<=3100000 and j1>j0>=0 and u1>u0>=0 and
            end>=start>=0 and hz0 in opp and hz1 in opp and
            samples[0][0]<=a and b<=samples[-1][0] and b<=marks[0]['mono_us'],
            'неполное окно GLES / Devfreq')
    # Flight stamps are worker iteration timestamps, not per-frame GPU clocks.
    inside={}
    for row in flight:
        t,hz=row[0],row[8]
        if a<t<b:
            require(hz in opp and inside.setdefault(t,hz)==hz,'конфликт частот N32 flight')
    require(inside,'нет прямого чтения cur_freq в окне GLES')
    return dict(flight_us_hz=sorted(inside.items()),window_us=[a,b],frames=n,jobs_delta=j1-j0,busy_delta_ns=u1-u0,
                transitions_delta=end-start,endpoint_hz=[hz0,hz1],
                sensor_batches=[dict(us=r[0],cached_MHz=r[3]) for r in samples if a<=r[0]<=b])


def verify(d,stage,identity,revision,*,export=None):
    mode=PLAN[stage][0]
    prev=stage=='power361'
    release='NI-03.6.1' if prev else 'NI-03.9.2'
    cfg=load(d/'ni03.json')
    require(not d.is_symlink() and cfg['transport']=='physical-usb' and cfg['release']==release
            and cfg['mode']==mode and cfg['revision']==(PREV if prev else revision)
            and cfg['build']==(OLD_BUILD if prev else gate34.build34())
            and (prev or cfg['wire39']==stage),'чужая сборка, режим или транспорт')
    require(not (d/'attempt').is_symlink() and (d/'attempt').read_text().strip()==release and
            not os.path.lexists(d/'stop.txt') and not (d/'result.txt').is_symlink() and
            (d/'result.txt').read_text().strip(),'нет подтверждения возврата Android')
    before,after=[load(d/(k+'.json')) for k in ('android','after')]
    for row in (before,after):
        require_android(row,identity)
    require(load(d/'baseline.json')['id']==identity and
            all(before.get(k)==after.get(k) for k in before.keys()|after.keys() if k not in ('ota','battery')),
            'смена baseline')
    baseline(d,identity)
    path=stream(d)
    snapshots,scenes,intents=extra(path)
    capture=None
    if 'acm_reader' in cfg:
        require(type(cfg['acm_reader']) is int and cfg['acm_reader']==1,'вариант приёмника ACM')
        with path.open() as f:
            capture=receipt(f)
    check_mode(stage,cfg,snapshots,scenes)
    ota=ota_status(d)
    # Rebuild reports independently and compare the evidence used for admission.
    with tempfile.TemporaryDirectory() as tmp:
        import contextlib
        with open(os.devnull,'w') as sink, contextlib.redirect_stdout(sink):
            report.one(path,Path(tmp),expected=cfg)
        keys=['cpufreq-operations','lifecycle','performance','power-report','display-report',
              'graphics-report','touch-report','session-status']
        if mode!='power':
            keys+=['gpu-diagnostics']
        for k in keys:
            require(load(d/(k+'.json'))==load(Path(tmp)/(k+'.json')),'расхождение '+k)
        if export is not None:
            import shutil
            shutil.copytree(tmp,export)
    status=load(d/'session-status.json')
    require(status['android_verified'] and gate34.thermal_ok(load(d/'display-report.json')),
            'тепловая защита, потеря телеметрии или возврат')
    samples=series(path)
    guard=[] if prev else admissions(path)
    require(prev or (guard and any(not row['denied'] for row in guard)), 'нет подтверждения G391')
    perf=load(d/'performance.json')
    policies,life=stability351.wire_records(path)
    require(policies and all(p['diagnostic_version']=='NI-03.6' and not p.get('timing_error') and
            not p.get('error') and not p.get('wire_conflict') and p['actual_governor']==2 and
            0<=p['mono_us']-p['sensor_us']<=1500000 and
            p['transition_state'] in ('PENDING','CONFIRMED','EXTERNAL_LIMIT') and
            0<=p['transition_age_us']<=1000000 for p in policies),'CPUFreq / X036')
    for policy in (0,4,6):
        rows=[p for p in policies if p['policy_id']==policy]
        require(rows and not rows[-1]['pending_max'] and
                all(0<b['mono_us']-a['mono_us']<=2000000 for a,b in zip(rows,rows[1:])),
                'нет непрерывного подтверждения policy'+str(policy))
    checks=stability351.power_result(policies,life,perf,True,True,True)
    exempt={'OBSERVATION_UNDER_15_SECONDS'}
    failures=sorted({r['reason'] for r in checks['rejections']}-exempt)
    if failures:
        detail=' / '.join(failures)
        if 'BAD_FINAL_RETURN' in failures:
            detail=('Supervisor L351 · некорректное завершение' if any(r.get('return_reason') for r in life)
                    else 'Supervisor L351 · нет финального подтверждения')+' · '+detail
        if capture:
            detail+=f" · до EOF {capture['silence_ns']/1e9:.3f} с, очередь {capture['lag_ns']/1e6:.1f} мс"
        require(False,detail)
    require(not any(r.get('return_reason',0) not in (0,1) for r in life),'аварийный supervisor')
    require(not any(r.get('fault') or r.get('lost') or r.get('invalid') or r.get('errors')
                    for r in perf if r['kind'] in ('boot','thermal')),'ошибка GPU / thermal')
    closing=None
    if not prev:
        require(capture,'нет приёмника ACM')
        closing,windows=protocol392.confirm(path,policies,life,stage=='devfreq')
    if mode=='power':
        require(stability351.verified_power(d,identity,release),'X036 Power Probe INCOMPLETE')
    else:
        require(status['gpu_status']==0 and status['gpu_state']=='PASS' and gate34.accepted34(load(d/'gpu-diagnostics.json'),perf,mode=='display'),
                'GPU / G78 / G33 не подтверждены')
        if mode in ('goff','gpu'):
            require(report.composition342(perf)['correlated'],'нет подтверждения Panfrost')
            if stage!='netprobe':
                require(len(intents)==1 and samples[0][0]<=intents[0]<=samples[-1][0]+1500000,
                        'нет ручного возврата')
                require(any((x.get('events') or 0)>0 and (x.get('contacts') or 0)>0 for x in load(d/'touch-report.json')),'нет физических касаний')
        if stage=='netprobe' or mode in ('probe','display'):
            require(any(r.get('return_reason')==1 for r in life),'нештатная перезагрузка')
    findings=[]
    if snapshots:
        findings=runtime(snapshots[-1],snapshots[0] if len(snapshots)>1 else None)['faults']
    if stage.startswith('therm'):
        require(len(snapshots)==3 and samples[-1][0]-samples[0][0]>=15000000,'короткая проба')
        if stage in ('thermC','thermD','thermG'):
            # Passive qualification only. Never infer power control from this.
            for r in snapshots[1:]:
                problems=runtime(r,snapshots[0])['faults']
                hard=[s for s in problems if s.startswith(('sensor:','policy:','binding:','cooling:',
                      'unbound:','duplicate:','CPUFreq:','GPU Devfreq','IRQ lines','IRQ reset'))]
                require(not hard,'топология '+str(hard))
        if stage=='thermG':
            require(max(samples[-1][1][k] for k in ('big','mid','little','g3d'))<55000
                    and samples[-1][1]['bat']<40000,'нет восстановления')
    scaling=window=None
    if stage=='devfreq':
        with path.open() as f:
            flight=[r for x in records(f) if 'loss' not in x for r in x['telemetry'].get('flight',[])]
        window=scene_evidence(scenes[0],snapshots,samples,load(d/'gpu-diagnostics.json')['marks'],flight)
        adaptive=protocol392.analyze(windows,scenes[0],{v*1000 for v in snapshots[0]['opp_khz']['g3d']},
                                     load(d/'gpu-diagnostics.json')['marks'][0]['mono_us'])
        window['adaptive']=adaptive
        require(adaptive['active_upshift'],'INCOMPLETE · G78 и G33 подтверждены, нет активного повышения OPP · '+adaptive['demand'])
        scaling='активное повышение cur_freq и trans_stat в одном окне GLES'
    net=None
    if mode=='gpu':
        net=load(d/'network39.json')
        require(net.get('dns') and net.get('https') and net.get('shared') and net.get('closed')
                and (stage!='netprobe' or net.get('recovered')),'USB Network Probe не подтверждён')
    return dict(stage=stage,finalization=closing,acm=capture,source='physical-usb',android=True,update_engine=ota,stream_sha256=sha(path),
                peaks_mC={k:max(row[1][k] for row in samples) for k in samples[0][1]},
                samples=samples,snapshots=snapshots,scene=scenes,unverified=findings,
                network=net,scaling=scaling,devfreq_window=window,gpu='G78 + G33' if mode!='power' else 'SKIPPED',
                power_control_qualified=False,guard_count=len(guard),last_guard=guard[-1] if guard else None)


def history(logs):
    return sorted((d for d in logs.glob('ni.*') if not d.is_symlink() and (d/'attempt').is_file()),
                  key=lambda d:(d/'attempt').stat().st_mtime_ns)


def chain(logs,identity,rev,until=None):
    matches=[]
    for d in history(logs):
        label=(d/'attempt').read_text().strip()
        require(not (d/'attempt').is_symlink(),'подмена attempt')
        if label not in ('NI-03.9.2','NI-03.6.1'):
            continue
        stage='power361' if label=='NI-03.6.1' else load(d/'ni03.json')['wire39']
        require(stage in PLAN,'неизвестный режим')
        i=ORDER.index(stage)
        require(i<=len(matches),'пропущен обязательный этап')
        matches[i:]=[(stage,d)]
    need=ORDER.index(until) if until else len(matches)
    require(len(matches)>=need,'сначала нужен '+ORDER[len(matches)] if len(matches)<need else 'допуск')
    for stage,d in matches[:need]:
        verify(d,stage,identity,rev)
    return matches


def admissions(path):
    """Read only full G391 lines from raw ACM, with explicit units."""
    flags=('CPUFreq не подтверждён','возраст worker','logger/kmsg','limited','возврат',
           'ошибка GPU','аккумулятор','пик SoC','RAM','возраст датчика','запись metrics')
    tail=''
    out=[]
    with path.open() as f:
        for line in f:
            row=json.loads(line,object_pairs_hook=unique)
            if row['source']!='phone':
                continue
            data=base64.b64decode(row['raw'],validate=True).decode(errors='replace') if 'raw' in row else row['text']
            parts=(tail+data).split('\n')
            tail=parts.pop()[-4096:]
            for part in parts:
                if part.startswith('G391 '):
                    now,worker,sensors,mask,start,pending=map(int,part.split()[1:])
                    require(0<=mask<2048 and 0<=start<=now and 0<=pending<=3,'пакет допуска G391')
                    point=dict(stamp_us=now,worker_us=worker,sensor_us=sensors,loop_us=start,
                               worker_age_us=now-worker,sensor_age_us=now-sensors,pending=pending,
                               denied=[s for i,s in enumerate(flags) if mask&(1<<i)])
                    if out and out[-1]==point:
                        continue
                    require(not out or out[-1]['stamp_us']<now,'хронология G391')
                    if not mask:
                        require(0<=now-worker<=1500000 and 0<=now-sensors<=3000000,'возраст G391')
                    out.append(point)
    return out
