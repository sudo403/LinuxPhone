"""Render allowlisted aggregate fields. Never publish VM disks, secrets or journal messages."""
from pathlib import Path
import json
import re
import shutil
import sys

work = Path.home()/'Apps/LinuxPhone/work/ni037n'
out = Path(sys.argv[1])
out.mkdir(exist_ok=False)


def read(case):
    vm = Path((work/(case+'.log')).read_text().splitlines()[0])/'vm'
    proof = json.loads((vm/'full-result.json').read_text())
    assert proof['physical_gs101'] is False and proof['passed'] is True
    assert all(x['orderly_poweroff'] and x['passed'] for x in proof['boots'])
    assert proof['kernel_sha256'] == 'cb603c0306e777cdbb9926c1f32e8d6e9b7217fb85ac91910151dd279120871d'
    assert proof['root_sha256'] == ('501bd287984fa9a6582d168817c9c6a5ad485db048edd5b13e4db950b37a8b02' if case == 'base'
                                    else 'f9cb9d26655456a9b9dc09fe07daa919031e8360bcedd5762a33ca02173e3863')
    if case == 'upgrade':
        assert proof['source_disk_immutable'] and proof['compatible_lower_image_update']
    data = []
    for b in proof['boots']:
        raw = (vm/('boot%d.private.log'%b['stage'])).read_text(errors='replace')
        assert 'FAIL37' not in raw
        if b['stage']==2:
            assert 'CONFIG_CACHE_OK' in raw
        ready = float(re.search(r'READY37 \w+ ([\d.]+)', raw)[1])
        counts = json.loads(re.search(r'JOURNAL37 (\{.*?\})', raw)[1])
        assert all(k in list('01234567')+['other'] and isinstance(v,int) for k,v in counts.items())
        profiles = [json.loads(x) for x in re.findall(r'PROFILE37 (\{.*?\})',raw)]
        if b['stage']==1 and case!='tls':
            assert [r['mode'] for r in profiles]==['idle','monitor']
            for r in profiles:
                assert all(isinstance(v,(float,int)) or v is None for k,v in r.items() if k!='mode')
        events = [key for key in ['PROFILE_SWITCH_OK','TLS_NAT_OK','NCM_RESTORED','LINK_RESTORED',
                  'NET37_PASS','DIAG_KILL_OK','KILL_OK upower','KILL_OK NetworkManager','PHOSH_KILL_OK',
                  'MOCK_ALIVE37'] if key in raw.splitlines()]
        if case == 'tls':
            assert 'curl: (56)' not in raw and 'NET37_PASS' in events
            assert all(name in events for name in ('TLS_NAT_OK','NCM_RESTORED','LINK_RESTORED'))
        if case == 'final':
            # The first HTTP fixture lacked Content-Length. Never give it TLS credit.
            events = [k for k in events if k not in ('TLS_NAT_OK','NCM_RESTORED','LINK_RESTORED','NET37_PASS')]
        data.append(dict(ready=ready,journal=counts,events=events,windows=profiles))
    return vm,data


a,base = read('base')
b,native = read('final')
c,upgrade = read('upgrade')
d,tls = read('tls')
assert len(base)==2 and len(native)==len(upgrade)==1
(out/'metrics.json').write_text(json.dumps(dict(base=base,native=native,upgrade=upgrade,network_retest=tls),indent=2)+'\n')
pairs=[('Готовность, с',base[0]['ready'],native[0]['ready'])]
for title,x,y in zip(['Покой','Монитор'],base[0]['windows'],native[0]['windows']):
    for key,unit in [('processes','процессы'),('services','active services'),('ram_mib','RAM, МиБ'),
                     ('cpu_s','CPU, с'),('cpu_percent','CPU, %'),('wake_s','пробуждения/с'),
                     ('ctxt_s','переключения/с'),('journal_bytes','экспорт журнала, Б')]:
        pairs.append((title+' · '+unit,x[key],y[key]))
table='\n'.join(f'|{name}|{x}|{y}|{round(y-x,2):+}|' for name,x,y in pairs)
(out/'PERFORMANCE_COMPARISON.md').write_text('''# Сравнение ARM64 QEMU

Одна холодная загрузка каждого rootfs на новом файловом диске. Тот же исследовательский Image, TCG multi, 8 vCPU, 3584 МиБ, virtio-gpu 720×1600, Pixman, software mode. Измерено время /proc/uptime до запуска тестовой службы после nura-watch. После разблокировки два окна по 15 с, второе с GNOME System Monitor на вкладке Resources после 28 с на открытие.

|Метрика|03.6.1|Native|Разность|
|---|---:|---:|---:|
'''+table+'''

Процессы включают kernel threads и измеритель. Службы — активные системные units типа service, включая oneshot с RemainAfterExit. RAM = MemTotal минус MemAvailable, включая базу в памяти. CPU по /proc/stat без idle и iowait, нормирован на все vCPU. Пробуждения — tracefs sched_wakeup, entries плюс overrun, отдельно от ctxt. Объём — байты journalctl -o export за окно, весь boot по приоритетам в metrics.json. Нулевой экспорт не означает отсутствия потока за всю загрузку.

Доступных физических датчиков в этих VM нет. Независимый тест тех же функций power.c на семи файловых зонах дал 13 → 7 попыток чтения temp за цикл при норме и при пропуске. Это не оценка обращений всей ОС. В каждом варианте одинаковая гостевая методика. Нагрузка хоста и параллельные VM менялись, VFS-кэш не очищался. Один короткий прогон не позволяет установить причинность, распределение или энергопотребление Pixel.
''')
bars=''
for name,x,y in pairs:
    scale=max(x,y,1)
    bars+=f'<div class="pair"><b>{name}</b><div><i style="width:{100*x/scale:.2f}%"></i>{x}</div><div><i style="width:{100*y/scale:.2f}%"></i>{y}</div></div>'
photos=''
for vm,tag,title in [(a,'1-active','03.6.1 · Resources'),(b,'1','Phosh · Native'),
                     (b,'1-active','Native · Resources'),(b,'1-settings','GNOME · оформление'),
                     (b,'1-diagnostics','Снимок диагностики'),(b,'1-network','GNOME · сеть'),
                     (b,'1-panel','Панель Phosh'),(c,'2','После обновления')]:
    shot=vm/f'boot{tag}.png'
    if shot.is_file():
        name=vm.parent.name.split('.')[0]+'-'+tag+'.png'
        shutil.copyfile(shot,out/name)
        photos+=f'<figure><a href="{name}"><img src="{name}" alt="{title}"></a><figcaption>{title}</figcaption></figure>'
counts=native[0]['journal']
journal=' '.join(f'<b>P{k} · {v}</b>' for k,v in counts.items())
html='''<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Nura · Native / 03.7</title>
<style>
body{margin:0 auto;padding:5vw;background:#0d1820;color:#f1f6fa;max-width:1180px;font:17px/1.5 system-ui}
h1{font-size:clamp(38px,6vw,78px);letter-spacing:-.045em;line-height:1.03;margin:.4em 0}
h2{margin:2em 0 .4em}p,small{color:#bacbd6;max-width:80ch}strong,a{color:#8ae6c3}em{color:#adc0ff}
.grid,.stacks{display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(245px,1fr))}
article,.pair,figure{border-radius:16px;background:#162933;padding:18px;margin:0}
.pair div{display:grid;grid-template-columns:1fr 70px;align-items:center;text-align:right;font-variant-numeric:tabular-nums}
i{display:block;height:9px;background:#adc0ff;border-radius:6px}div+div>i{background:#8ae6c3}
img{width:100%;border-radius:10px}figcaption{text-align:center;font-size:.9em}section b{display:inline-block;padding:6px 12px;background:#1b3c42;border-radius:8px}
</style><small>NI-03.7 / ARM64 / QEMU · только виртуальная среда</small>
<h1>Nura Linux<br>Системная интеграция</h1>
<p>Одна штатная оболочка настроек, монитор GNOME и независимый контур допуска. На телефоне испытаний не проводилось.</p>
<h2>Пути данных</h2><div class="stacks">
<article><strong>Пользователь</strong><br>Phosh · GNOME Settings<br>↕ D-Bus и GSettings<br>UPower · logind · PPD<br>↕ udev и sysfs<br>Драйверы Linux</article>
<article><strong>Независимая защита</strong><br>Датчики → power_worker<br>↘ watch35 → CPUFreq<br>↓ supervisor → ACM<br>↓ ноутбук и отчёт<br><small>В VM сигнал синтетический</small></article>
<article><strong>Обновление</strong><br>SquashFS A + ext4<br>↓ клон и сверка SHA-256<br>Новый upper + home + drop-in<br>↓ повтор подписанного apk<br>SquashFS B + ext4</article></div>
<h2>Сравнение гостевых систем</h2><p><em>Верхняя строка · 03.6.1</em> / <strong>нижняя · Native</strong>. Масштаб индивидуален для каждой пары. Два окна по 15 с, один прогон. Подробности в <a href="PERFORMANCE_COMPARISON.md">методике</a>.</p>
<div class="grid">'''+bars+'''</div><h2>Журнал Native</h2><p>Число записей по приоритету до выключения, включая искусственные сбои. Тексты и идентификаторы исключены.</p>
<section>'''+journal+'''</section><p>События основного прогона. Сетевой результат взят отдельно после исправления тестового HTTP-сервера</p><code>'''+ ' · '.join(native[0]['events'])+'<br>Повторная проверка сети · '+' · '.join(tls[0]['events'])+'''</code>
<h2>Кадры виртуального дисплея</h2><p>Исходные снимки QMP открываются по нажатию. В QEMU нет батареи GS101 и аппаратного ускорителя Mali.</p><div class="grid">'''+photos+'''</div>
<p><a href="REGRESSION_REPORT.md">Проверки и ограничения</a> · <a href="metrics.json">Метрики JSON</a></p></html>'''
(out/'index.html').write_text(html)
