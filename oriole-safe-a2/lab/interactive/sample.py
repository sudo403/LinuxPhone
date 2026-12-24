"""Offline report example. Synthetic telemetry and images from the UI simulator."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
import zlib

from PIL import Image
from report import report

out=Path(sys.argv[1])
shots=sorted((out/'screenshots').glob('[0-9][0-9].png'))
assert len(shots)>=10
with tempfile.TemporaryDirectory() as td:
    d=Path(td)
    (d/'test').mkdir()
    (d/'result.txt').write_text('ДЕМО · Все значения тестовые, включая GLES. Кадры с симулятора. Нет данных физического запуска NI-02.')
    for name,battery in [('android',96),('after',95)]:
        (d/(name+'.json')).write_text(json.dumps(dict(product='DEMO',fingerprint='DEMO',slot='a',
            boot_completed='1',battery=battery)))
    with (d/'test/events.jsonl').open('w') as f:
        def log(text):
            stamp=f'2000-01-01T00:{i//60:02}:{i%60:02}Z'
            f.write(json.dumps(dict(text=text,source='phone',utc=stamp))+'\n')
        for i in range(100):
            app=i*len(shots)//100
            cpu=','.join(str((5*i+j*7)%67) for j in range(8))
            gpu=int(61<=i<70)
            log(f'ORIOLE HEARTBEAT 00000000-0000-0000-0000-000000000000 {i+1}\n'
                f'NURA NI-02 PID=1 beat={i+1} uptime_ms={i*1000} app={app} frames={i*6} reason=0 '
                f'respawns=0 limited=0 errors=0 dropped=0 tx_errors=0 fps10={60+i%3*20} '
                f'battery={96-i//80} peak_mC={36000+i%7*1000} dC={254+i//8} hz={120 if app==2 else 0} '
                f'available_kB=5800000 render_us={18000+i%6*5000} mV={4170+i%23} mA={-230+i%33*5} '
                f'big={36000+i%7*1000} mid={35000+i%4*1000} little={33000+i%5*1000} '
                f'g3d={32000+gpu*3000} isp=31000 tpu=30000 cpu={cpu} MHz=300,300,300,300,400,400,500,500 '
                f'eco={int(i>80)} cooling=0 gpu_busy={gpu*30} gpu_MHz={151+gpu*100} backend={gpu} '
                f'gpu_state={gpu} bench={gpu*2} idle=30,40,45,50,55,65,22,24\n')
            log(f'NURA DETAIL THERMAL thermal_zone1 type=DEMO mC={36000+i%7*1000}\n'
                'NURA DETAIL PM fg=0 raw=-99999999 rem_mah=2900 input_ma=500\n')
            if i in (47,61):
                log(f'NURA DETAIL GPU begin cmd={2 if i==47 else 3} target=30\n')
            if i in (55,69):
                backend='GLES' if gpu else 'CPU'
                times=[]
                for scene in range(10):
                    us=[(13000 if gpu else 17000)+scene*1300+(j*771)%6500 for j in range(24)]
                    times.extend(us)
                    log(f'NURA DETAIL GPU scene={scene} backend={backend} target=30 frame_us='+','.join(map(str,us))+'\n')
                t=sorted(times)
                elapsed=sum(max(u,33333) for u in t)
                avg=sum(t)//len(t)
                log(f'NURA DETAIL GPU paced backend={backend} duration_us={elapsed} frames=240 fps10={2400000000//elapsed}\n')
                log(f'NURA DETAIL BENCH backend={backend} frames=240 avg_us={avg} min_us={t[0]} '
                    f'p50_us={t[119]} p95_us={t[227]} p99_us={t[237]} max_us={t[-1]} '
                    f'low1_fps10={30000000//sum(t[-3:])} missed={sum(v>33333 for v in t)} '
                    f'prep_us=5000 draw_us={avg-13500} copy_us=8500 cpu_pct=35 rss_kb=28500\n')
                log(f'NURA DETAIL GPU end cmd={3 if gpu else 2} state=2 stage=5 displayed=1 stop=0 fault=0 backend=CPU\n')
            if i and app==(i-1)*len(shots)//100:
                continue
            image=Image.open(shots[app]).convert('RGB').resize((180,400),Image.Resampling.BOX)
            raw=bytes((r&224)|((g>>3)&28)|(b>>6) for r,g,b in image.get_flattened_data())
            for j in range(36):
                log(f'ORIOLE SHOT {i+1} {j} {zlib.crc32(raw):08x} {raw[j*2000:(j+1)*2000].hex()}\n')
    report(d)
    assert len(list((d/'screenshots').glob('*.png')))==len(shots)
    shutil.copyfile(d/'session-report.html',out/'example-session.html')
