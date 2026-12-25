"""Local-only NI-03.4.2 shell clocks, protocol, composition and admission regressions."""
from pathlib import Path
import json,struct,subprocess,tempfile,zlib
from lab.interactive import gpu_report as gp, report
here=Path(__file__).resolve().parent

def windows(root):
    # Substitute only paths, sleep and the clock. Execute the shipped shell decision.
    body=(here/'mobile/desktop342/nura-thermal').read_text().replace('/run/nura/', './').replace('/proc/uptime','uptime').replace('SECONDS','clock').replace('sleep .25','tick')
    fake=r'''
set -eu
clock=0
tick(){
 clock=$((clock+1))
 stamp=$(((100+clock)*1000000))
 mask=0;limited=0;peak=35000
 echo "$((clock+100)).00" >uptime
 case $profile in
  replay)
   case $clock in
    1)peak=36000;; 2)peak=67000;mask=4;; 3)peak=70000;mask=12;limited=1;;
    4)peak=41000;; 5)peak=38000;;
   esac;;
  stale)stamp=101000000;;
  absent)return 0;;
  denied)mask=128;;
  missing)mask=1;;
  hot)peak=55000;;
  limited)limited=1;;
  gap)if ((clock==3));then stamp=102000000;fi;;
 esac
 echo "$stamp $mask $peak $peak 35000 $limited 900000 260 90" >admission
 echo "$clock $limited" >>history
}
profile=$1
mkdir ux
tick
if wait_cool pre stop;then
 echo "BEGIN $clock"
else
 echo "STOP $(cat stop)"
fi
'''
    for name in ('replay','gap','ok','stale','absent','denied','missing','hot','limited'):
        d=root/name;d.mkdir()
        out=subprocess.check_output(['bash','-c',body+fake,'test',name],text=True,cwd=d,timeout=3).strip()
        if name=='replay':
            assert out=='BEGIN 6' and (d/'history').read_text().splitlines()==['1 0','2 0','3 1','4 0','5 0','6 0']
        elif name=='ok':assert out=='BEGIN 3'
        elif name=='gap':assert out=='BEGIN 6'
        else:assert out.startswith('STOP '),(name,out)
    print('PASS 36/67/70/41/38/35, retained limited history, freshness, missing, denied, deadline')

def proof():
    rows=[dict(kind='proof',frames=12,jobs_before=0,jobs_after=83),dict(kind='boot',fault=0)]
    for j in (0,1):
        rows.extend([dict(kind='state',status=0,gpu_mode=1,jobs=83+j),
                     dict(kind='counters',busy_ns=1234+j),dict(kind='frame',renderer=2,prime_ok=1,flips=10+j),
                     dict(kind='kms',renderer=2,draws=1+j,commits=5+j,gl_commits=5+j,us=40+j)])
    assert report.composition342(rows)['correlated']
    for index,k,v in ((1,'fault',1),(6,'jobs',83),(7,'busy_ns',1234),(8,'flips',10),(8,'renderer',1),(9,'draws',1),(9,'gl_commits',5)):
        copy=[dict(x) for x in rows];copy[index][k]=v
        assert not report.composition342(copy)['correlated']
    assert not report.composition342(rows[:2])['correlated']
    print('PASS post-probe correlation negatives, fallback, fault, no probe-only credit')

def packet():
    c=gp.Capture()
    v=[0]*64
    v[0]=52709000;v[26]=71000;v[29]=34000;v[46]=1;v[48]=1000000;v[50]=3
    blob=struct.pack('<64q',*v)
    c.feed(b'G33 30 99 %08x '%(zlib.crc32(blob)^(30<<16)^99)+blob.hex().encode())
    out={};page=c.export(out.__setitem__)
    assert '<svg' in page and 'Thermal' in page and '71 °C' in page
    fields=dict(code=77,soc_mC=70000,limited=1,admitted=0,stage=1)
    c.parts[0,0]=struct.pack('<33q',*(fields.get(k,0) for k in gp.FIELDS))
    assert 'CPU Big 70' in report.diagnosis342(c,[],[dict(big=70000,limited=1)],77,'')
    c.export(out.__setitem__,status=77)
    assert json.loads(out['gpu-diagnostics.json'])['stages']['A']=='NOT STARTED'
    print('PASS denial before renderer, G33 id 30, timeline and temperature markers')
with tempfile.TemporaryDirectory() as d:windows(Path(d))
proof()
packet()
