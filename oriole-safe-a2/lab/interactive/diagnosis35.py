"""Read-only, numeric-only interpretation of desktop sessions."""
import json
from pathlib import Path
from datetime import datetime
if __package__:
    from .ni04.policy import CFG, zone_guards
else:
    path=Path(__file__).with_name('policy.json')
    CFG=json.loads((path if path.is_file() else path.parent/'ni04'/path.name).read_text())
    def zone_guards():return CFG['return_mC']
from bisect import bisect_left
ZONES=('big','mid','little','g3d','isp','tpu')
LABELS=('CPU Big','CPU Mid','CPU Little','GPU','ISP','TPU')
LEVELS=('NORMAL','WARM','THROTTLE','CRITICAL')
MODES=('IDLE','INTERACTIVE','ANIMATION','LOAD','THROTTLED')

def tail(rows,kind):
    return next((x for x in reversed(rows) if x.get('kind')==kind),{})

def outcome(beats,rows,status=-1,mode=''):
    limits=tail(rows,'limits')
    last=beats[-1] if beats else {}
    reason=last.get('reason') or limits.get('reason')
    thermal=tail(rows,'thermal')
    mask=limits.get('mask',0)
    if status==77:return 'Отказ допуска GPU · проверка не завершена'
    if reason in (1,2):
        if mode in ('probe','display') and reason==1:
            return 'Штатный возврат после пробы' if status==0 else 'Возврат после пробы · статус '+str(status)
        return 'Возврат запрошен пользователем'+(' · обе кнопки громкости' if reason==2 else '')
    if reason in (3,4,6):
        for j,(key,label) in enumerate(zip(ZONES,LABELS)):
            v=last.get(key)
            if isinstance(v,int) and v>=zone_guards()[key] and (reason==4 or mask&(128<<j) or last.get('limited')):
                return f'Защитный возврат. {label} достиг {v/1000:g} °C'
        if (last.get('dC') or 0)>=CFG['qualification']['battery_dC']:return f"Защитный возврат. АКБ {last['dC']/10:g} °C"
        if thermal.get('level')==3 and thermal.get('cause',0)&16==0:
            return f"Защитный возврат. Пик CPU {thermal['peak']/1000:g} °C, GPU {thermal['gpu']/1000:g} °C"
        if mask&123 or thermal.get('invalid'):return 'Остановка из-за недоступности датчиков'
        return 'Защитный возврат · причина '+str(reason)+' · источник не установлен'
    if reason==7 or status>=124:return 'Ошибка графического процесса или тайм-аут · статус '+str(status)
    return {5:'Низкий заряд',8:'Потеря ввода',9:'Недостаточно памяти'}.get(reason,'')

def live(run):
    """Bounded tail on disconnect. Never acquire the monitor's exclusive lock."""
    from .report import perf32
    try:
        p,=run.glob('*/events.jsonl')
        if p.is_symlink() or p.parent.is_symlink():return ''
        with p.open('rb') as f:
            f.seek(max(0,p.stat().st_size-262144))
            rows=[]
            for raw in f:
                if b'"performance"' not in raw:continue
                try:r=perf32(json.loads(raw))
                except (ValueError,TypeError,AttributeError):continue
                if r:rows.append(r)
        mask=tail(rows,'limits').get('mask')
        beat={}
        if mask in (128,256,512,1024,2048,4096):
            beat[ZONES[mask.bit_length()-8]]=tail(rows,'state').get('peak_mC')
        if __package__:
            from .stability351 import wire_records
            events=list(Path(run).glob('*/events.jsonl'))
            if len(events)==1:
                path=run/'phone-kmsg.txt'
                kernel=path.read_text(errors='replace').splitlines() if path.is_file() and not path.is_symlink() else []
                end=termination(wire_records(events[0])[1],kernel=kernel)
                if end['code']!='unknown':
                    return end['description']
        return outcome([beat],rows,tail(rows,'state').get('status',-1),load(run,'ni03',{}).get('mode'))
    except (OSError,ValueError,TypeError,AttributeError):return ''

def load(d,k,default):
    p=d/(k+'.json')
    if p.is_symlink() or not p.is_file():return default
    return json.loads(p.read_text())

def summarize(d):
    perf=load(d,'performance',[])
    power=load(d,'power-report',[])
    display=load(d,'display-report',[])
    session=load(d,'session-status',{})
    mode=load(d,'ni03',{}).get('mode')
    if mode=='power':
        from .power352 import summary,compact as power_compact
        result=summary(d)
        rows=load(d,'cpufreq-operations',[])
        out=[power_compact(result)]
        for policy in (0,4,6):
            r=next((r for r in reversed(rows) if r['policy_id']==policy),None)
            if r:out.append(f"Policy {policy} · requested {r['requested_max']/1000:g} MHz · observed {r['actual_max']/1000:g} MHz · previous confirmed {r.get('previous_confirmed_max','NOT RECORDED')} · reason {r.get('validation_failure_reason','LEGACY UNSPECIFIED')}")
        return '\n'.join(out)
    state=tail(perf,'state')
    frame=tail(perf,'frame')
    kms=tail(perf,'kms')
    thermal=tail(perf,'thermal')
    proof=load(d,'composition',{})
    reason=outcome([{**(power[-1] if power else {}),**(display[-1] if display else {})}],perf,state.get('status',-1),mode)
    from .stability351 import evidence,compact
    if session.get('termination',{}).get('code')=='kernel':reason=session['termination']['description']
    if guard_file(d):reason=termination([],kernel=(d/'phone-kmsg.txt').read_text(errors='replace').splitlines())['description']
    out=[compact(evidence(d)),d.name+' · '+(reason or session.get('phase') or 'Причина не установлена')]
    operations=load(d,'cpufreq-operations',[])
    if operations:
        out.append('policy CPUs original(min/max) requested actual governor result')
        for policy in (0,4,6):
            r=next((r for r in reversed(operations) if r['policy_id']==policy),None)
            if r:out.append(f"{policy:6} {r.get('detected_cpus')} {r['original_min']}/{r['original_max']} {r['requested_max']} {r['actual_max']} {r.get('actual_governor_name')} {r.get('result_name')} error={r['error']}")
    def maximum(key,scale):
        v=max((r[key] for r in power if isinstance(r.get(key),int)),default=None)
        return f'{v/scale:g} °C' if v is not None else '—'
    out.append('Пики heartbeat · '+' · '.join(n+' '+maximum(k,1000) for n,k in zip(LABELS,ZONES[:4]))+' · АКБ '+maximum('dC',10))
    rise=max(((b['big']-a['big'])/(b['uptime_ms']-a['uptime_ms']) for a,b in zip(power,power[1:])
              if a.get('big') is not None and b.get('big') is not None and 200<=b['uptime_ms']-a['uptime_ms']<=2000),default=None)
    if rise is not None:out.append(f'CPU Big · максимальный рост {max(0,rise):.1f} °C/с')
    if thermal:
        out.append('CPUFreq · ошибки '+str(thermal['errors'])+' · schedutil mask '+str(thermal['sched'])+
                   ' · потери '+str(thermal['lost'])+' · наблюдатель '+str(thermal['cpu_us'])+' мкс CPU')
        out.append('Пик быстрого опроса CPU · '+str(max(r['peak'] for r in perf if r['kind']=='thermal')/1000)+' °C')
    render='GLES Panfrost' if proof.get('correlated') else {1:'Pixman',2:'GLES · не подтверждено'}.get(frame.get('renderer'),'нет подтверждения')
    out.append(f"GPU · {render} · jobs {state.get('jobs','—')} · {state.get('MHz','—')} МГц · busy {state.get('busy','—')}% · fault {proof.get('fault','—')} · fallback {proof.get('fallback','—')}")
    out.append(f"DRM · commits {kms.get('commits','—')} · flips {kms.get('flips','—')} · GL draws {kms.get('draws','—')} · rejected {kms.get('rejected','—')}")
    active=[r for r in perf if r['kind']=='frame' and r['samples']>0]
    if active:
        r=active[-1]
        out.append(f"Последнее активное окно · {r['fps10']/10:g} FPS · p50/p95/p99 {r['p50']/1000:g}/{r['p95']/1000:g}/{r['p99']/1000:g} мс · missed60 {r['missed60']}")
    lat=[r['flip']-(r['event'] or r['wl_touch']) for r in perf if r['kind']=='lat' and 0<(r['event'] or r['wl_touch'])<=r['flip']]
    out.append('Касание → flip · '+(f'{len(lat)} проб, максимум {max(lat)/1000:g} мс' if lat else 'нет измерений'))
    out.append('Возврат Android · '+('подтверждён' if (d/'result.txt').is_file() and not (d/'stop.txt').exists() and session.get('android_verified',True) else 'не подтверждён'))
    return '\n'.join(out)

def enrich(beats,rows):
    data=[dict(x) for x in beats]
    if not data:return data
    try:times=[datetime.fromisoformat(x['utc']).timestamp() for x in data]
    except (KeyError,ValueError,TypeError,OverflowError):return data
    if times!=sorted(times):return data
    prev=cost=None
    for r in rows:
        k=r['kind']
        if k not in ('frame','kms','thermal','tasks','state','limits','budget') or not r.get('utc'):continue
        try:stamp=datetime.fromisoformat(r['utc']).timestamp()
        except (ValueError,TypeError,OverflowError):continue
        j=bisect_left(times,stamp)
        j=min({max(0,j-1),min(len(times)-1,j)},key=lambda i:abs(times[i]-stamp))
        if abs(times[j]-stamp)>.45:continue
        x=data[j]
        if k=='frame' and r['samples']>0:
            for field in ('fps10','p50','p95','p99','missed60','dispatch_lag_us','submit_flip_us'):
                x['desktop_'+field]=r[field]
        if k=='state':x['jobs']=r['jobs']
        if k=='tasks':
            for name in ('phoc','phosh','kgx','firefox'):
                n=r[name+'_permille']
                if n>=0:x[name]=n
        if k=='thermal':x.update(level=r['level'],mode=r['mode'],errors=r['errors'],slope=r['slope'])
        if k=='limits':x.update(mask=r['mask'])
        if k=='budget':
            if cost and r['us']>cost['us'] and r['hz']>0:
                for key in ('supervisor','logger','power','usb','input'):
                    if r[key]>=cost[key]>=0:
                        x[key]=round((r[key]-cost[key])*1e9/(r['us']-cost['us'])/r['hz'])
            cost=r
        if k=='kms':
            if prev and r['us']>prev['us']:
                for field in ('commits','flips'):
                    x[field]=round((r[field]-prev[field])*1000000/(r['us']-prev['us']))
            prev=r
    return data


NAMES = {'ui':'штатный запрос из интерфейса','chord':'ручной возврат обеими кнопками громкости',
         'thermal':'температурная остановка','sensor':'отказ датчиков или проверки сенсоров',
         'supervisor':'отказ Supervisor','worker':'отказ worker','transport':'потеря диагностики',
         'unknown':'причина не установлена','battery':'низкий заряд','input':'потеря ввода',
         'graphics':'ошибка графической сессии','memory':'недостаточно памяти','policy':'ошибка проверки CPUFreq'}


def lifecycle_reason(why, source=0):
    if why==2:
        return 'chord'
    if why==1 and source==1:
        return 'ui'
    if why==6 and source in (4,5,6):
        return {4:'policy',5:'worker',6:'supervisor'}[source]
    return {3:'thermal',4:'thermal',5:'battery',6:'sensor',7:'graphics',8:'input',9:'memory'}.get(why,'unknown')


def kernel_trigger(kernel):
    # facility LOG_KERN only. /dev/kmsg user writes have a different facility.
    import re
    critical=[]
    resets=[]
    for line in kernel:
        m=re.fullmatch(r'0,\d+,(\d+),[^;]*;thermal thermal_zone\d+: NI042 critical (big|little|mid|isp|tpu|g3d)-thermal (\d{1,6}) mC',line)
        if m and zone_guards()[m[2]]<=int(m[3])<=150000:
            critical.append([int(m[1]),m[2],int(m[3])])
        r=re.fullmatch(r'0,\d+,(\d+),[^;]*;reboot: HARDWARE PROTECTION reboot \(Oriole thermal guard\)',line)
        if r:
            resets.append(int(r[1]))
    if not critical and not resets:
        return {}
    matched=any(0<=r-t<=1000000 for t,_,_ in critical for r in resets)
    return dict(critical=critical,reboot_us=resets,confirmed_pair=matched,
                initiator='KERNEL_THERMAL_GUARD' if resets else 'UNKNOWN',
                reset_mechanism='UNKNOWN')


def kernel_events(lines):
    """Keep LOG_KERN failures separate from initramfs diagnostics and transport loss."""
    import re
    faults, drivers, receive = [], [], []
    trace = False
    for line in lines:
        m = re.fullmatch(r'(\d+),\d+,(\d+),[^;]*;(.*)', line)
        if not m:
            continue
        priority, us, msg = int(m[1]), int(m[2]), m[3].strip()
        if priority == 12 and msg.startswith('NI031 ERROR stage=Receive '):
            fields = dict(re.findall(r'\b(code|reason|bytes|fn)=(\w+)', msg))
            if fields.get('bytes','').isdigit() and fields.get('reason','').isdigit():
                receive.append(dict(us=us, **fields))
        if priority > 7:
            continue
        if re.search(r'\b(?:probe (?:with driver .*? )?failed|probe of .*? failed|failed to (?:probe|initialize|initialise)|initialization failed|init failed)\b', msg, re.I):
            drivers.append(dict(us=us, message=msg[:180]))
        if msg == 'Call trace:':
            trace = True
        if 'NULL pointer dereference' in msg:
            faults.append(dict(kind='NULL pointer dereference', us=us, null=True))
        elif re.match(r'(?:Internal error: )?(?:Kernel )?Oops\b', msg):
            if faults and faults[-1]['kind']=='NULL pointer dereference' and 0 <= us-faults[-1]['us'] < 1000000:
                faults[-1].update(kind='Kernel Oops', oops_us=us)
            else:
                faults.append(dict(kind='Kernel Oops', us=us))
        elif msg.startswith('Kernel panic'):
            faults.append(dict(kind='Kernel panic', us=us))
        elif faults and 0 <= us-faults[-1]['us'] < 1000000:
            pc = re.match(r'pc\s*:\s*([\w.]+)(?:\+0x[0-9a-f]+/0x[0-9a-f]+)?', msg)
            if pc:
                faults[-1].setdefault('pc',pc[0].split(':',1)[1].strip())
            if msg == 'Call trace:':
                faults[-1]['call_trace'] = True
            if msg.startswith('Workqueue:'):
                faults[-1]['workqueue'] = msg[10:][:100].strip()
    return dict(faults=faults, driver_errors=drivers, receive_errors=receive, call_trace=trace)


def receive_stop(events, gui, after):
    for rx in events['receive_errors']:
        if rx['us'] <= after:
            continue
        cause = (gui and gui['mono_us'] <= rx['us'] and rx['reason']=='7' and
                 rx.get('fn')=='gate31' and rx.get('code','').startswith('Emergency_'))
        return ('передача SquashFS прервана'+(' из-за отказа графики' if cause else '')+
                         ' на '+rx['bytes']+' байтах')
    return ''


def kernel_failure(events, final, lost):
    fault = events['faults'][0]
    text = fault['kind']
    if fault.get('pc'):
        text += ' в ' + fault['pc']
    if fault.get('null') and fault['kind']=='Kernel Oops':
        text += ' (NULL pointer dereference)'
    if any(f['kind']=='Kernel panic' for f in events['faults'][1:]):
        text += '. Затем Kernel panic'
    secondary = []
    gui = next((r for r in final if r['return_reason']==7 and r.get('mono_us',0)>fault['us']),None)
    if gui:
        secondary.append('графика недоступна до handoff (GUI 7)' if gui.get('handoff')==0 else 'отказ графики (GUI 7)')
    delivery = receive_stop(events, gui, fault['us'])
    if delivery:
        secondary.append(delivery)
    if secondary:
        text += '. Далее ' + ', '.join(secondary)
    thermal = any(r['return_reason'] in (3,4) for r in final)
    text += '. Температурная авария ' + ('зарегистрирована' if thermal else 'не зарегистрирована')
    text += '. Автоматический аварийный возврат не подтверждён'
    return dict(code='kernel',description=text,primary=fault,secondary=secondary,
                thermal_recorded=thermal,automatic_return='UNCONFIRMED',kernel=events,
                transport_lost=lost,reason=final[-1]['return_reason'] if final else None)


def guard_file(folder):
    path=Path(folder)/'phone-kmsg.txt'
    if not path.is_file() or path.is_symlink():
        return {}
    return kernel_trigger(path.read_text(errors='replace').splitlines())


def termination(life,lost=False,kernel=()):
    events=kernel_events(kernel)
    guard=kernel_trigger(kernel)
    final=[r for r in life if r.get('return_reason')]
    extra={'kernel':events} if any(events.values()) else {}
    if guard:
        text=('Аварийный температурный возврат по запросу ядра' if guard['reboot_us']
              else 'Критическая температура по сообщению ядра, запрос сброса не зафиксирован')
        return dict(code='thermal',description=text,transport_lost=lost,reason=None,**guard,**extra)
    if events['faults']:
        return kernel_failure(events,final,lost)
    signals={lifecycle_reason(r['return_reason'],r.get('return_source')) for r in final}
    if len(signals)==1:
        code=signals.pop()
    elif not final and life and life[-1].get('supervisor_alive')==0:
        code='supervisor'
    elif not final and lost:
        code='transport'
    else:
        code='unknown'
    text = NAMES[code]
    if code=='graphics':
        gui = final[0]
        if gui.get('handoff')==0:
            text = 'Графика недоступна до handoff (GUI 7)'
        delivery = receive_stop(events, gui, gui.get('mono_us',0)) if gui.get('mono_us') else ''
        if delivery:
            text += '. Далее ' + delivery
            extra['secondary'] = [delivery]
    return dict(code=code,description=text,transport_lost=lost,**extra,
                reason=final[-1]['return_reason'] if final else None)
