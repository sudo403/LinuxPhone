"""Publish only curated guest screenshots and measurements, never raw logs."""
import re,html,hashlib,sys
from pathlib import Path
out=Path(sys.argv[1])
samples=Path(sys.argv[2]).read_text(errors='replace').splitlines()
rows=[]
for line in samples:
    m=re.search(r'NI03 sample (\d+) ready=(\d) fallback=(\d) MemTotal:\s+(\d+) kB MemAvailable:\s+(\d+) kB SwapTotal:\s+(\d+) kB Shmem:\s+(\d+) kB',line)
    if m:
        t,ready,fb,total,avail,swap,shmem=map(int,m.groups())
        assert not swap
        rows.append((t,ready,fb,round((total-avail)/1024,1),round(shmem/1024,1)))
assert rows and rows[-1][0]>=90
(out/'checks'/'memory.csv').write_text('seconds,ready,fallback,used_estimate_MiB,shmem_MiB\n'+''.join(','.join(map(str,r))+'\n' for r in rows))
def plot():
    xmax=rows[-1][0]
    ymax=max(1600,max(r[3] for r in rows)*1.1)
    s='<svg viewBox="0 0 860 260" role="img" aria-label="Использование памяти в МиБ">'
    for i in range(5):
        y=218-i*48
        s+=f'<text x="2" y="{y+5}">{int(ymax*i/4)}</text><path d="M52 {y}h790" stroke="#314655"/>'
        s+=f'<text x="{52+i*191}" y="248">{int(xmax*i/4)} с</text>'
    for i,color in [(3,'#7ddfe2'),(4,'#f6b367')]:
        xy=' '.join(f'{52+790*r[0]/xmax:.2f},{218-192*r[i]/ymax:.2f}' for r in rows)
        s+=f'<polyline points="{xy}" fill="none" stroke="{color}" stroke-width="3"/>'
        for r in rows:
            s+=f'<circle cx="{52+790*r[0]/xmax}" cy="{218-192*r[i]/ymax}" r="3" fill="{color}"><title>{r[0]} с · {r[i]} МиБ</title></circle>'
    return s+'</svg>'
def tile(name,title):
    path='screenshots/'+name+'.png'
    assert (out/path).is_file()
    return f'<figure><a href="{path}"><img alt="{title}" src="{path}" loading="lazy"></a><figcaption>{title}</figcaption></figure>'
shots=''.join(tile(n,t) for n,t in [('lock','Phosh · блокировка'),('restored','После остановки Phoc'),('kgx','GNOME Console'),('select','Выбор раскладки'),('term','Terminal · uname -a'),('htop','Ввод htop через OSK'),('fetch','fastfetch · Wayland')])
art=''
for f in ('boot.img','nura.sqfs','initramfs','Image','vendor_boot.img','ram-overlays.img'):
    with (out/f).open('rb') as h:sha=hashlib.file_digest(h,'sha256').hexdigest()
    art+=f'<p><b>{f}</b> · {(out/f).stat().st_size:,} байт<br><code>{sha}</code></p>'
(out/'demo.html').write_text(f'''<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Nura · NI-03</title>
<style>
body{{margin:0;background:#0c1720;color:#d7e6eb;font:17px/1.55 system-ui}}main{{max-width:1000px;margin:auto;padding:50px 5%}}h1{{font-size:clamp(38px,6vw,70px);line-height:1.08;letter-spacing:-.04em;margin:.28em 0}}h2{{margin:45px 0 10px;font-size:27px}}a,b,small{{color:#7ddfe2}}mark{{color:#f6b367;background:none}}section{{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:20px}}figure{{margin:0;padding:16px;background:#172732;border-radius:14px}}img{{display:block;width:100%;border-radius:7px}}figcaption{{margin-top:12px}}code{{overflow-wrap:anywhere;color:#aac6da}}svg{{width:100%;fill:#b3c8da;font:14px system-ui}}aside{{border-left:3px solid #f6b367;padding-left:16px}}p{{max-width:830px}}
</style><main>
<small>NURA INTERACTIVE &nbsp; / &nbsp; NI-03 &nbsp; / &nbsp; ARM64</small>
<h1>Рабочий стол Phosh<br>из оперативной памяти</h1>
<p>Nura edge · Linux 7.3.10 · systemd 263 · Phoc · Pixman · Squeekboard</p>
<aside>Все кадры получены в QEMU на виртуальном дисплее 720 × 1600. Физического испытания NI-03 не было. Аппаратные задания Mali-G78 подтверждены только в NI-02.</aside>
<h2>От блокировки до терминала</h2>
<p>Нажмите на кадр для просмотра оригинала. Первые два кадра сняты с финальной системой. Остальные — из прогона d10 до обновления кэша иконок. Виртуальный планшет использован для PIN, команды htop и Ctrl+C. uname и fastfetch введены виртуальными клавишами.</p>
<section>{shots}</section>
<h2>Передача и запуск</h2>
<p>В 30-минутном прогоне через virtio-serial передано 675 749 888 байт за 13,3 с. Подтверждение SHA-256 и монтирования пришло через 23,6 с от начала отправки. Phosh сообщил о готовности на 89,45 с от старта гостя. Измерение скорости USB на Pixel ещё предстоит.</p>
<h2>Память в QEMU</h2>
<p><b>MemTotal − MemAvailable</b> и <mark>Shmem</mark> в МиБ. Не складывайте эти значения. Swap отсутствует. Выборка каждые 30 с после проверки корня. На 300 с стенд завершил Phoc. Через 19 с новый Phosh сообщил о готовности. <a href="screenshots/last.png">Последний кадр</a>.</p>
{plot()}<p>Максимальная оценка занятой памяти {max(r[3] for r in rows)} МиБ. <a href="checks/memory.csv">Измерения CSV</a></p>
<h2>Артефакты · SHA-256</h2>{art}
<p><a href="FIRST_TRIAL.md">Первая проба</a> · <a href="RECOVERY.md">Возврат</a> · <a href="TEST_REPORT.md">Проверки</a> · <a href="KNOWN_LIMITATIONS.md">Ограничения</a></p>
</main></html>''')
