"""Offline, per-boot extraction. The raw, fdatasynced event stream remains authoritative."""
import base64,html,io,json,os,re,zlib
from pathlib import Path
from PIL import Image

LIMIT=4194304
UUID=rb'[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}'
GROUPS={
'display':'app frames respawns reason limited fps10 render_us usb_bytes tx_errors',
'touch':'touch keys events contacts dropped errors active hz x y xmin xmax ymin ymax',
'power':'battery mV mA dC peak_mC online charging big mid little g3d isp tpu available_kB total_kB cpu MHz',
'graphics':'gpu node gpu_MHz frames fps10 render_us'}
REASONS=['нет запроса','подтверждение','обе кнопки громкости','нагрев АКБ','нагрев SoC','заряд','датчик','GUI','ввод','память']
def parse(path):
    with path.open('rb') as stream:
        return parse_events(stream)

def parse_events(stream):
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
                buf=b'';parts={};current=None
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
            m=re.fullmatch(rb'ORIOLE HEARTBEAT ('+UUID+rb') (\d{1,10})',row)
            if m:
                if boot and boot!=m[1]:raise ValueError('mixed boot IDs')
                boot=m[1];current=int(m[2])
            if row.startswith(b'ORIOLE STATUS '):
                status=row.decode(errors='replace')[:1024]
                m=re.search(r' kmsg_len=(\d{1,7}) ',status)
                if m and int(m[1])<=LIMIT:high=max(high,int(m[1]))
            if current and row.startswith(b'NURA NI-01 PID=1 ') and row[-1:].isdigit():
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
    summary=f'NI-01 beats={len(stats)} kmsg={seen.count(1)}/{high} bad={bad} shots={len(shots)}\n{status}\n'
    return stats,kmsg,shots,events,fb,times,summary

def graph(data,key,name,scale):
    pts=[(row['uptime_ms'],row[key]/scale) for row in data if isinstance(row.get(key),int)]
    if not pts:return '<article>'+name+' · N/A</article>'
    t=pts[0][0];dt=max(1,pts[-1][0]-t);lo=min(v for _,v in pts);hi=max(v for _,v in pts)
    step=max(1,len(pts)//900)
    xy=' '.join(f'{(x-t)*500/dt:.1f},{92-83*(y-lo)/max(hi-lo,0.001):.1f}' for x,y in pts[::step])
    return f'<article>{name} · {lo:g} … {hi:g}<svg viewBox="0 0 500 100"><polyline fill="none" stroke="#60e6d2" stroke-width="2" points="{xy}"/></svg></article>'

def one(path,out):
    data,kmsg,shots,events,fb,times,summary=parse(path)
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
        write(group+'-report.json',json.dumps([{k:r.get(k) for k in keys} for r in data],indent=2)+'\n')
    (out/'screenshots').mkdir(exist_ok=True)
    if (out/'screenshots').is_symlink():raise ValueError('symlink refused')
    gallery=''
    for i,(ts,b) in enumerate(shots):
        write(f'screenshots/{i:05}.png',b)
        gallery+=f'<figure><img alt="RAM" src="data:image/png;base64,{base64.b64encode(b).decode()}"><figcaption>{html.escape(ts[11:19])} UTC</figcaption></figure>'
    last=None
    for d in data:
        state=tuple(d.get(k) for k in 'app respawns limited errors dropped tx_errors reason'.split())
        if state!=last:
            r=state[-1]
            events.append(d['utc']+f' app={state[0]} GUI restarts={state[1]} limited={state[2]} input errors/drop={state[3:5]} USB errors={state[5]} · '+(REASONS[r] if 0<=r<len(REASONS) else '?'))
            last=state
    errors='\n'.join(t[:300] for t in kmsg.decode(errors='replace').splitlines() if re.match('^[0-4],',t))
    charts=''.join(graph(data,*g) for g in [('fps10','FPS',10),('dC','Батарея °C',10),('peak_mC','ACPM °C',1000),('battery','Заряд %',1),('hz','Ввод Гц',1),('available_kB','Доступно МиБ',1024)])
    extra=''
    for name in ['transition.log','stop.txt','reason-before.log','reason-return.log','reasons-complete.log','result.txt']:
        p=path.parent.parent/name
        if p.is_file() and not p.is_symlink():extra+=p.read_text()[:2000]+'\n'
    esc=html.escape
    write('session-report.html','''<!doctype html><html lang="ru"><meta charset=utf-8><meta name="viewport" content="width=device-width"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'"><title>Nura · NI-01</title>
<style>body{max-width:1120px;margin:4vw auto;background:#090f15;color:#e1f1fa;font:17px system-ui;padding:16px}h1,h2{color:#60e6d2}section{display:flex;flex-wrap:wrap;gap:14px}article,pre,figure{background:#14222e;padding:16px;border-radius:20px;overflow-wrap:anywhere;margin:0}article{flex:1 1 290px}svg{display:block;width:100%;margin-top:14px}pre{white-space:pre-wrap;max-height:480px;overflow:auto}figcaption{padding:8px}</style>
<h1>Nura / Сеанс NI-01</h1>''' +f'<pre>{esc(summary+extra)}</pre><h2>Телеметрия · время с запуска</h2><section>{charts}</section><h2>События UTC</h2><pre>{esc(chr(10).join(sorted(events)))}</pre><h2>Кадры из RAM</h2><section>{gallery or "Полных кадров нет"}</section><h2>Предупреждения и ошибки ядра</h2><pre>{esc(errors or "Нет данных")}</pre><h2>Fastboot</h2><pre>{esc(fb)}</pre></html>')
    print(summary,out/'session-report.html')
def report(run):
    paths=sorted(run.glob('*/events.jsonl'))
    if not paths:raise ValueError('no sessions')
    for path in paths:one(path,run if len(paths)==1 else path.parent)
if __name__=='__main__':
    import sys
    os.umask(0o077);report(Path(sys.argv[1]))
