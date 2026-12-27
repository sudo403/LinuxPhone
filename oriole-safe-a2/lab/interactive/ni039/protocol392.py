"""Verify a one-way final record for the very same CPU batch. No extrapolation."""
import base64
import json
import re
from lab.interactive.stability351 import native_observation
from safe.installer import require
from lab.interactive.ni04.policy import CFG
from safe.ram_preflight import unique

FIELDS='index step start end j0 j1 b0 b1 t0 t1 hz0 hz1 target active frames draw_us worst_us sensor cpu gpu battery cooling allow'.split()


def read(path):
    tail=b''
    frames=[]
    windows=[]
    beat=None
    with path.open() as stream:
        for line in stream:
            event=json.loads(line,object_pairs_hook=unique)
            if event['source']!='phone':
                continue
            data=base64.b64decode(event['raw'],validate=True) if 'raw' in event else event['text'].encode()
            parts=(tail+data).split(b'\n')
            tail=parts.pop()[-8192:]
            for part in parts:
                if part.startswith(b'E392 '):
                    from lab.interactive.diagnosis35 import lifecycle_reason,NAMES
                    args=part.split()
                    require(len(args)==4,'неполный E392')
                    code,why=int(args[1]),int(args[2])
                    if why in (2,3,4,5,7,8,9):
                        require(False,'EMERGENCY_STOP · '+NAMES[lifecycle_reason(why)])
                    causes={1:'финализация прервана, уточните L351',2:'дедлайн финализации',3:'датчики или защита',
                            4:'доставка ACM',5:'проверка CPUFreq'}
                    require(False,'EMERGENCY_STOP · '+causes.get(code,'неизвестный код'))
                if part.startswith(b'ORIOLE HEARTBEAT '):
                    beat=int(part.split()[-1])
                if part.startswith((b'F04',b'W392')):
                    name,*args=part.split()
                    require(all(re.fullmatch(rb'-?[0-9]{1,19}',v) for v in args),'формат ACM392')
                    values=list(map(int,args))
                    if name==b'W392':
                        require(not frames and len(values)==len(FIELDS) and len(windows)<96,'порядок W392')
                        windows.append(dict(zip(FIELDS,values)))
                    else:
                        require(name==b'F04' and len(values)==5 and values[3]==beat and beat>0,'состав финального кадра ACM392')
                        frames.append((name.decode(),*values))
                elif frames and part:
                    require(False,'данные после финального кадра')
    require(not tail,'обрыв финального кадра')
    return frames,windows


def confirm(path,policies,life,devfreq,*,native=None):
    frames,windows=read(path)
    require(frames and frames[0][0]=='F04','INCOMPLETE · нет финального кадра F04')
    _,request,batch,commit,beat,n=frames[0]
    require(len(frames)==1,'повтор финального кадра')
    require(0<request<batch<=commit and commit-request<1250000
            and commit-batch<=300000,'срок финализации или доставки ACM')
    require(n==len(windows) and bool(n)==devfreq,'неполный набор окон Devfreq')
    exits=[r for r in life if r.get('return_reason')]
    require(len(exits)==1 and commit<=exits[0]['mono_us']<commit+150000 and exits[0]['handoff']==2 and
            exits[0]['return_reason']==exits[0]['return_source']==exits[0]['cpufreq_state']==1 and
            not exits[0]['signal'] and not exits[0]['exit_code'],'нет согласованного возврата L351')
    rows=[p for p in policies if p['mono_us']==batch]
    require(sorted(p['policy_id'] for p in rows)==[0,4,6] and max(p['mono_us'] for p in policies)==batch
            and all(request<=p['last_validation_us']<=batch and not p['pending_max'] and
                    p['actual_governor']==2 and p['transition_state'] in ('CONFIRMED','EXTERNAL_LIMIT') and
                    (native_observation(p,native) if native is not None else
                     p['actual_max']==p['requested_max']==p['cached_current']==p['effective_max']==p['validation_observed_max']>0)
                    for p in rows),'нет единого подтверждённого пакета CPUFreq после запроса')
    return dict(request_us=request,batch_us=batch,commit_us=commit,beat=beat,
                caps_kHz={r['policy_id']:r['actual_max'] for r in rows}),windows


def analyze(windows,scene,opps,first_mark):
    a,b,j0,j1,u0,u1,frames,t0,t1,_,_=scene
    require(windows and windows[0]['step']==0 and windows[-1]['end']<=first_mark and
            windows[-1]['end']-a<=5100000,'границы адаптивного GLES')
    steps=[]
    up=False
    for index,w in enumerate(windows):
        step=w['step']
        dt=w['end']-w['start']
        busy=w['b1']-w['b0']
        total=dt*1000
        require(w['index']==index and 0<=step<=3 and 0<dt<=200000 and
                0<w['frames']<=2048 and 0<w['worst_us']<=w['draw_us']<=dt+w['frames'] and
                w['j1']>w['j0']>=0 and 0<=w['b0']<=w['b1'] and 0<=busy<=total and
                0<=w['t0']<=w['t1'] and w['active'] in (0,1) and
                w['hz0'] in opps and w['hz1'] in opps and (w['target']==-1 or w['target'] in opps)
                and (w['hz0']==w['hz1'] or w['t1']>w['t0']),'недостоверное окно GPU '+str(index))
        require(0<w['sensor']<=w['end']<w['sensor']+1500000 and 0<=w['cpu']<CFG['startup']['cold_mC'] and
                0<=w['gpu']<CFG['startup']['cold_mC'] and 0<=w['battery']<CFG['startup']['cold_battery_dC'] and w['cooling']==0 and w['allow']==1,
                'нет допуска или свежих температур W392')
        if not step:
            require(a<=w['start']<w['end']<=b and j0<=w['j0']<w['j1']<=j1 and
                    u0<=w['b0']<=w['b1']<=u1 and t0<=w['t0']<=w['t1']<=t1,'расхождение сцены N39 и W392')
        else:
            require(b<=w['start'] and not up,'нагрузка после подтверждения или до конца базы')
        if index:
            p=windows[index-1]
            require(step in (p['step'],p['step']+1) and w['sensor']>=p['sensor'] and
                    w['start']>=p['end'] and all(w[k+'0']>=p[k+'1'] for k in 'jbt'),'разрыв счётчиков GPU')
            if step==p['step']:
                require(w['start']==p['end'] and all(w[k+'0']==p[k+'1'] for k in ('j','b','t','hz')),
                        'пропущено окно GPU')
        # cur_freq and target_freq can both be previous_freq on this driver.
        w['target_sysfs_hz']=None if w['target']==-1 else w['target']
        rise=w['t1']>w['t0'] and w['hz1']>w['hz0'] and w['active']==1 and busy>0
        up|=rise
        w.update(busy_ns=busy,total_wall_ns=total,duty_pct=round(100*busy/total,3),rise=rise,
                 fps=round(1e6*w['frames']/dt,2),mean_draw_us=round(w['draw_us']/w['frames'],1))
    for step in range(windows[-1]['step']+1):
        group=[w for w in windows if w['step']==step]
        dt=group[-1]['end']-group[0]['start']
        count=sum(w['frames'] for w in group)
        require((step==0 and count==frames==60) or (step and count<=2048 and dt<=600000),
                'лимит ступени GLES')
        steps.append(dict(step=step,frames=count,elapsed_us=dt,jobs=group[-1]['j1']-group[0]['j0'],
                          transitions=group[-1]['t1']-group[0]['t0'],peak_hz=max(w['hz1'] for w in group),
                          fps=round(1e6*count/dt,2),worst_us=max(w['worst_us'] for w in group)))
    high=any(w['active'] and w['end']-w['start']>=50000 and w['duty_pct']>=45 for w in windows)
    return dict(steps=steps,windows=windows,active_upshift=up,high_wall_duty=high,
                demand='подтверждена переходом' if up else 'высокая по прокси' if high else 'недостаточно доказательств',
                thermal='допуск в окнах, аварийная реакция не проверялась')
