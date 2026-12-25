"""Bounded NI-03.4 synthetic offscreen captures. All wire data is untrusted."""
import hashlib, html, io, json, re, struct, zlib
from PIL import Image
FIELDS = ('test stage frame code fbo format checker0 checker_crc egl gl jobs0 jobs1 '
          'busy0 busy1 MHz soc_mC batt_dC limited admitted x y expected actual channel '
          'delta mismatches maximum inside background slot crc elapsed_us fbo_index').split()
REASONS = {
 0:'OK',10:'Выполняется',21:'Нет DRM Panfrost G78',22:'Нет счётчика jobs',
 23:'Неполный тест',24:'Программный GL',25:'GBM LINEAR',26:'Импорт DMA-BUF',
 27:'Повторный запуск Pixman',28:'Запись результата в RAM',31:'DRM',
 32:'GBM device',33:'EGL display',34:'eglInitialize',35:'eglBindAPI',
 36:'EGL surfaceless',37:'eglChooseConfig',38:'eglCreateContext',
 39:'eglMakeCurrent',40:'GL renderer',41:'Вершинный шейдер',42:'Фрагментный шейдер',
 43:'Линковка программы',44:'Текстура FBO',45:'Неполный FBO',46:'Загрузка текстуры',
 47:'Настройка GL',48:'Дополнительный шейдер',49:'Смена программы',
 51:'Привязка FBO',52:'glClear',53:'Атрибуты вершин',54:'glDrawArrays',
 55:'glFinish',56:'glReadPixels',57:'Расхождение пикселей',58:'Недостаточно jobs',
 61:'Запись GBM',62:'Экспорт DMA-BUF',63:'Чтение GBM',64:'Содержимое DMA-BUF',
 65:'PRIME render',66:'Формат',67:'Linear layout',68:'DMA-BUF fd/размер',69:'DMA-BUF SYNC END',
 70:'Освобождение',71:'EGLImage GLES',72:'Проверка квадрантов',73:'Нет GS101 DRM',
 74:'PRIME caps',75:'PRIME import',76:'AddFB2',78:'Supervisor',79:'Atomic TEST_ONLY недоступен или отклонён',
 77:'Защитный останов',124:'Тайм-аут пробы'}
STAGES='ABBBBBCDEEF'+'G'*12+'H'
PACKET=re.compile(rb'G33 ([0-9]{1,2}) ([0-9]{1,2}) ([0-9a-f]{8}) ([0-9a-f]{1,8192})')
def rgba(n):
    return list((n&0xffffffff).to_bytes(4,'little'))
def reference(t,x,y):
    if t<=5:
        c=(0,0,0xff0000,0xff00,0xff,0xffffff)[t]
        return (c>>16,c>>8&255,c&255,255)
    if t==23:return (x,y,x^y,255)
    if y<8 or 2*abs(x-127.5)+(y+.5)>=248:return (9,15,21,255)
    if t==7:
        b=(y-7.5)/240
        g=(x-7.5)/240-b/2
        return tuple(int(255*v+.5) for v in (1-g-b,g,b))+(255,)
    if t==10:return (132,7,10,191)
    v=[0,0,0,255]
    v[(t-11)%3 if t>=11 else 0]=86 if t==9 and ((x-8)//60+(y-8)//60)%2 else 255
    return tuple(v)
def compare(raw,t):
    assert len(raw)==262144 and 1<=t<=23
    expected=bytearray();diff=bytearray();peak=bad=outside=masked=0
    first=None
    for i,actual in enumerate(struct.iter_unpack('4B',raw)):
        y,x=divmod(i,256)
        ref=reference(t,x,y);expected.extend(ref)
        ds=[abs(a-b) for a,b in zip(ref,actual)]
        v=max(ds)
        # Red = largest channel error. Blue = alpha error.
        diff.extend((v,0,ds[3]))
        if 11<=t<=22 and (abs(2*abs(2*x-255)+2*y+1-496)<5 or abs(2*y-15)<3):
            masked+=1
            continue
        peak=max(v,peak)
        limit=0 if t==23 else 2
        if v>limit:
            bad+=1
            outside+=not(6<=t<=22 and y>=8 and 2*abs(x-127.5)+y+.5<248)
            if first is None:
                j=next(j for j,d in enumerate(ds) if d>limit)
                first=dict(x=x,y=y,expected=ref,actual=actual,channel=j,delta=ds[j])
    return bytes(expected),bytes(diff),dict(mismatches=bad,maximum=peak,inside=bad-outside,
                                           background=outside,masked=masked,first=first)
def png(raw,mode):
    b=io.BytesIO()
    Image.frombytes(mode,(256,256),raw).transpose(Image.Transpose.FLIP_TOP_BOTTOM).save(b,format='PNG')
    return b.getvalue()
class Capture:
    def __init__(self):
        self.parts={};self.conflicts=set();self.bad=0;self.duplicates=0
    def feed(self,row):
        m=PACKET.fullmatch(row)
        if not m:self.bad+=1;return
        i,j=int(m[1]),int(m[2])
        if i>30 or (i==29 and j>=40) or (i!=30 and j>=64) or (i<24 and j) or len(m[4])!=(1024 if i==30 else 768 if i==29 else 528 if i<24 else 336 if i==28 else 8192):
            self.bad+=1;return
        body=bytes.fromhex(m[4].decode('ascii'))
        if zlib.crc32(body)^(i<<16)^j!=int(m[3],16):self.bad+=1;return
        key=(i,j)
        if key in self.parts:
            if self.parts[key]!=body:self.conflicts.add(i)
            else:self.duplicates+=1
        else:self.parts[key]=body
    def export(self,write,kmsg=b'',requested=False,status=-1):
        if not (self.bad or self.parts or requested):return ''
        samples=[sample341(j,body) for (i,j),body in sorted(self.parts.items())
                 if i in (29,30) and i not in self.conflicts]
        if samples:
            write('startup.json',json.dumps(samples,indent=2)+'\n')
        if samples and not requested and not any(i<29 for i,j in self.parts):
            return timeline342(samples,kmsg)+startup_table(samples)
        records=[];frames={};cells=[];table=[]
        for i in range(24):
            if (i,0) not in self.parts or i in self.conflicts:continue
            r=dict(zip(FIELDS,struct.unpack('<33q',self.parts[i,0])))
            if r['test']!=i or r['stage']!=ord(STAGES[i])-64:
                self.bad+=1;continue
            r['phase']=STAGES[i];r['reason']=REASONS.get(r['code'],'Unknown')
            r['format_name']='XRGB8888 → RGBA8' if i==23 else 'RGBA/UNSIGNED_BYTE' if i else 'setup'
            if r['channel']>=0:
                r['expected_rgba']=rgba(r['expected']);r['actual_rgba']=rgba(r['actual'])
            for k in ('busy','jobs'):
                r[k+'_delta']=r[k+'1']-r[k+'0'] if 0<=r[k+'0']<=r[k+'1'] else None
            records.append(r)
            table.append(f"<tr><td>{r['phase']} {i}</td><td>{r['reason']}</td><td>{r['mismatches']}</td><td>{r['jobs_delta']}</td><td>{r['busy_delta']}</td><td>{r['MHz']}</td><td>{r['soc_mC']}</td></tr>")
        for slot in range(4):
            key=24+slot
            meta=next((r for r in records if r['slot']==slot and r['test']>=1 and
                       (r['code'] in (57,64) if not slot else r['test']==10+slot)),None)
            missing=[j for j in range(64) if (key,j) not in self.parts]
            if len(missing)==64 and not meta:continue
            state=frames[slot]=dict(missing=missing,complete=False)
            if missing or not meta or key in self.conflicts:continue
            raw=b''.join(self.parts[key,j] for j in range(64))
            if zlib.crc32(raw)!=meta['crc']:
                self.bad+=1;state['crc_error']=True;continue
            t=meta['test'];name=('failure','red','green','blue')[slot]
            expected,diff,stats=compare(raw,t)
            state.update(complete=True,test=t,sha256=hashlib.sha256(raw).hexdigest(),host=stats,
                         agrees=all(stats[k]==meta[k] for k in ('mismatches','maximum','inside','background')))
            data={'actual.rgba':raw,'actual.png':png(raw,'RGBA'),'expected.png':png(expected,'RGBA'),
                  'difference.png':png(diff,'RGB')}
            for file,b in data.items():
                write('gpu-'+name+'-'+file,b)
                if slot==0 or (slot==1 and not any(r['code'] in (57,64) for r in records)):
                    write('gpu-'+file,b)
            pics=''.join(f'<figure><img width="256" height="256" src="gpu-{name}-{f}.png"><figcaption>{label}</figcaption></figure>' for f,label in [('expected','Ожидалось'),('actual','Прочитано'),('difference','Модуль разности')])
            cells.append(f'<h2>{STAGES[t]} · тест {t}</h2><div>{pics}</div><pre>{html.escape(json.dumps(stats,ensure_ascii=False,indent=1))}</pre>')
        stages={s:[r['code'] for r in records if r['phase']==s] for s in 'ABCDEFGH'}
        phase={s:('FAIL' if any(v) else 'PASS' if len(v)==STAGES.count(s) else 'INCOMPLETE' if v else 'NOT OBSERVED') for s,v in stages.items()}
        gl=[x.partition(']: ')[-1][:512] for x in kmsg.decode(errors='replace').splitlines() if 'nura-gles[' in x and ']: ' in x]
        marks=[dict(index=j,**dict(zip(HFIELDS,struct.unpack('<21q',self.parts[28,j]))))
               for j in range(64) if (28,j) in self.parts and 28 not in self.conflicts]
        last,details=diagnostic34(marks,records,status)
        if records and records[0]['code']==77 and not records[0]['admitted']:
            phase['A']='NOT STARTED'
            last='Защитный отказ до инициализации renderer'
            details='<p>'+last+'</p>'+details
        d=dict(marks=marks,last=last,process_status=status,stages=phase,records=records,frames=frames,invalid_packets=self.bad,
               duplicates=self.duplicates,conflicts=sorted(self.conflicts),gl=gl[:10],
               origin='bottom-left',channels='RGBA8',triangle_centroid=[128,88],probe_only=True)
        write('gpu-diagnostics.json',json.dumps(d,ensure_ascii=False,indent=2)+'\n')
        summary=' · '.join(k+' '+v for k,v in phase.items())
        header=f'<h2>GPU · offscreen</h2><p>{summary}</p><p>Полных кадров {sum(f["complete"] for f in frames.values())}. Повреждённых пакетов {self.bad}. Конфликты {sorted(self.conflicts)}.</p>'
        if samples:
            header+=timeline342(samples,kmsg)+startup_table(samples)
        write('gpu-comparison.html','''<!doctype html><html lang="ru"><meta charset=utf-8>
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self'; style-src 'unsafe-inline'">
<title>Nura · GPU</title><style>body{margin:4%;background:#102129;color:#e9fbff;font:16px system-ui}div{display:flex;flex-wrap:wrap}figure{margin:6px}td,th{padding:6px;border-bottom:1px solid #426169}pre{white-space:pre-wrap}</style>'''+header+details+
        '<p>PNG показаны верхней строкой вверх. В RGBA и координатах OpenGL начало внизу слева. Красный показывает максимум |Δ|, синий — |Δα|. Статистика G исключает исходную маску границы. Проверка композитора выполняется отдельно.</p><pre>'+html.escape('\n'.join(gl[:10]))+'</pre>'+
        ''.join(cells)+'<table><tr><th>Тест</th><th>Результат</th><th>Ошибки</th><th>Δ jobs</th><th>Δ busy ns</th><th>МГц</th><th>SoC м°C</th></tr>'+''.join(table)+'</table></html>')
        return header+'<a href="gpu-comparison.html">Сравнение кадров</a> · <a href="gpu-diagnostics.json">JSON</a>'

HFIELDS='step event mono_us errno egl gl format modifier width height stride fd_valid jobs busy_ns soc_mC rc signal si_code module offset detail'.split()
HNAMES=['','DRM PRIME','Формат','GBM allocation','Linear layout','Экспорт','Размер FD','SYNC START write','Запись','SYNC END write','GBM import','Повторный экспорт','SYNC START read','Чтение','SYNC END read','Освобождение','Пиксели','1080×2400 BO','EGLImage и GLES','Рост jobs','SYNC START','Квадранты и SYNC END','GS101 DRM','PRIME caps','PRIME import','AddFB2','Atomic TEST_ONLY','Удаление FB','—','—','Proof']
def diagnostic34(marks,records,status):
    last='Нет отметок H'
    body=[]
    for m in marks:
        n=m['step']
        step=f"H{n:02} "+(HNAMES[n] if 0<n<len(HNAMES) else '')
        ev={0:'BEGIN',1:'END',2:'FAIL',3:'SIGNAL',4:'EXIT'}.get(m['event'],'?')
        if n:last=step+' · '+ev
        body.append(f"<tr><td>{step}</td><td>{ev}</td><td>{m['mono_us']}</td><td>{m['errno']}</td><td>{m['stride']}</td><td>{m['jobs']}</td><td>{m['rc']}</td><td>{m['signal']}</td></tr>")
    signal=next((m['signal'] for m in marks if m['signal']),status-128 if 128<status<193 else 0)
    if signal:last+=f' · сигнал {signal}, код {status}'
    if not marks and status==139:last+=' · последняя граница G → H, точная операция неизвестна'
    bars=[]
    for r in records:
        b=r['busy_delta']
        value='н/д' if b is None else f'{b/1e6:.3f}'
        bars.append(f"""<tr><td>{r['phase']}{r['test']}</td><td>{value}</td><td><meter min="0" max="10" value="{(b or 0)/1e6}"></meter></td><td>{r['elapsed_us']/1000:.3f}</td></tr>""")
    return last,('<h3>'+html.escape(last)+'</h3><table><tr><th>Шаг</th><th>Событие</th><th>мкс</th><th>errno</th><th>stride</th><th>jobs</th><th>rc</th><th>сигнал</th></tr>'+''.join(body)+'</table><h3>Время по операциям</h3><table><tr><th>Тест</th><th>GPU мс</th><th>0–10 мс</th><th>Всего мс</th></tr>'+''.join(bars)+'</table>')

def sample341(j,body):
    """Fixed-width, numeric-only startup trace. Never render device-provided names."""
    v=struct.unpack('<64q' if len(body)==512 else '<48q',body)
    def label(names,i):
        return names[i] if 0<=i<len(names) else 'unknown'
    names='other init systemd systemd-journal systemd-udevd (udev-worker) udevadm nura-diagnostic nura-probe timeout sleep systemd-cat bash kworker phoc phosh squeekboard dbus-broker systemd-logind nura-shell nura-session systemd-tmpfile systemd-sysuser nura-watch gsettings (sd-executor) kgx firefox gdbus systemctl nura-pin'.split()
    units='other init.scope systemd-journald.service systemd-udevd.service nura-diagnostic.service systemd-udev-load-credentials.service nura-desktop.service systemd-logind.service systemd-udev-trigger.service nura-hardware.service dbus-broker.service systemd-tmpfiles-setup.service systemd-sysusers.service user@.service nura-watch.service nura-pin.service session.scope'.split()
    top=[dict(pid=v[i],ticks=v[i+1],process=label(names,v[i+2]),unit=label(units,v[i+3]))
         for i in (32,36,40) if v[i]>0]
    item=dict(index=j,mono_us=v[0],observer_cpu_us=v[1],processes=v[2],truncated=v[3],
                phase=label(('systemd','preparation','active','completion'),v[4]),
                mask=v[5],sensor_us=v[6],jobs=v[7],busy_ns=v[8],status=v[9],
                cpu=[n if 0<=n<=100 else None for n in v[10:18]],
                MHz=[n if n>=0 else None for n in v[18:26]],
                thermal_mC=dict(zip(('big','mid','little','g3d','isp','tpu'),
                                [n if -40000<=n<=200000 else None for n in v[26:32]])),
                top=top,ticks_per_second=v[44],scan_us=v[45],limited=v[46],reason=v[47])

    if len(v)==64:
        item.update(ram_kib=v[48],battery_dC=v[49],desktop_phase=v[50],stable=v[51],
                    admission_mask=v[52],phoc_seen=v[53],phosh_seen=v[54],ready=v[55],fault=v[56],
                    affinity_bits=dict(zip(('phoc','phosh','squeekboard','user_manager'),v[57:61])),
                    admission_us=v[61],stop=v[62],restored=v[63]&1,cached=bool(v[63]&2))
        if v[50]:
            item['phase']=label(('unknown','Systemd','Hardware','Thermal','GPU Probe','Phoc','Phosh','Shell up','Desktop Ready'),v[50])
        item['clusters']={}
        for k,a,b in [('Little',0,4),('Middle',4,6),('Big',6,8)]:
            values=[x for x in item['cpu'][a:b] if x is not None]
            item['clusters'][k]=round(sum(values)/len(values),1) if values else None
    return item

def startup_table(samples):
    def join(values):
        return ' '.join('—' if v is None else str(v) for v in values)
    rows=[]
    for r in samples:
        top=', '.join(f"{p['process']} #{p['pid']} {p['unit']} +{p['ticks']}" for p in r['top'])
        values=(f"{r['mono_us']/1e6:.3f}",r['phase'],join(r['cpu']),join(r['MHz']),
                join(r['thermal_mC'].values()),r['jobs'],r['busy_ns'],r['limited'],r['mask'],r.get('ram_kib','—'),r.get('stable','—'),r.get('admission_mask','—'),
                top+(' *' if r['truncated'] else ''))
        rows.append('<tr>'+''.join('<td>'+html.escape(str(v))+'</td>' for v in values)+'</tr>')
    head=('Время, с','Фаза','CPU0–7, %','МГц','Big Mid Little GPU ISP TPU, м°C',
          'Jobs','Busy, нс','limited','Маска','RAM KiB','Стаб.','Отказ','Процесс, PID, служба, Δ ticks')
    return (f'<details><summary>Запуск · {len(rows)} отсчётов · CPU наблюдателя '
            f'{samples[-1]["observer_cpu_us"]/1000:.1f} мс</summary>'
            '<p><a href="startup.json">startup.json</a> · * неполный обход процессов. '
            '−1 у счётчиков означает отсутствие данных. Маску см. в ELIGIBILITY.md.</p>'
            '<table><tr>'+''.join('<th>'+v+'</th>' for v in head)+'</tr>'+''.join(rows)+'</table></details>')

def timeline342(samples,kmsg=b''):
    if not samples or not samples[0].get('desktop_phase'):return ''
    first=samples[0]['mono_us']
    span=max(1,samples[-1]['mono_us']-first)
    def xpos(r):
        return 42+max(0,min(890,890*(r['mono_us']-first)/span))
    def ypos(t):
        return 180-min(150,max(0,(t/1000-15)*2))
    graph=['<h3>Запуск рабочего стола · °C</h3>',
           '<svg viewBox="0 0 980 245" width="100%" role="img" aria-label="Температура CPU Big и GPU после запуска systemd">']
    for t in (30,55,70,90):
        y=ypos(t*1000)
        graph.append(f'<path d="M42 {y}H932" stroke="#486170"/><text x="4" y="{y+4}" fill="#c4dbe3">{t}</text>')
    for zone,color in [('big','#ffad59'),('g3d','#53cece')]:
        points=[]
        for r in samples:
            v=r['thermal_mC'].get(zone)
            if v is None:
                if points:graph.append(f'<polyline stroke="{color}" fill="none" stroke-width="3" points="{" ".join(points)}"/>')
                points=[]
                continue
            points.append(f'{xpos(r):.1f},{ypos(v):.1f}')
        graph.append(f'<polyline stroke="{color}" fill="none" stroke-width="3" points="{" ".join(points)}"/>')
    prev=None
    key=[]
    for i,r in enumerate(samples):
        if r['limited']:graph.append(f'<circle cx="{xpos(r):.1f}" cy="18" r="4" fill="#ff5865"/>')
        if r['phase']==prev:continue
        prev=r['phase']
        name=html.escape(prev)
        color=('#4992c0','#598985','#ac7d50','#966dab')[len(key)%4]
        key.append(f'<span style="color:{color}">■</span> {(r["mono_us"]-first)/1e6:.2f} с · {name}')
        nxt=next((x for x in samples[i+1:] if x['phase']!=prev),samples[-1])
        graph.append(f'<rect x="{xpos(r):.1f}" y="185" width="{max(2,xpos(nxt)-xpos(r)):.1f}" height="15" fill="{color}"><title>{name}</title></rect>')
    # A subsecond process can fit between samples. Its kmsg exit is an
    # independent point on the graph, never an inferred start or duration.
    m=re.search(rb'^\d+,\d+,(\d+),[^;]*;nura-gles\[\d+\]: G33 status=(\d{1,3}) ',kmsg,re.M)
    if m:
        at,rc=map(int,m.groups())
        key.append(f'GPU Probe · kmsg {at/1e6:.3f} с от загрузки · статус {rc}')
        if first<=at<=first+span:
            x=xpos(dict(mono_us=at))
            graph.append(f'<path d="M{x:.1f} 22V200" stroke="#e6ce68" stroke-width="2"><title>GPU Probe · статус {rc}</title></path>')
    for n in range(6):
        graph.append(f'<text x="{42+178*n}" y="224" fill="#c4dbe3">{span*n/5e6:.1f} s</text>')
    graph.append('</svg><p>Оранжевый — Big, бирюзовый — GPU, красная точка — limited. Время от первой выборки.</p>')
    graph.append('<p>'+' → '.join(key)+'</p>')
    peaks=sorted((r for r in samples if r['thermal_mC']['big'] is not None),key=lambda r:r['thermal_mC']['big'],reverse=True)[:3]
    for r in peaks:
        top=', '.join(f"{p['process']} ({p['unit']}, +{p['ticks']} ticks)" for p in r['top'])
        graph.append(f"<p>Big {r['thermal_mC']['big']/1000:g} °C · {r['mono_us']/1e6:.3f} с от загрузки · {html.escape(top or 'нет данных процессов')}</p>")
    return ''.join(graph)
