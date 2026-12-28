"""Self-contained owner report. Only curated VM screens and numerical aggregates."""
from pathlib import Path
import base64
import hashlib
import html
import json
import re
import sys
import markdown

out=Path(sys.argv[1]).resolve()
def read(path):return json.loads((out/path).read_text())
def section(file):
    s=(out/(file+'.md')).read_text()
    s=re.sub(r'^# .*\n','',s)
    body=markdown.markdown(s,extensions=['tables','fenced_code'])
    return re.sub(r'href="(?!https?://|#)', 'href="../', body).replace('<table>','<div class="scroll"><table>').replace('</table>','</table></div>')
def figure(path,caption):
    data=base64.b64encode(path.read_bytes()).decode()
    return f'<figure><img loading="lazy" alt="{html.escape(caption)}" src="data:image/png;base64,{data}"><figcaption>{html.escape(caption)}</figcaption></figure>'

def trace(rows):
    s=['<svg viewBox="0 0 850 230" role="img" aria-label="Температура в градусах по времени сеанса">']
    for temp in (20,40,60,80):
        y=251-temp*2.8
        s.append(f'<path d="M42 {y}h790" stroke="#cbd8d8"/><text x="4" y="{y+4}">{temp}°</text>')
    for j,color in enumerate(('#bb4a1f','#1b6597','#13806a'),1):
        data=' '.join(f'{42+790*(r[0]-rows[0][0])/(rows[-1][0]-rows[0][0]):.1f},{251-r[j]*.0028:.1f}' for r in rows)
        s.append(f'<polyline stroke="{color}" stroke-width="1.8" fill="none" points="{data}"/>')
    for j in range(6):
        stamp=int(rows[0][0]+(rows[-1][0]-rows[0][0])*j/5)
        s.append(f'<text x="{28+j*157}" y="221">{stamp} с</text>')
    return ''.join(s)+'</svg>'

old=read('checks/replay.json')[-1]
gen=read('vm-tests/persistent/generations.json')
full=read('vm-tests/persistent/full.json')
gaps=old['gaps']
captions={'boot1':'Phosh · приложения','boot1-osk':'Клавиатура Squeekboard','boot1-hidden':'После скрытия клавиатуры',
          'boot1-settings':'GNOME Settings','boot1-mobile':'Phosh Mobile Settings','boot1-nautilus':'Файлы · Nautilus',
          'boot1-monitor':'Системный монитор','boot1-loupe':'Просмотр изображения','boot1-firefox':'Firefox · about:support',
          'boot1-softpipe':'Системный монитор · программный GL','boot2':'Повторный вход в Phosh'}
gallery=''.join(figure(out/'vm-tests/gui'/(stem+'.png'),label) for stem,label in captions.items()
                if (out/'vm-tests/gui'/(stem+'.png')).is_file())
if not gallery:raise ValueError('missing VM screenshots')
detail=''
for name,title in [('TELEMETRY_FIX','Телеметрия и исторический STOP'),('USB_NETWORK','USB-интернет и проверка NAT'),
    ('PERSISTENT_SYSTEM','Постоянный диск и шифрование'),('UPDATE_AND_ROLLBACK','Подписанное обновление и откат'),
    ('STORAGE_AND_UFS','Накопитель, питание и карта LU'),('WIFI','Встроенный Wi-Fi'),('BLUETOOTH','Bluetooth'),
    ('CAMERAS','Камеры'),('GNSS','GPS и GNSS'),('MODEM','Мобильная сеть'),('AUDIO','Звук'),
    ('POWER_MANAGEMENT','Питание и датчики'),('GRAPHICS_AND_GESTURES','Phosh, Firefox и жесты'),
    ('USER_SECURITY','Раздельные роли'),('FINGERPRINT','Отпечаток пальца'),('USB_DEVELOPMENT','Разработка по USB'),
    ('ANDROID_VS_NURA','Android и Nura'),('KNOWN_ISSUES','Ограничения'),('SOURCE_REFERENCES','Источники и версии')]:
    detail+=f'<details><summary>{title}</summary>{section(name)}</details>'
sizes=''
for profile in ('desktop','rescue','storage-probe','wifi-probe','media'):
    path=out/profile
    for name in ('Image','boot.img','vendor_boot.img','ram-overlays.img','nura.sqfs'):
        f=path/name
        if not f.is_file():continue
        with f.open('rb') as src:sha=hashlib.file_digest(src,'sha256').hexdigest()
        sizes+=f'<tr><td>{profile}/{name}</td><td>{f.stat().st_size:,}</td><td><code>{sha}</code></td></tr>'
page=f'''<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Nura Linux · NI-05.1</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#eff3f0;color:#152f38;font:16px/1.55 system-ui,sans-serif}}
main,header>div{{width:min(1120px,94vw);margin:auto}}header{{padding:54px 0;background:#10232d;color:white}}
header p{{font-size:19px;max-width:780px}}small{{letter-spacing:.12em;font-weight:700;color:#6bdfc6}}
h1{{font-size:clamp(36px,6vw,68px);line-height:1.06;margin:.36em 0;letter-spacing:-.05em}}
h2{{font-size:clamp(22px,3vw,32px);line-height:1.14;letter-spacing:-.025em}}details h2{{font-size:20px}}
nav{{display:flex;flex-wrap:wrap;gap:20px;margin-top:28px}}a{{color:#075d70}}nav a{{color:#acede3}}
section,details{{padding:clamp(16px,3vw,34px);background:white;border-radius:14px;margin:18px auto}}
.metrics,.gallery{{display:grid;grid-template-columns:repeat(auto-fit,minmax(212px,1fr));gap:14px}}
.metrics div{{padding:18px;background:#dbede9;border-radius:10px}}b{{font-size:30px;display:block;color:#155852}}
.scroll,pre{{overflow:auto}}table{{border-collapse:collapse;width:100%;font-size:14px}}td,th{{padding:12px;text-align:left;vertical-align:top;border-bottom:1px solid #ccd9d9}}
th{{background:#e4eeec}}tr td:first-child{{font-weight:650}}td{{min-width:115px}}summary{{cursor:pointer;font-weight:700;color:#155852}}
details{{padding:16px 22px}}section>:first-child{{margin-top:0}}pre{{padding:14px;background:#10232d;color:#e2fff8;border-radius:8px}}
code{{font-size:.93em}}figure{{margin:0;text-align:center}}img{{max-height:415px;max-width:100%;object-fit:contain;border-radius:8px}}
figcaption{{font-size:14px}}.side{{display:grid;grid-template-columns:2fr 1fr;gap:20px}}.side img{{max-height:310px}}
svg{{width:100%;font-size:13px;fill:#385a62}}.bars{{display:flex;align-items:end;gap:10px;height:134px;padding:0 8px}}
.bars div{{flex:1;text-align:center;font-size:13px;border-bottom:8px solid #ba532b}}.bars i{{display:block;background:#f2ccb5}}
@media(max-width:640px){{.side{{display:block}}.bars{{gap:4px;font-size:11px}}td{{padding:8px}}}}
</style>
<header><div><small>ORIOLE &nbsp; / &nbsp; GS101 &nbsp; / &nbsp; ARM64</small>
<h1>Nura Linux · NI-05.1</h1>
<p>Две временные загрузки для владельца. Рабочий стол и независимое Recovery готовы к проверке. Обновления и откат работают в виртуальной машине. Установка на внутренний накопитель закрыта.</p>
<nav><a href="#diff">Изменения</a><a href="#hw">Оборудование</a><a href="#evidence">Замеры</a><a href="#vm">QEMU</a><a href="#next">Испытания</a></nav></div></header><main>
<section id="diff"><h2>От NI-05.0 к NI-05.1</h2>
<div class="metrics"><div><b>2</b>сценария на Pixel</div><div><b>{len(gen['boots'])} / 30</b>загрузок малых баз</div>
<div><b>{sum(x['power_cut'] for x in gen['boots'])}</b>прерываний питания VM</div><div><b>{len(full['boots'])} / 10</b>загрузок с полными SquashFS</div></div>{section('CHANGES')}</section>
<section class="side"><div><h2>Recovery с аппаратными кнопками</h2><p>В 05.0 телефон отправил 112 сообщений и вернулся в Android A2. На экране оставался логотип. В 05.1 подготовлен вывод состояния батареи, максимума температур и таймера через GS101 DRM. Панель и кнопки на Pixel ещё предстоит проверить. Клавиши громкости меняют пункт, питание подтверждает возврат.</p>
<p>Сбой интерфейса и потеря ACM не должны задержать решение PID 1. Без UFS средства ремонта и выбора поколения отключены. Минимальный комплект 05.0 сохранён.</p><a href="../RECOVERY.md">Памятка и прямой старт из Fastboot</a></div>{figure(out/'reports/menu.png','Вывод растеризатора Recovery на тестовых данных, без телефона')}</section>
<section id="hw"><h2>Что можно проверить</h2>{section('HARDWARE_SUPPORT_MATRIX')}<a href="../HARDWARE_INVENTORY.md">Инвентаризация A2</a> · <a href="../DRIVER_BINDINGS.md">Драйверы</a> · <a href="../HARDWARE_DEPENDENCIES.md">Зависимости</a> · <a href="../FIRMWARE_INVENTORY.md">Файлы прошивок</a></section>
<section id="evidence"><h2>Физический Desktop NI-05.0</h2>
<p>13 мин 30 с · 30 533 задания GPU · 42 991 вызов GL · 377 касаний · ошибок сравнения пикселей и сенсорного ввода не зарегистрировано.</p>
<p><strong style="color:#bb4a1f">CPU Big</strong>　<strong style="color:#1b6597">GPU</strong>　<strong style="color:#13806a">Аккумулятор</strong> · {old['frames']} полных групп. Линии соединяют точки для обзора, анализ использует только исходные показания.</p>
{trace(old['graph'])}<h3>Шесть пропусков в отчёте</h3>
<p>Слева направо указаны интервалы между метками датчиков в миллисекундах. Во всех шести промежутках есть независимая метка CPUFreq. Старый STOP сохранён. Новый планировщик привязал публикацию к завершению измерения.</p>
<div class="bars">{''.join(f'<div>{round(g["sensor_gap_us"]/1000)}<i style="height:{(g["sensor_gap_us"]-1500000)/5500:.1f}px"></i></div>' for g in gaps)}</div>
<p>Основание столбцов — лимит 1 500 мс. Задержка очереди приёмника ACM достигала {old['max_host_queue_ns']/1e6:.1f} мс. HTTPS через USB до ручной настройки работал в 0 из 8 проверок, после неё в 3 из 3. В новой версии проверку и временные правила запускает клиент.</p></section>
<section id="vm"><h2>Снимки виртуального рабочего стола</h2><p>ARM64 virt, программная отрисовка. Скриншоты предназначены для проверки окон и геометрии. Аппаратное ускорение Pixel здесь не измеряется. Проверки сети и сохранения конфигурации проведены отдельно от испытаний радио на виртуальном контроллере.</p>
<div class="gallery">{gallery}</div></section><section><h2>Результаты проверок</h2>{section('REGRESSION_REPORT')}</section>
<h2>Инженерные подробности</h2>{detail}
<section id="next"><h2>Порядок испытаний</h2><pre>cd ~/Apps/LinuxPhone/outputs/oriole-interactive-05.1 &amp;&amp; ./nura-run check</pre>{section('PHYSICAL_TEST_PLAN')}</section>
<section><h2>Контрольные суммы SHA-256</h2><div class="scroll"><table><tr><th>Компонент</th><th>Байты</th><th>SHA-256</th></tr>{sizes}</table></div><p><a href="../SHA256SUMS">Полный манифест</a> · <a href="../REVISION">Коммит</a></p></section></main></html>'''
(out/'reports/NI-05.1.html').write_text(page)
