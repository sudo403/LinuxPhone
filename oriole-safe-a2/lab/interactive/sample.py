"""HTML report example. Fabricated telemetry and real output of the UI simulator."""
from PIL import Image
from report import report
from pathlib import Path
import json,os,sys,tempfile,zlib,shutil
out=Path(sys.argv[1])
with tempfile.TemporaryDirectory() as td:
    d=Path(td);(d/'test').mkdir()
    (d/'result.txt').write_text('ДЕМО · Тестовые значения, кадры с симулятора. Нет данных физического запуска NI-01.')
    with (d/'test/events.jsonl').open('w') as f:
        def log(text):
            f.write(json.dumps(dict(text=text,source='phone',utc=f'2000-01-01T00:{i//6:02}:{(i%6)*10:02}Z'))+'\n')
        for i in range(10):
            log(f'ORIOLE HEARTBEAT 00000000-0000-0000-0000-000000000000 {i+1}\n'
                f'NURA NI-01 PID=1 beat={i+1} uptime_ms={i*10000} app={i} frames={i*60} reason=0 respawns=0 limited=0 errors=0 dropped=0 tx_errors=0 fps10={60+i%3*20} battery={96-i//4} peak_mC={32000+i%3*1000} dC={254+i} hz={120 if i==2 else 0} available_kB=5800000\n')
            image=Image.open(out/'screenshots'/f'{i:02}.png').convert('RGB').resize((180,400),Image.Resampling.BOX)
            raw=bytes((r&224)|((g>>3)&28)|(b>>6) for r,g,b in image.get_flattened_data())
            for j in range(36):log(f'ORIOLE SHOT {i+1} {j} {zlib.crc32(raw):08x} {raw[j*2000:(j+1)*2000].hex()}\n')
    report(d)
    assert len(list((d/'screenshots').glob('*.png')))==10
    shutil.copyfile(d/'session-report.html',out/'example-session.html')
