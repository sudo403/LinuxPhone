"""Offline, per-boot extraction. The raw, fdatasynced event stream remains authoritative."""
import base64,fcntl,hashlib,html,io,json,os,re,time,zlib
from pathlib import Path
from PIL import Image

LIMIT=4194304
UUID=rb'[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}'
GROUPS={
'display':'app frames respawns reason limited eco fps10 render_us usb_bytes tx_errors',
'touch':'touch keys events contacts dropped errors active hz x y xmin xmax ymin ymax',
'power':'battery mV mA dC peak_mC online charging big mid little g3d isp tpu available_kB total_kB cpu MHz idle cooling mW avg10 avg30 avg60 fg brid raw aafv',
'graphics':'gpu node gpu_MHz gpu_busy backend gpu_state bench frames fps10 render_us'}
SESSION_REASONS=['нет запроса','подтверждение','обе кнопки громкости','нагрев АКБ','нагрев SoC','заряд','датчик','GUI','ввод','память']
def session_reason(number):
    return SESSION_REASONS[number] if 0<=number<len(SESSION_REASONS) else f'причина {number}'
def gpu_reason(number):
    if 128<number<193:
        import signal
        try:return f'{signal.Signals(number-128).name} ({number})'
        except ValueError:return f'сигнал {number-128}'
    return STATUS32.get(number,f'статус {number}')
def parse(path,gpu=None):
    with path.open('rb') as stream:
        # Bash may have exited before the monitor finished fdatasync/session-stop.
        # Never materialize an immutable report over an active NI-02 journal.
        until=time.monotonic()+5
        while True:
            try:
                fcntl.flock(stream,fcntl.LOCK_SH|fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic()>=until:
                    raise ValueError('monitor still writing, run report after stop') from None
                time.sleep(.05)
        return parse_events(stream,gpu)

def parse_events(stream,gpu=None):
    kind='нет заголовка Nura'
    thermal_keys=set()
    snapshot=None
    ring=bytearray(LIMIT)
    seen=bytearray(LIMIT)
    stats=[];shots=[];events=[];fb='';usb=''
    buf=b'';parts={};boot=current=None;high=bad=0;status=''
    for line in stream:
        if not line.endswith(b'\n'):break
        x=json.loads(line);src=x['source'];text=x['text']
        if src=='fastboot':fb+=text;events.append(x['utc']+' Fastboot '+text[:220])
        if src=='host-usb':usb+=text
        if src=='event':
            events.append(x['utc']+' '+text[:220])
            if text.startswith(('connected ','disconnected ')):
                buf=b'';parts={};current=None;snapshot=None
        if src!='phone':continue
        buf+=base64.b64decode(x['raw'],validate=True) if 'raw' in x else text.encode()
        while b'\n' in buf:
            row,rest=buf.split(b'\n',1)
            m=re.fullmatch(rb'ORIOLE KMSG offset=(\d{1,7}) bytes=(\d{1,4})',row)
            if m:
                i,n=map(int,m.groups());end=i+n
                if not 0<n<=4096 or end>LIMIT:bad+=1;buf=rest;continue
                if len(rest)<=n:break
                chunk=rest[:n];buf=rest[n+1:]
                if rest[n]!=10 or (any(seen[i:end]) and ring[i:end]!=chunk and
                    any(p and a!=b for p,a,b in zip(seen[i:end],ring[i:end],chunk))):
                    bad+=1;continue
                ring[i:end]=chunk;seen[i:end]=b'\x01'*n;high=max(end,high)
                continue
            buf=rest
            if row.startswith(b'G33 ') and gpu is not None:
                gpu.feed(row)
                continue
            m=re.fullmatch(rb'ORIOLE HEARTBEAT ('+UUID+rb') (\d{1,10})',row)
            if m:
                if boot and boot!=m[1]:raise ValueError('mixed boot IDs')
                boot=m[1];current=int(m[2])
            if row.startswith(b'ORIOLE STATUS '):
                status=row.decode(errors='replace')[:1024]
                m=re.search(r' kmsg_len=(\d{1,7}) ',status)
                if m and int(m[1])<=LIMIT:high=max(high,int(m[1]))
            if row.startswith(b'ORIOLE SNAPSHOT '):
                snapshot=[]
            elif row==b'ORIOLE END SNAPSHOT':
                if snapshot and stats:
                    stats[-1]['drivers']=snapshot
                snapshot=None
            elif snapshot is not None and row.startswith((b'BUS ',b'ATTR ',b'CLASS ')) and len(snapshot)<256:
                snapshot.append(row[:512].decode(errors='replace'))
            if row.startswith(b'NURA DETAIL ') and len(row)<=1024:
                detail=row[12:].decode(errors='replace')
                events.append(x['utc']+' '+detail)
                # Detail records are asynchronous. The authoritative timestamp is
                # the host receive time in events, not the nearest heartbeat.
                m=re.fullmatch(r'THERMAL thermal_zone(\d{1,4}) type=(.{1,64}) mC=(-?\d{1,9})',detail)
                if m and stats:
                    key=m[1]+' · '+m[2]
                    value=int(m[3])
                    if (key in thermal_keys or len(thermal_keys)<64) and -40000<=value<=200000:
                        thermal_keys.add(key)
                        stats[-1].setdefault('thermal_detail',{})[key]=value
                if detail.startswith('PM fg=') and stats:
                    values=re.findall(r'(\w+)=(-?\d{1,19})(?: |$)',detail)
                    stats[-1]['pm_detail']={k:int(v) if v!='-99999999' else None for k,v in values}
            if current and row.startswith((b'NURA NI-01 PID=1 ',b'NURA NI-02 PID=1 ',b'NURA NI-03 SUP=1 ')) and row[-1:].isdigit():
                kind=row[5:10].decode()
                a=dict(re.findall(r'(\w+)=([-0-9,]+)',row.decode(errors='replace')))
                def val(s):
                    if ',' in s:return [val(v) for v in s.split(',')]
                    return None if s=='-99999999' else int(s)
                try:d={k:val(v) for k,v in a.items()}
                except ValueError:bad+=1;continue
                if d.get('beat')!=current or not all(isinstance(d.get(k),int) for k in ('uptime_ms','reason','app','frames')):continue
                if not stats or current>stats[-1]['beat'] and d['uptime_ms']>stats[-1]['uptime_ms']:
                    stats.append(dict(d,utc=x['utc'],status=status))
                current=None
            m=re.fullmatch(rb'ORIOLE SHOT (\d{1,10}) (\d{1,2}) ([0-9a-f]{8}) ([0-9a-f]{4000})',row)
            if m and int(m[2])<36:
                seq,index,crc,chunk=m.groups()
                if index==b'0':parts={}
                parts[int(index)]=(seq,crc,bytes.fromhex(chunk.decode()))
                if len(parts)==36:
                    raw=b''.join(parts[j][2] for j in range(36))
                    if all(v[:2]==(seq,crc) for v in parts.values()) and zlib.crc32(raw)==int(crc,16):
                        pic=Image.frombytes('P',(180,400),raw)
                        pic.putpalette([v for k in range(256) for v in ((k>>5)*255//7,((k>>2)&7)*255//7,(k&3)*85)])
                        b=io.BytesIO();pic.save(b,'PNG')
                        shots.append((x['utc'],b.getvalue()))
                    else:bad+=1
                    parts={}
        if len(buf)>65536:buf=b'';bad+=1
    kmsg=b''.join(ring[m.start():m.end()] if m[0][0] else
        f'\n[missing phone kmsg {m.start()}..{m.end()-1}]\n'.encode() for m in re.finditer(rb'\x01+|\x00+',seen[:high]))
    times=re.findall(r'KERNEL\[\s*([0-9.]+)\]\s+(remove|add)\s+\S+/([0-9]+-[0-9.]+) \(usb\)',usb)
    summary=f'{kind} beats={len(stats)} kmsg={seen.count(1)}/{high} bad={bad} shots={len(shots)}\n{status}\n'
    return stats,kmsg,shots,events,fb,times,summary


escape=html.escape

def table(head, rows):
    def cells(tag,values):
        return '<tr>'+''.join(f'<{tag}>{escape(str(v)) if v is not None else "—"}</{tag}>' for v in values)+'</tr>'
    return '<div class="scroll"><table><thead>'+cells('th',head)+'</thead><tbody>'+''.join(
        cells('td',row) for row in rows)+'</tbody></table></div>'

def compare_android(root):
    def load(name):
        p=root/(name+'.json')
        if not p.is_file() or p.is_symlink():
            return {}
        try:
            obj=json.loads(p.read_text())
            return obj if isinstance(obj,dict) else {}
        except ValueError:
            return {}
    def merged(key):
        return {**load(key),**load(key+'-details')}
    a,b=merged('android'),merged('after')
    observed=bool(b.get('boot_completed')=='1')
    note=('Android загрузился. Сравнение полей приведено ниже.' if observed else
          'Полный снимок после возврата отсутствует. Отключение USB само по себе не подтверждает перезагрузку.')
    fields=['product','build','fingerprint','boot_completed','slot','locked','verified','vbstate',
        'vbmeta_digest','dtbo_idx','bootloader','radio','dynamic','virtual_ab','ro.boot.bootreason',
        'sys.boot.reason','update_engine','battery','battery.Charge counter','battery.voltage',
        'battery.temperature','battery.health','battery.status','battery.USB powered']
    def rows():
        for k in fields:
            x,y=a.get(k),b.get(k)
            if x is None and y is None and k not in ('update_engine','sys.boot.reason'):
                continue
            result='нет данных' if None in (x,y) else ('совпало' if x==y else 'изменилось')
            yield k,x,y,result
    return '<p>'+note+'</p>'+table(['Поле','До','После','Сравнение'],rows())+(
        '<p>До запуска простой OTA подтверждает владелец. Значение update_engine берётся только из доступного '
        'показания службы. Заряд, причина загрузки и телеметрия могут измениться.</p>' if a else '')

def input_limits(kernel):
    # Snapshot at setup and after existing writes. The field is a limit, not a measurement.
    result=[]
    for row in kernel:
        m=re.search(r'NI03-ILIM tcpm_ua=(-?\d{1,10}) request_ua=(-?\d{1,10}) rc=(-?\d{1,10}) cached_ua=(-?\d{1,10}) cnfg09=(-?\d{1,5}) chgprot=(-?\d{1,5})$',row)
        if m:
            tcpm,req,rc,cache,raw,prot=map(int,m.groups())
            sel=raw&127 if 0<=raw<=255 else None
            # Android treats selector 0 as suspended, Linux floors it to 100 mA.
            hw=100000+25000*max(0,sel-3) if sel else None
            result.append(dict(tcpm_ua=tcpm,request_ua=req,rc=rc,cached_ua=cache,cnfg09=raw,
                               chgprot=prot,hw_ua=hw,auto_disabled=raw>>7 if sel is not None else None))
    return result


def observer_snapshot(last):
    keys=('cnhs_present overflow offset cycles plausible boot_repsoc_q8 '
          'boot_caprep_raw boot_capnom_raw reported_soc health10 full_mah design_mah')
    p={k:last.get(k) for k in keys.split()}
    raw=last.get('raw')
    valid=(last.get('fg')==p['cnhs_present']==p['plausible']==1 and
           p['overflow'] in (0,1) and p['offset']==655*p['overflow'] and
           isinstance(raw,int) and 0<=raw<65535 and p['cycles']==(raw+50)//100+p['offset'])
    # A2 DT shunt 5000 µΩ and 11520/5760 clock ratio, check profile.
    nom=p['boot_capnom_raw']
    p['boot_nominal_mah']=2*nom if (last.get('task')==11520 and last.get('fg')==1 and
                                    last.get('brid') in (2,3) and isinstance(nom,int) and
                                    0<nom<65535) else None
    p['accepted_estimate']=p['cycles'] if valid else None
    return p


def evidence(data,events,kernel):
    """Describe observations, never infer a physical pass or combine separate GPU calls."""
    drops=sum(b['beat']-a['beat']-1 for a,b in zip(data,data[1:]))
    fgs=[d['pm_detail'] for d in data if 'pm_detail' in d]
    last=fgs[-1] if fgs else {}
    cell={2:'Coslight',3:'Lishen'}.get(last.get('brid')) if last.get('fg')==1 else None
    faults=[row[:400] for row in kernel if re.search(r'panfrost|1c500000\.gpu|\b(?:gpu|mmu|iommu)\b',row,re.I)
            and re.search(r'\b(?:faults?|hang|timed? out|timeout|failed|reset|oops|error)\b',row,re.I)]
    attempts=[]
    current=None
    for line in events:
        if ' GPU ' not in line:
            continue
        utc,detail=line.split(' GPU ',1)
        begin=re.fullmatch(r'begin cmd=([1-4]) target=(30|60)',detail)
        if begin:
            current=dict(utc=utc,command=int(begin[1]),target=int(begin[2]),state=None)
            attempts.append(current)
            continue
        if not current:
            continue
        if detail.startswith('GL_VENDOR='):
            current['gl']=detail[:300]
        if detail.startswith('id='):
            current['id']=detail[:128]
        jobs=re.fullmatch(r'completed_before=(\d{1,19}) completed_after=(\d{1,19}) frames=12',detail)
        if jobs:
            current['jobs']=int(jobs[2])-int(jobs[1])
        if detail in ('readback=PASS frames=12 renderer=HARDWARE','readback=PASS frames=12 renderer=SOFTWARE'):
            current['readback']=detail.split('=')[-1]
        if detail.startswith(('FAIL ', 'UI fallback ', 'SOFTWARE')):
            current['issue']=detail[:140]
        end=re.fullmatch(r'end cmd=([1-4]) state=([2-5]) stage=(\d{1,3}) displayed=([01]) stop=([0-9]) fault=([01]) backend=CPU',detail)
        if end:
            if current['command']==int(end[1]):
                current.update(state=int(end[2]),displayed=int(end[4]),fault=int(end[6]))
            current=None
    return dict(beats=len(data),first=data[0]['beat'] if data else None,last=data[-1]['beat'] if data else None,
                missing_between=drops if data else None,
                respawns=max((d['respawns'] for d in data if isinstance(d.get('respawns'),int)),default=None),
                limited=sum(d.get('limited')==1 for d in data) if any(d.get('limited') in (0,1) for d in data) else None,
                fg=last.get('fg'),cell=cell,raw=last.get('raw'),aafv_mv=last.get('aafv_mv'),
                attempts=attempts,possible_graphics_errors=faults,
                **({'observer':observer_snapshot(last)} if 'cnhs_present' in last else {}),
                **({'limits':input_limits(kernel)} if any('NI03-ILIM' in k for k in kernel) else {}))


def evidence_section(d):
    rows=[('Получено отчётов',d['beats']),('Пропущено между первым и последним',d['missing_between']),
          ('Перезапуски GUI, максимум',d['respawns']),('Отчёты с ограничением UI',d['limited']),
          ('Последний статус чтения АКБ',d['fg']),('Ячейка по BRID',d['cell']),('Сырой Cycles, возраст неизвестен',d['raw']),
          ('Вычет AAFV, мВ',d['aafv_mv']),('Строки для проверки GPU и MMU',len(d['possible_graphics_errors']))]
    if 'observer' in d:
        p=d['observer']
        rep=p['boot_repsoc_q8']
        health=p['health10']
        rows.extend([('CNHS найден',p['cnhs_present']),('Перенос CNHS',p['overflow']),
                     ('Смещение',p['offset']),('Циклы по CNHS и регистру, оценка',p['accepted_estimate']),
                     ('RepSOC при запуске, %',round(rep/256,2) if isinstance(rep,int) and 0<=rep<=25600 else None),
                     ('Заряд по Linux, %',p['reported_soc']),('Оценка полной ёмкости, мА·ч',p['full_mah']),
                     ('Проектная ёмкость, мА·ч',p['design_mah']),
                     ('FullCapNom при запуске, мА·ч',p['boot_nominal_mah']),
                     ('Полная / проектная, %',health/10 if isinstance(health,int) and health>0 else None)])
    result=table(['Наблюдение','Значение'],rows)
    if d.get('limits'):
        result+='<h3>Вход USB · значения лимитов в мкА</h3><p>Запрос −1 отмечает пробу до инициализации зарядки. Отрицательные показания означают отсутствие данных или ошибку. Код возврата 0 при запросе означает успех вызова. Ни одно поле не измеряет ток кабеля.</p>'
        result+=table(['TCPM','Запрос','Код возврата','Кэш','CNFG09','CHGPROT','Лимит чипа','NO_AUTOIBUS'],
                      (v.values() for v in d['limits']))
    result+='<p>Статус АКБ 1 означает чтение полей EEPROM, 0 означает ожидание, отрицательное число обозначает ошибку. Пропуски по краям сеанса неизвестны. Ноль найденных строк не исключает аппаратной ошибки.</p>'
    if d['possible_graphics_errors']:
        result+='<pre>'+escape(chr(10).join(d['possible_graphics_errors']))+'</pre>'
    if d['attempts']:
        labels={1:'Диагностика',2:'CPU',3:'GLES',4:'UI'}
        states={2:'Завершено',3:'Ошибка',4:'SOFTWARE',5:'Отмена'}
        result+=table(['UTC','Запрос','Исход','Δ заданий','12 кадров','Показ','Fault','Причина'],(
            (r['utc'],labels[r['command']],states.get(r['state'],'Нет конца'),r.get('jobs'),r.get('readback'),
             r.get('displayed'),r.get('fault'),r.get('issue')) for r in d['attempts']))
        result+='<p>«Показ» означает программную отправку превью или кадра. Для проверки Mali нужны полный журнал, рост числа завершений минимум на 12, корректный readback, ожидаемые ID и renderer, проверка ошибок и видео панели.</p>'
    else:
        result+='<p>Начало испытания графического процесса не зарегистрировано.</p>'
    return result


def scene_table(events):
    names=('Домой','Список','График','Пять касаний','Куб','Текстура','Альфа','Градиент','Текст','Частицы')
    rows=[]
    for line in events:
        m=re.search(r' GPU scene=([0-9]) backend=(CPU|GLES) target=(30|60) frame_us=([0-9,]{47,287})$',line)
        if not m:
            continue
        times=m[4].split(',')
        if len(times)!=24 or not all(v and len(v)<=9 and int(v)>0 for v in times):
            continue
        t=sorted(map(int,times))
        target=int(m[3])
        rows.append((line[:19],names[int(m[1])],m[2],target,round(sum(t)/24000,2),
                     round(t[11]/1000,2),round(t[22]/1000,2),round(t[-1]/1000,2),
                     round(1e6/t[-1],2),sum(us*target>1000000 for us in t)))
    if not rows:
        return ''
    return '<h3>Сцены по 24 кадра</h3><p>Время работы над кадром в мс, включая чтение результата. Пропуск означает превышение бюджета цели. Сравнивайте строки при одной цели.</p>'+table(
        ['UTC','Сцена','Путь','Цель','Среднее','P50','P95','Max','Min FPS по работе','Пропуски'],rows)

def paced_table(events):
    rows=[]
    for line in events:
        m=re.search(r' GPU paced backend=(CPU|GLES) duration_us=([0-9]{1,12}) frames=240 fps10=([0-9]{1,9})$',line)
        if m and int(m[2])>0:
            rows.append((line[:19],m[1],round(int(m[2])/1e6,3),round(240e6/int(m[2]),2)))
    if not rows:
        return ''
    return '<h3>Темп с паузами</h3><p>240 кадров вне экрана. Частота обновления самой панели не измеряется.</p>'+table(
        ['UTC','Путь','Длительность, с','Кадров/с'],rows)

def benchmarks(events):
    fields='backend frames avg_us min_us p50_us p95_us p99_us max_us low1_fps10 missed prep_us draw_us copy_us cpu_pct rss_kb'.split()
    rows=[]
    for e in events:
        if ' BENCH backend=' not in e:
            continue
        values=dict(re.findall(r'([a-z0-9_]+)=([^ ]+)',e))
        if values.get('backend') not in ('CPU','GLES'):
            continue
        def num(k):
            v=values.get(k,'')
            return int(v) if re.fullmatch(r'\d{1,12}',v) else None
        avg=num('avg_us')
        low=num('low1_fps10')
        rows.append([e[:19],values['backend'],num('frames'),round(1e6/avg,2) if avg else None,
                     low/10 if low is not None else None]+[num(k) for k in fields[2:] if k!='low1_fps10'])
    if not rows:
        return '<p>Итоговых записей BENCH нет. Регистрация GPU не подтверждает выполнение команд GLES.</p>'
    metrics=['UTC','Кадры','FPS по работе','1% low по работе','Среднее, мкс','Min','P50','P95','P99','Max',
             'Пропуски','Подготовка, мкс','Отрисовка, мкс','Копия, мкс','CPU %','RSS КиБ']
    columns=[[row[0],*row[2:]] for row in rows]
    return table(['Показатель',*[r[1] for r in rows]],zip(metrics,*columns))+(
        '<p>Кадровые времена указаны в микросекундах. BENCH объединяет десять сцен без пауз ограничения частоты. Столбец «Копия» включает синхронизацию и чтение. '
        'Наличие GLES само по себе не устанавливает тип рендерера.</p>')

def chart_data(data):
    labels={
        'Температура, °C':(['big','mid','little','g3d','isp','tpu'],1000),
        'Аккумулятор, °C':(['dC'],10),
        'Заряд, %':(['battery'],1),
        'Напряжение, мВ':(['mV'],1),
        'Ток, мА':(['mA'],1),
        'Расчётная мощность АКБ, мВт':(['mW','avg10','avg30','avg60'],1),
        'Частота GPU, МГц':(['gpu_MHz'],1),
        'Загрузка GPU, %':(['gpu_busy'],1),
        'CPU, %':(['cpu'],1),
        'Частоты CPU, МГц':(['MHz'],1),
        'Простой CPU, %':(['idle'],1),
        'GPU jobs · накопительно':(['jobs'],1),
        'Phoc · активные окна FPS':(['desktop_fps10'],10),
        'Интервалы flip · мс':(['desktop_p50','desktop_p95','desktop_p99'],1000),
        'Доставка · мс':(['desktop_dispatch_lag_us','desktop_submit_flip_us'],1000),
        'DRM в секунду':(['commits','flips'],1),
        'Диагностика · % одного CPU':(['supervisor','logger','input','power','usb'],10),
        'Нагрузка процессов · % одного CPU':(['phoc','phosh','kgx','firefox'],10),
        'Защита · причина возврата':(['reason','limited','level'],1),
        'Нагрев · °C/с':(['slope'],1000),
        'Ошибки CPUFreq и маска ограничений':(['errors','mask'],1),
        'FPS интерфейса':(['fps10'],10),
        'Время кадра интерфейса, мс':(['render_us'],1000),
        'Частота ввода, Гц':(['hz'],1),
        'Доступно, МиБ':(['available_kB'],1024),
        'Активность ограничений':(['eco','limited','cooling'],1),
    }
    def series(name):
        for d in data:
            v=d.get(name)
            if name=='mW' and name not in d and all(isinstance(d.get(k),int) for k in ['mV','mA']):
                v=round(d['mV']*d['mA']/1000)
            yield v
    def channel(v,scale):
        return round(v/scale,3) if isinstance(v,int) and abs(v)<2**52 else None
    charts={}
    for title,(keys,scale) in labels.items():
        channels={}
        for name in keys:
            values=list(series(name))
            if name in ('cpu','MHz','idle'):
                for i in range(8):
                    channels[name+str(i)]=[channel(v[i],scale) if isinstance(v,list) and i<len(v)
                                          else None for v in values]
            else:
                channels[name]=[channel(v,scale) for v in values]
        charts[title]={k:v for k,v in channels.items() if any(x is not None for x in v)}
    zones=sorted({k for d in data for k in d.get('thermal_detail',{})})
    for i in range(0,len(zones),8):
        charts['Зоны thermal_zone · °C · группа '+str(i//8+1)]={
            key:[channel(d.get('thermal_detail',{}).get(key),1000) for d in data]
            for key in zones[i:i+8]}
    return {'t':[d['uptime_ms'] for d in data],'charts':charts}

def histogram(data):
    # These are last-frame samples carried by heartbeats, not all frame submissions.
    times=[d['render_us']/1000 for d in data if isinstance(d.get('render_us'),int) and d['render_us']>0]
    if not times:
        return '<p>Нет данных.</p>'
    bounds=[0,16.67,33.33,50,67,100,float('inf')]
    rows=[]
    for lo,hi in zip(bounds,bounds[1:]):
        count=sum(lo<=t<hi for t in times)
        label=f'{lo:g}…{hi:g}' if hi<float('inf') else f'≥ {lo:g}'
        rows.append(f'<label>{label} мс <meter min="0" max="{len(times)}" value="{count}"></meter> {count}</label>')
    return '<p>Выборка последнего кадра из каждого отчёта. Одинаковые кадры могут повторяться.</p>'+''.join(rows)

# Only this fixed script is allowed by CSP. Device strings are escaped HTML.
JS="""
const {t,charts}=JSON.parse(document.getElementById('stats').textContent);
const section=document.querySelector('#graphs'), range=document.querySelector('#pos');
function add(tag,p,text){const n=document.createElement(tag);n.textContent=text;p.append(n);return n}
const palette=['#72eddd','#fdbd57','#ad9eff','#f77e8a','#8fcaff','#d2f675','#ffc6fb','#8ce29b'];
const panels=[];
for(const [title,channels] of Object.entries(charts)){
 const a=add('article',section,'');
 add('h3',a,title);
 const names=Object.keys(channels);
 if(!names.length){add('p',a,'Нет данных');continue}
 const c=add('canvas',a,'');c.width=640;c.height=200;
 const g=c.getContext('2d'), labels=[];
 let min=Infinity,max=-Infinity;
 names.forEach((k,j)=>{
   for(const v of channels[k])if(v!=null){min=Math.min(min,v);max=Math.max(max,v)}
   const label=add('span',a,k);label.style.color=palette[j];labels.push(label);
 });
 add('small',a,'Мин. '+min+' · макс. '+max);
 const width=Math.max(1,t.at(-1)-t[0]), x=i=>4+631*(t[i]-t[0])/width;
 const y=v=>min===max?100:190-180*(v-min)/(max-min);
 g.strokeStyle='#395569';g.lineWidth=1;
 for(let i=0;i<5;i++){g.beginPath();g.moveTo(4,10+i*45);g.lineTo(636,10+i*45);g.stroke()}
 names.forEach((k,j)=>{
   g.strokeStyle=palette[j];g.lineWidth=2;
   g.beginPath();
   let drawing=false;
   channels[k].forEach((v,i)=>{
     if(v==null){drawing=false;return}
     if(!drawing||t[i]-t[i-1]>2500){g.moveTo(x(i),y(v));g.lineTo(x(i)+1,y(v))}
     else g.lineTo(x(i),y(v));
     drawing=true;
   });
   g.stroke();
 });
 const cache=g.getImageData(0,0,640,200);
 panels.push(i=>{
   g.putImageData(cache,0,0);
   g.strokeStyle='#eee';g.lineWidth=1;g.beginPath();g.moveTo(x(i),0);g.lineTo(x(i),200);g.stroke();
   names.forEach((k,j)=>labels[j].textContent=k+' '+(channels[k][i]??'—'));
 });
 c.onpointermove=e=>{
   const rect=c.getBoundingClientRect(),target=t[0]+width*((e.clientX-rect.left)*640/rect.width-4)/631;
   let l=0,h=t.length-1;
   while(l<h){const m=(l+h)>>1;if(t[m]<target)l=m+1;else h=m}
   show(l&&target-t[l-1]<t[l]-target?l-1:l);
 };
}
function show(i){
 range.value=i;document.querySelector('#clock').textContent=(t[i]/1000).toFixed(3)+' с';
 panels.forEach(p=>p(i));
}
if(t.length){range.max=t.length-1;range.oninput=()=>show(+range.value);show(t.length-1)}
else range.disabled=true;
"""

CSS="""
:root{color-scheme:dark;--mint:#71e6d4}
body{max-width:1180px;margin:32px auto;background:#090f15;color:#e1f1fa;font:16px/1.5 system-ui;padding:16px}
h1,h2,output{color:var(--mint)}h1{letter-spacing:-.035em}h2{margin-top:2em}h3{font-size:1em;margin:0}
section{display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(min(320px,100%),1fr))}
article,pre,figure,nav,.scroll{background:#14222e;padding:16px;border-radius:16px;overflow-wrap:anywhere;margin:0}
canvas{display:block;width:100%;margin:12px 0;cursor:crosshair;touch-action:pan-y}
span,small{font:14px monospace;display:inline-block;margin-right:12px}small{color:#c1d2df;display:block;margin-top:10px}
pre,.scroll{white-space:pre-wrap;max-height:480px;overflow:auto}pre{font-size:14px}
nav{display:flex;position:sticky;top:0;gap:14px;z-index:1}input{flex:1;min-width:60px;accent-color:var(--mint)}
table{border-collapse:collapse;width:100%;text-align:left}td,th{border-bottom:1px solid #374f61;padding:8px;min-width:65px}
th{color:var(--mint)}td{max-width:320px}label{display:block}meter{width:40%}
.gallery{grid-template-columns:repeat(auto-fill,minmax(190px,1fr))}
figure{text-align:center;padding:8px}img{max-width:100%}figcaption{font-size:14px;padding:6px}
"""

SCHEMA32={
 'budget':'us supervisor logger input power usb opp_mask min_Hz max_Hz active busy_ns jobs ram_KiB mv ma cooling gpu_MHz busy batt hz',
 'thermal':'us level cause errors slope mode cap0 cap4 cap6 sched cpu_us lost hz contacts batt peak gpu limited reason invalid',
 'flight':'us big mid little gpu little_MHz mid_MHz big_MHz gpu_Hz level slope cause cpu0 cpu1 cpu2 cpu3 cpu4 cpu5 cpu6 cpu7',
 'leaders':'pid1 ticks1 name1 unit1 pid2 ticks2 name2 unit2 pid3 ticks3 name3 unit3 process1 thread1 delta1 process2 thread2 delta2 truncated us',
 'boot':'phase stable mask sensor_us big gpu stop phoc phosh fault',
 'limits':'mask limited reason sensor_us',
 'kms':'us commits rejected flips renderer draws gl_commits',
 'motion':'start us snapshots width height scale ended',
 'frame':'us renderer flips samples fps10 p50 p95 p99 missed60 submit_flip_us dispatch_lag_us configure ack prime_ok prime_fail fourcc modified seq touch_flip_us period_us',
 'lat':'seq event libinput wl_touch press commit submit flip',
 'counters':'jobs busy_ns delta_ns',
 'state':'gpu_mode status jobs MHz busy peak_mC available_KiB limited',
 'tasks':' '.join(p+'_'+s for p in ('phoc','phosh','firefox','kgx') for s in ('permille','rss_KiB','thread_permille')),
 'proof':'jobs_before jobs_after frames',
 'sched':'iowait_ticks context_switches phoc_cpu phoc_vol phoc_invol phoc_io_ticks phosh_cpu phosh_vol phosh_invol phosh_io_ticks',
 'worst':'pid layer serial sent ack commit',
 'pending':' '.join(k+str(n) for n in range(3) for k in ('pid','layer','serial','sent','ack'))+' us',
 'layer':'pid layer serial sent ack commit'
}
RENDER32={0:'N/A',1:'Pixman',2:'GLES Panfrost G78',3:'GL без подтверждения G78'}
STATUS32={-1:'—',0:'проба GLES пройдена',10:'тест GLES',21:'нет доступного Panfrost 0x9202',22:'нет счётчика jobs',23:'ошибка EGL/GLES, jobs или readback',24:'software GL',25:'GBM LINEAR',26:'импорт DMA-BUF',27:'повтор Phoc в Pixman',28:'нет файла результата',77:'нет допуска по датчикам'}
if __package__:
    from .gpu_report import REASONS as GPU_REASONS
else:
    from gpu_report import REASONS as GPU_REASONS
STATUS32.update({n:v for n,v in GPU_REASONS.items() if n>=21})

def perf32(event):
    if event.get('source')!='performance':return
    p=event.get('text','').split()
    if len(p)<3 or p[0]!='N32' or p[1] not in SCHEMA32:return
    keys=SCHEMA32[p[1]].split()
    if len(p)!=2+len(keys) or not all(re.fullmatch(r'-?[0-9]{1,20}',x) for x in p[2:]):return
    return dict(kind=p[1],utc=event.get('utc'),**dict(zip(keys,map(int,p[2:]))))
def composition33(rows):
    # N32 state precedes its frame. Never credit probe jobs to Phoc.
    state=prev=None
    dj=df=intervals=0
    for r in rows:
        if r['kind']=='state':
            state=r
        if r['kind']!='frame':continue
        if (r['renderer']!=2 or not state or state['status']!=0 or
            state['gpu_mode']!=1 or state['jobs']<0):
            state=prev=None
            continue
        current=(r['us'],r['flips'],state['jobs'])
        if prev and all(a>=b for a,b in zip(current,prev)) and current[0]>prev[0]:
            if current[1]>prev[1]:
                intervals+=1
                df+=current[1]-prev[1]
                dj+=current[2]-prev[2]
        prev=current
        state=None
    return dict(intervals=intervals,jobs=dj,flips=df)
def units342(kmsg):
    # Only known service descriptions, never arguments, log bodies or environment.
    known=('Journal Service','Rebuild Hardware Database','Rebuild Journal Catalog',
           'Rule-based Manager for Device Events and Files','Coldplug All udev Devices',
           'Create System Users','Create System Files and Directories','User Login Management',
           'Nura hardware readiness','Nura Wayland desktop','Network Manager','Show Plymouth Boot Screen',
           'Network Time Synchronization','Network Name Resolution','Permit User Sessions',
           'D-Bus System Message Bus','Userspace Out-Of-Memory (OOM) Killer')
    start={};intervals=[]
    for line in kmsg.decode(errors='replace').splitlines():
        m=re.match(r'^\d+,\d+,(\d+),[^;]*;systemd\[1\]: (Starting|Finished|Started|Failed to start) (.*)$',line)
        if not m:continue
        name=m[3].rstrip('.')
        if name not in known:continue
        us=int(m[1])
        if m[2]=='Starting':start[name]=us
        else:
            a=start.pop(name,None)
            intervals.append(dict(service=name,start_us=a,end_us=us,status=m[2],
                                  elapsed_us=us-a if a is not None and a<=us else None))
    return intervals

def composition342(rows):
    # Only sample intervals strictly after a successful embedded probe.
    after=False;first=None;points=[];proof=False;prime=False;fallback=False;fault=False;seen=False
    for r in rows:
        kind=r['kind']
        if kind=='boot':
            seen=True;fault|=bool(r['fault'])
        if kind=='state':
            after=r['status']==0 and r['gpu_mode']==1 and r['jobs']>=0
            first={'jobs':r['jobs']} if after else None
        elif kind=='proof' and r['frames']==12 and r['jobs_after']-r['jobs_before']>=12:
            proof=True
        elif kind in ('frame','kms') and r['renderer'] in (1,3):
            fallback=True
        elif after and first is not None:
            if kind=='counters' and r['busy_ns']>=0:first['busy_ns']=r['busy_ns']
            if kind=='frame' and r['renderer']==2:
                prime|=r['prime_ok']>0
                first['flips']=r['flips']
            if kind=='kms' and r['renderer']==2 and 'flips' in first and 'busy_ns' in first:
                first.update({k:r[k] for k in ('us','draws','gl_commits','commits')})
                points.append(first)
                first=None
    keys=('jobs','busy_ns','flips','draws','gl_commits','commits')
    windows=sum(b['us']>a['us'] and all(b[k]>a[k]>=0 for k in keys) for a,b in zip(points,points[1:]))
    return dict(windows=windows,prime_seen=prime,probe_proof=proof,fallback=fallback,
                fault_monitor=seen,fault=fault,correlated=bool(windows and prime and proof and seen and not fault and not fallback))

def diagnosis342(gpu,rows,beats,status,phase):
    if any(r.get('fault') for r in rows if r['kind']=='boot'):return 'аппаратный GPU/MMU fault'
    if any(r.get('stop') for r in rows if r['kind']=='boot'):return 'защитный возврат при стабилизации'
    if status==77:
        raw=gpu.parts.get((0,0))
        if raw and 0 not in gpu.conflicts:
            import struct
            try:from .gpu_report import FIELDS
            except ImportError:from gpu_report import FIELDS
            a=dict(zip(FIELDS,struct.unpack('<33q',raw)))
            if a['test']==0 and a['code']==77 and not a['admitted'] and a['jobs0']==a['jobs1']==0:
                cause='активна защита' if a['limited'] else 'отказ допуска'
                big=next((r['big'] for r in beats if r.get('limited') and r.get('big')==a['soc_mC']),None)
                zone=f'CPU Big {big/1000:g} °C' if big is not None else f"SoC {a['soc_mC']/1000:g} °C"
                return f'{cause} · GPU-тест не начат · {zone} · jobs=0 · renderer и desktop не запускались'
        return 'защитная остановка GPU'
    if phase=='нет сведений' and not rows:return 'телеметрия запуска недоступна'
    return phase

def performance32(path,write,mode=None):
    rows=[];last={}
    if path.exists():
        with path.open('rb') as fp:
            for raw in fp:
                if b'"performance"' not in raw:continue
                try:r=perf32(json.loads(raw))
                except (ValueError,UnicodeError):continue
                if not r:continue
                k=r['kind']
                vals=list(r.values())[2:]
                if k!='state' and last.get(k)==vals:continue
                last[k]=vals
                rows.append(r)
    write('performance.json',json.dumps(rows,indent=1)+'\n')
    if mode=='power':return '<h2>Power · CPUFreq и температурная телеметрия</h2><p>Исходные samples сохранены в performance.json.</p>'
    def group(k):return [r for r in rows if r['kind']==k]
    frames=group('frame')
    def span(values,scale=1):
        v=[x/scale for x in values if x>=0]
        return f'{min(v):g}…{max(v):g}' if v else 'N/A'
    active=[r for r in frames if r['samples']]
    lines=['Данные ACM 00 · performance.json · интервалы по CLOCK_MONOTONIC',
           'Renderer: '+(' → '.join(dict.fromkeys(RENDER32.get(r['renderer'],'?') for r in frames)) or 'N/A'),
           'GPU: '+(' → '.join(dict.fromkeys(gpu_reason(r['status']) for r in group('state'))) or 'N/A'),
           f'Активных окон {len(active)} из {len(frames)}. Интервалы ≥500 мс исключены из FPS.',
           'Диапазон FPS '+span([r['fps10'] for r in active],10),
           'Время кадра по окнам, мс  '+ '   '.join(k+' '+span([r[k] for r in active],1000) for k in ('p50','p95','p99')),
           'Пропуски относительно 60 Гц (оценка) '+(str(sum(r['missed60'] for r in active)) if active else 'N/A'),
           'Submit → flip, мс '+span([r['submit_flip_us'] for r in frames if r['submit_flip_us']],1000),
           'Тест evdev → flip, мс '+span([r['flip']-r['event'] for r in group('lat') if r['event']],1000),
           'Задержка libinput, мс '+span([r['dispatch_lag_us'] for r in frames if r['dispatch_lag_us']],1000),
           'Максимальные configure → commit, мс '+span([r['commit']-r['sent'] for r in group('worst')],1000),
           'Интервал таймера Phoc, мс '+span([r['period_us'] for r in frames],1000),
           'Прирост busy time, мкс '+span([r['delta_ns'] for r in group('counters')],1000),
           'GPU jobs '+span([r['jobs'] for r in group('state')]),
           'PRIME ok / ошибки '+ ' / '.join(span([r[k] for r in frames]) for k in ('prime_ok','prime_fail'))]
    motion=group('motion')
    lines.append('DRM commits / отклонены '+span([r['commits'] for r in group('kms')])+' / '+span([r['rejected'] for r in group('kms')]))
    lines.append('Вызовы glDrawArrays в Phoc '+span([r['draws'] for r in group('kms')]))
    if motion:
        m=motion[-1]
        lines.append(f"GTK snapshots/s {1e6*m['snapshots']/max(1,m['us']-m['start']):.2f} · {m['width']}×{m['height']} scale {m['scale']}")
        windows=[r for r in frames if m['start']<=r['us']<=m['us']]
        kms=[r for r in group('kms') if m['start']<=r['us']<=m['us']]
        if len(kms)>1 and kms[-1]['us']>kms[0]['us']:
            a,b=kms[0],kms[-1]
            lines.append(f"Phoc DRM commit/s {1e6*(b['commits']-a['commits'])/(b['us']-a['us']):.2f} · после draw {b['gl_commits']-a['gl_commits']}")
        if len(windows)>1:
            a,b=windows[0],windows[-1]
            lines.append(f"DRM flip/s при движении {1e6*(b['flips']-a['flips'])/max(1,b['us']-a['us']):.2f} · пропуски 60 Гц ≈ {sum(r['missed60'] for r in windows)}")
    evidence=composition342(rows)
    write('composition.json',json.dumps(evidence,indent=2)+'\n')
    lines.append('G78 · одновременный прирост jobs, busy, draw, commits и flips · '+str(evidence))
    delta=composition33(rows)
    lines.append('Окна G78 с flip после пробы · '+(str(delta) if delta['intervals'] else 'нет данных'))
    lines.append('DRM FourCC / ненулевой modifier · '+(', '.join(sorted({f"{r['fourcc']:#x}/{r['modified']}" for r in frames if r['fourcc']})) or 'нет данных'))
    for p in ('phoc','phosh','firefox','kgx'):
        lines.append(p+' CPU % одного ядра '+span([r[p+'_permille'] for r in group('tasks')],10))
    return '<h2>Рабочий стол · DRM flip</h2><pre>'+html.escape('\n'.join(lines))+'</pre>'

def one(path,out,*,expected=None):
    # Never infer the mode from the output directory or from the number of marks.
    # Only the admission verifier supplies expected, after checking the wire.
    def unique_metadata(pairs):
        obj=dict(pairs)
        if len(obj)!=len(pairs):raise ValueError('duplicate metadata key')
        return obj
    if path.is_symlink() or path.parent.is_symlink() or out.is_symlink():
        raise ValueError('symlink refused')
    root=path.parent.parent
    if __package__:
        from .gpu_report import Capture
    else:
        from gpu_report import Capture
    gpu=Capture()
    requested=False
    context={}
    meta=root/'ni03.json'
    if meta.is_symlink():raise ValueError('symlink metadata')
    if meta.is_file():
        context=json.loads(meta.read_text(),object_pairs_hook=unique_metadata)
        if not isinstance(context,dict):raise ValueError('invalid metadata')
        if context:
            requested=context.get('release') in ('NI-03.3','NI-03.4','NI-03.4.1','NI-03.4.2','NI-03.5','NI-03.5.1','NI-03.5.2','NI-03.6','NI-03.6.1','NI-04.2','NI-04.3','NI-04.4','NI-04.4.1','NI-05.0','NI-05.1','NI-05.2') and context.get('mode') in ('probe','display','goff','gpu')
    if expected is not None and context!=expected:
        raise ValueError('metadata changed during replay')
    data,kmsg,shots,events,fb,times,summary=parse(path,gpu) if path.is_file() else parse_events([])
    out.mkdir(exist_ok=True)
    def write(name,b):
        f=out/name
        if f.is_symlink():raise ValueError('symlink refused')
        b=b.encode() if isinstance(b,str) else b
        if f.exists():
            if f.read_bytes()!=b:raise ValueError('refuse overwrite '+name)
            return
        with f.open('xb') as h:h.write(b);h.flush();os.fsync(h.fileno())
    write('phone-kmsg.txt',kmsg)
    write('usb-times.txt',''.join(' '.join(t)+'\n' for t in times))
    write('usb-summary.txt',summary+fb+'\n'+'\n'.join(events))
    for group,fields in GROUPS.items():
        keys=('utc beat uptime_ms status '+fields).split()
        if group=='power' and summary.startswith('NI-03 '):
            keys.append('pm_detail')
        write(group+'-report.json',json.dumps([{k:r.get(k) for k in keys} for r in data],indent=2)+'\n')
    write('driver-report.json',json.dumps([{k:d[k] for k in
        ('beat','utc','thermal_detail','drivers','pm_detail') if k in d} for d in data],indent=2)+'\n')
    (out/'screenshots').mkdir(exist_ok=True)
    if (out/'screenshots').is_symlink():raise ValueError('symlink refused')
    gallery=''
    for i,(ts,b) in enumerate(shots):
        write(f'screenshots/{i:05}.png',b)
        gallery+=f'<figure><img loading="lazy" width="180" height="400" alt="RAM" src="data:image/png;base64,{base64.b64encode(b).decode()}"><figcaption>{escape(ts[11:19])} UTC</figcaption></figure>'
    last=None
    for d in data:
        keys='app respawns limited errors dropped tx_errors reason eco cooling backend gpu_state bench fg aafv'
        state=tuple(d.get(k) for k in keys.split())
        if state!=last:
            reason=d['reason']
            event=' '.join(f'{k}={v}' for k,v in zip(keys.split(),state) if v is not None)
            events.append(d['utc']+' '+event+' · '+session_reason(reason))
            last=state
    kernel=kmsg.decode(errors='replace').splitlines()
    errors='\n'.join(t[:500] for t in kernel if re.match('^[0-4],',t))
    driver=re.compile(r'panfrost|gpu|mmu|drm|decon|dsi|fbdev|fts|wakeup|thermal|battery|max17|max77|nura|gs101|fault|hang|pm:',re.I)
    diagnostics='\n'.join(line for line in kernel if driver.search(line))
    pm=next((d['pm_detail'] for d in reversed(data) if 'pm_detail' in d),{})
    devices=next((d['drivers'] for d in reversed(data) if 'drivers' in d),[])
    observed=evidence(data,events,kernel)
    write('observations.json',json.dumps(observed,ensure_ascii=False,indent=2)+'\n')
    gpu_events=[line for line in events if ' GPU ' in line or ' BENCH ' in line]
    gauge=table(['Поле PM','Последнее значение'],pm.items()) if pm else '<p>Нет данных</p>'
    extra=''
    for name in ['transition.log','stop.txt','reason-before.log','reason-return.log','reasons-complete.log','result.txt','return.log','desktop.log']:
        p=root/name
        if p.is_file() and not p.is_symlink():
            if name=='desktop.log':
                with p.open('rb') as stream:
                    extra+='\ndesktop.log\n'+stream.read(4096).decode(errors='replace')+'\n'
                continue
            text=p.read_text(errors='replace')
            if name=='return.log':
                events.extend(text.splitlines())
            else:
                extra+=text[:2000]+'\n'
    digest=base64.b64encode(hashlib.sha256(JS.encode()).digest()).decode()
    status=-1
    parsed=[]
    def collect(name,raw):
        nonlocal status
        if name=='performance.json':
            parsed.extend(json.loads(raw))
            for row in parsed:
                if row['kind']=='state' and row['status']!=-1:status=row['status']
        write(name,raw)
    perf=performance32(path,collect,context.get('mode'))
    reasons=sorted({r.get('reason') for r in data if isinstance(r.get('reason'),int) and r['reason']})
    android_ok=(root/'result.txt').is_file() and not (root/'result.txt').is_symlink()
    if context.get('release') in ('NI-03.6.1','NI-04.2','NI-04.3','NI-04.4','NI-04.4.1','NI-05.0','NI-05.1','NI-05.2') and context.get('mode')=='power':
        android_ok=android_ok and not (root/'stop.txt').exists() and bool((root/'result.txt').read_text().strip())
    phase='нет сведений'
    for line in extra.splitlines():
        if 'NI031 ERROR' in line:
            match=re.search('stage=([a-zA-Z0-9]+)',line)
            if match:
                stage=match[1]
                phase={'Receive':'передача','SHA256':'проверка SHA256','Cooling':'температурная защита',
                       'Loop':'монтирование','SquashFS':'монтирование','OverlayFS':'монтирование',
                       'Systemd':'userspace','Compositor':'композитор','Phosh':'композитор'}.get(stage,stage)
    if status>=128:phase='авария GPU-процесса'
    elif status in (124,125):phase='тайм-аут или отказ timeout'
    elif status>0 and status!=10:phase='ошибка процесса пробы GPU'
    elif 'ThermalAdmission' in extra:phase='защитная остановка до готовности оболочки'
    elif status==0 and phase=='нет сведений':phase='проба завершена'
    if 3 in reasons or 4 in reasons:phase='температурная защита'
    phase=diagnosis342(gpu,parsed,data,status,phase)
    if __package__:from .diagnosis35 import outcome,enrich
    else:from diagnosis35 import outcome,enrich
    mode=context.get('mode','') if isinstance(context,dict) else ''
    result=outcome(data,parsed,status,mode)
    if result and status!=77:phase=result
    elif mode in ('goff','gpu','safe','software') and phase=='проба завершена':phase='Причина возврата не установлена'
    services=units342(kmsg)
    write('startup-units.json',json.dumps(services,indent=2)+'\n')
    if services:
        perf+='<details><summary>systemd · интервалы из kmsg</summary><table>'
        for r in services:
            ms=f"{r['elapsed_us']/1000:.1f} мс" if r['elapsed_us'] is not None else '—'
            perf+=f"<tr><td>{r['service']}</td><td>{r['status']}</td><td>{ms}</td></tr>"
        perf+='</table></details>'
    gpu_html=gpu.export(write,kmsg,requested or b'nura-gles[' in kmsg,status)
    if __package__:from .stability351 import evidence as evidence351,compact,wire_records,power_result,native_limits
    else:from stability351 import evidence as evidence351,compact,wire_records,power_result,native_limits
    policy351,life351=wire_records(path)
    if __package__:from .diagnosis35 import termination
    else:from diagnosis35 import termination
    ending=termination(life351,(root/'collector-failed').exists(),kernel)
    if ending['code']!='unknown' and status!=77:
        phase=ending['description']
    write('cpufreq-operations.json',json.dumps(policy351,indent=2)+'\n')
    write('lifecycle.json',json.dumps(life351,indent=2)+'\n')
    merged=evidence351(out,android_ok,mode)
    write('stability.json',json.dumps(merged,ensure_ascii=False,indent=2)+'\n')
    if mode=='power':
        write('power-probe.json',json.dumps(power_result(policy351,life351,parsed,android_ok,context.get('release') in ('NI-03.5.2','NI-03.6','NI-03.6.1','NI-04.2','NI-04.3','NI-04.4','NI-04.4.1','NI-05.0','NI-05.1','NI-05.2'),context.get('release') in ('NI-03.6','NI-03.6.1','NI-04.2','NI-04.3','NI-04.4','NI-04.4.1','NI-05.0','NI-05.1','NI-05.2'),native=native_limits(context.get('release'))),indent=2)+'\n')
        if __package__:from .power352 import summary as power_summary,compact as power_compact
        else:from power352 import summary as power_summary,compact as power_compact
        power_out=power_summary(out,android_ok,context.get('release') in ('NI-03.5.2','NI-03.6','NI-03.6.1','NI-04.2','NI-04.3','NI-04.4','NI-04.4.1','NI-05.0','NI-05.1','NI-05.2'),context.get('release') in ('NI-03.6','NI-03.6.1','NI-04.2','NI-04.3','NI-04.4','NI-04.4.1','NI-05.0','NI-05.1','NI-05.2'),release=context.get('release'))
        write('power-summary.json',json.dumps(power_out,indent=2)+'\n')
        phase='Power Probe '+power_out['power_state']+' · '+power_out['cpufreq']
        gpu_html=''
    if merged['gpu_state']=='INTERRUPTED':phase='GPU Probe INTERRUPTED; last confirmed '+str(merged['last_confirmed_test'])
    if ending.get('initiator') or ending['code']=='kernel':phase=ending['description']
    outcome=dict(termination=ending,android_verified=android_ok,phase=phase,gpu_status=status,session_reasons=reasons,gpu_state=merged['gpu_state'],jobs_at_least=merged['jobs_at_least'],last_confirmed_test=merged['last_confirmed_test'],cpufreq=merged['cpufreq'],reset_origin=merged['reset_origin'])
    if mode=='power':outcome.update(power_out,power_status=status,gpu_status=-1)
    write('session-status.json',json.dumps(outcome,ensure_ascii=False,indent=2)+'\n')
    try:
        headline='Возврат Android '+('подтверждён' if android_ok else 'не подтверждён')+' · '+phase+' · GPU '+merged['gpu_state']+' · exit '+str(status)

        if mode=='power':headline=power_compact(power_out)
        report_summary=power_compact(power_out) if mode=='power' else compact(merged)
        payload=escape(json.dumps(chart_data(enrich(data,parsed)),separators=(',',':')))
        title='Nura / '+summary.split()[0]
        write('session-report.html',f"""<!doctype html><html lang="ru"><meta charset=utf-8>
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'sha256-{digest}'; base-uri 'none'">
<title>{title}</title><style>{CSS}</style>
<h1>{title}</h1><h2>{escape(headline)}</h2><pre>{escape(summary+extra)}</pre>
<h2>Что зафиксировано</h2>{evidence_section(observed)}
<h2>Сравнение Android</h2>{compare_android(root)}
<pre>{escape(report_summary)}</pre>{gpu_html}
{perf}
<h2>Телеметрия</h2><p>Для Phoc показаны только окна с интервалами flip. Пустое окно не означает 0 FPS. Уровни 0–3 соответствуют NORMAL, WARM, THROTTLE и CRITICAL. Причина 6 объединяет несколько видов защиты.</p>
<p>Выберите время ползунком или проведите по графику. Ось X показывает секунды работы Linux.
Ток и мощность со знаком датчика. Мощность рассчитана по напряжению и току АКБ.
Отсутствующие показания не заменяются нулём. Дополнительные асинхронные показания thermal_zone
привязаны к последнему принятому отчёту. Точное время приёма смотрите в разделе событий.</p>
<nav><label for="pos">Linux</label><input id="pos" type="range" min="0" step="1"><output id="clock">—</output></nav>
<section id="graphs"></section><noscript>Для графиков нужен JavaScript в локальном браузере.</noscript>
<h2>Распределение времени кадра</h2>{histogram(data)}
<h2>Сравнение CPU и GLES</h2>{paced_table(events)}{benchmarks(events)}{scene_table(events)}
<h2>GPU и графический backend</h2><pre>{escape(chr(10).join(gpu_events) or "Нет данных")}</pre>
<h2>Контроллер питания</h2><p>Поле raw содержит сырое значение регистра. Реальный возраст аккумулятора неизвестен.
Величины с суффиксом _mah, _ma и _mv указаны в мА·ч, мА и мВ. Пределы и целевые значения не показывают фактический ток заряда.</p>{gauge}
<h2>Хронология · UTC</h2><p>backend 0 — CPU, 1 — GLES. gpu_state 0 — ожидание, 1 — работа, 2 — успешно, 3 — ошибка, 4 — программный рендерер, 5 — отмена.</p>
<pre>{escape(chr(10).join(sorted(events)))}</pre>
<h2>Кадры из RAM</h2><section class="gallery">{gallery or "Полных кадров нет"}</section>
<h2>Предупреждения и ошибки ядра</h2><pre>{escape(errors or "Нет данных")}</pre>
<h2>Последний снимок состояния шин</h2><pre>{escape(chr(10).join(devices) or "Нет данных")}</pre>
<h2>Драйверы и питание</h2><pre>{escape(diagnostics or "Нет данных")}</pre>
<h2>Fastboot</h2><pre>{escape(fb)}</pre>
<div id="stats" hidden>{payload}</div><script>{JS}</script></html>""")
    except Exception as exc:
        print('HTML недоступен',type(exc).__name__)
        return
    print(summary,out/'session-report.html')

def report(run):
    paths=sorted(run.glob('*/events.jsonl'))
    if not paths:
        if not (run/'stop.txt').is_file():raise ValueError('no sessions')
        paths=[run/'partial/events.jsonl']
    for path in paths:
        out=run if len(paths)==1 else path.parent
        # Keep earlier NI-01 extracts untouched. Reading a legacy run writes into
        # a separate sibling subdirectory inside the specified working copy.
        old=out/'session-report.html'
        if old.is_file() and not old.is_symlink() and 'Сеанс NI-01' in old.read_text()[:2000]:
            out=out/'analysis-ni02'
        one(path,out)
if __name__=='__main__':
    import sys
    os.umask(0o077);report(Path(sys.argv[1]))
