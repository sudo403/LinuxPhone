"""Render one offline Russian report. Only explicitly selected deliverables are read."""
import base64
from html import escape
import json
from pathlib import Path
import re
import sys

import markdown

out=Path(sys.argv[1])
folder=out/'reports'
folder.mkdir(exist_ok=True)
nav=[]
parts=[]
def section(key,name,body):
    nav.append(f'<a href="#{key}">{escape(name)}</a>')
    parts.append(f'<section id="{key}"><h2>{escape(name)}</h2>{body}</section>')


def md(name):
    text=(out/(name+'.md')).read_text()
    text=re.sub('^# [^\\n]+\\n','',text)
    return markdown.markdown(text,extensions=['tables','fenced_code','sane_lists']).replace('href="RECOVERY.md"','href="#recover"')


def flow(*nodes):
    return '<div class="flow">'+''.join(f'<b>{escape(x)}</b>' for x in nodes)+'</div>'


def appendix(name,label):
    return '<details><summary>'+escape(label)+'</summary>'+md(name)+'</details>'


def image(path):
    return 'data:image/png;base64,'+base64.b64encode(path.read_bytes()).decode()


boot='<p>Ручной выбор владельца. Слоты A и B принадлежат Android. Обозначения поколений Nura относятся только к файлам виртуального стенда.</p>'
boot+='<h3>Рабочий стол</h3>'+flow('Android A2','ABL Fastboot','RAM boot v4','PID 1','USB · SquashFS','Phoc + Phosh')
boot+='<h3>Rescue из Android</h3>'+flow('Android A2','Подтверждение RESCUE','ADB → Fastboot','RAM Rescue','Возврат')
boot+='<h3>При отказе основного ядра</h3>'+flow('Кнопки','ABL Fastboot','Носитель Rescue','Ядро без DRM','ACM + датчики','RESTART')
boot+='<p>Критический момент наступает до PID 1. При зависании без аппаратного сброса потребуется ручной перезапуск. В память загружается один выбранный комплект.</p>'
section('architecture','Загрузка и восстановление',boot+appendix('RECOVERY_ARCHITECTURE','Границы отказов и защитные проверки')+appendix('ACTIVE_CONFIG','Действующие профили'))
section('compare','От NI-04.4.1 к NI-05.0',md('CHANGES'))
section('recover','Аварийный комплект',md('RECOVERY'))
bars='<p class="small">Имена групп получены из Android. Ширина блоков не означает размер. Номера LU, LBA, свободное место и корректность обеих GPT на Pixel не установлены.</p>'
for d,row in [('sda',['1–9 · служебные','10–17 · A','18–25 · B','26 · super','27 · userdata']),
              ('sdb',['10 компонентов ранней загрузки']),('sdc',['10 компонентов ранней загрузки']),
              ('sdd',['devinfo','mfg_data'])]:
    bars+='<div class="disk"><strong>'+d+'</strong>'+''.join('<span>'+x+'</span>' for x in row)+'</div>'
bars+='<div class="disk unknown"><strong>?</strong><span>Место под установку · подтверждено 0 байт</span></div>'
section('storage','Внутренний накопитель',bars+md('PARTITION_LAYOUT')+
        appendix('UFS_AUDIT','Контроллер, питание и калибровка PHY')+
        appendix('UFS_COMMAND_POLICY','Разрешённые операции и пределы фильтра')+
        appendix('STORAGE_PROBE','Изолированный Storage Probe'))
g=json.loads((out/'vm-tests/generations.json').read_text())
assert g['passed'] and g['e2fsck']=='clean' and len(g['boots'])==27
items=''
for ix,r in enumerate(g['boots'],1):
    items+='<li class="'+('cut' if r['power_cut'] else '')+'">'+str(ix)+'<span>'+escape(r['scenario'])+'</span></li>'
section('updates','Обновление и откат',flow('Подтверждено A','Подготовлено B','Попытка списана','Проверка B','B или откат')+
        '<p>Серия ARM64 QEMU. Янтарным отмечено принудительное выключение виртуальной машины. Время стенда не прогнозирует время на Pixel.</p><ol>'+items+'</ol>'+md('BOOT_AND_ROLLBACK'))
gallery=''
titles={'final-boot2':'Повторный вход','':'Phosh','settings':'GNOME Settings','monitor':'System Monitor','nautilus':'Nautilus',
        'loupe':'Loupe','firefox':'Firefox · about:support','osk':'Squeekboard','hidden':'Клавиатура скрыта'}
for path in sorted((out/'vm-tests/gui').glob('*.png')):
    caption='Настройки · 8a5ac402' if path.stem=='boot1-settings' else titles.get(path.stem.removeprefix('final-boot1').lstrip('-'),path.stem)
    gallery+=f'<figure><button type="button" aria-label="Увеличить {escape(caption)}"><img alt="{escape(caption)}" loading="lazy" src="{image(path)}"></button><figcaption>{escape(caption)}</figcaption></figure>'
assert gallery
section('graphics','Рабочий стол и приложения','<p>Снимки ARM64 QEMU на сборке 398c7283 и контрольный кадр 8a5ac402. Итоговый пакет b104c37c проверен отдельно в ARM64 qemu-user. Нажмите для увеличения. Программная отрисовка на virt не подтверждает Mali-G78.</p><div class="gallery">'+gallery+'</div>'+md('GTK_ACCELERATION'))
section('network','USB, HTTPS и телеметрия','''<div class="chart"><h3>Пик задержки в парном повторе потока</h3>
<p>Одинаковые 2 264 блока, одинаковая модель задержки диска. Оценка сравнивает два режима на стенде.</p>
<div>По одной записи · 2 806 мс</div><div class="track"><div style="width:93.53%"></div></div>
<div>Группами · 52 мс</div><div class="track"><div class="ok" style="width:1.73%"></div></div>
<p class="small">Вертикальная линия — прежний порог 1 500 мс. В исходном сеансе зафиксировано 1 871 мс.</p></div>'''+md('USB_NETWORK_FIX'))
section('wifi','BCM4389 и общая инфраструктура',md('WIFI_PORT')+appendix('HSI2_COMPATIBILITY','Матрица HSI2')+appendix('WLAN_CLIENT','Проверка клиента и ограничений'))
section('results','Результаты испытаний',md('REGRESSION_REPORT'))
section('limits','Оставшиеся ограничения',md('KNOWN_LIMITATIONS'))
section('next','Следующее испытание',md('PHYSICAL_TEST_PLAN'))
css=(Path(__file__).with_name('report.css')).read_text()
doc='''<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';img-src data:;script-src 'unsafe-inline'">
<title>Nura · NI-05.0 · Лабораторный отчёт</title><style>'''+css+'''</style>
<body><aside><div class="logo">nura<span>.</span></div><div class="serial">NI-05.0 / ORIOLE</div>
<nav>'''+''.join(nav)+'''</nav><button id="print">Печать отчёта</button></aside>
<main><header><div class="over">PIXEL 6 &nbsp; / &nbsp; GS101 &nbsp; / &nbsp; ARM64</div>
<h1>Аварийная загрузка<br>и рабочий стол</h1>
<p>Два отдельных RAM-комплекта подготовлены к испытанию владельцем. Физические испытания NI-05.0 не проводились.</p>
<div class="cards"><div><strong>2</strong>Открытых сценария</div><div><strong>27</strong>Загрузок поколений</div><div><strong>33</strong>Проверки накопителя</div><div><strong>0 Б</strong>Подтверждено для установки</div></div>
<div class="warning">Физические Storage Probe и Wi-Fi Probe заблокированы. Изменений на телефоне нет.</div></header>'''+''.join(parts)+'''
</main><dialog><button aria-label="Закрыть">×</button><img alt="Снимок QEMU"></dialog>
<script>
const d=document.querySelector('dialog');
document.querySelectorAll('figure button').forEach(b=>b.onclick=()=>{d.querySelector('img').src=b.querySelector('img').src;d.showModal()});
d.onclick=()=>d.close();
document.querySelector('#print').onclick=()=>{document.querySelectorAll('details').forEach(x=>x.open=true);window.print()};
const links=[...document.querySelectorAll('nav a')];
function mark(){let key=links[0];for(let l of links)if(document.querySelector(l.hash).getBoundingClientRect().top<170)key=l;links.forEach(l=>l.classList.toggle('active',l==key))}
mark();addEventListener('scroll',mark,{passive:true});
document.body.dataset.rendered='yes';
</script></body></html>'''
assert str(Path.home()) not in doc and '<script src=' not in doc
(folder/'NI-05.0.html').write_text(doc)
