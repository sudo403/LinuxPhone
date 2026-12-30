"""Offline, searchable report. All media come from reviewed local VM captures."""
import base64, markdown, posixpath, re

def render(o,rev,files):
    sections=[
        ('review','Результаты','REPORT-060.md'),('owner','Команды и этапы','README.md'),
        ('hw','Оборудование','userspace/HARDWARE.md'),('factory','Google A2','userspace/FACTORY_COMPATIBILITY.md'),
        ('install','UFS и установка','storage/INSTALLATION.md'),('update','A/B и откат','storage/UPDATE_ARCHITECTURE.md'),
        ('rescue','Recovery','rescue/RECOVERY.md'),('sources','Исходники','SOURCE_COMPARISON.md'),('build','Сборка','BUILD_INSTRUCTIONS.md')]
    nav=''.join(f'<a href="#{key}">{name}</a>' for key,name,_ in sections)
    content=''
    for key,name,path in sections:
        body=markdown.markdown((o/path).read_text(),extensions=['tables','fenced_code'])
        def relative(match):
            dest=match[1]
            if dest.startswith(('https://','#')):
                return match[0]
            dest=posixpath.normpath(posixpath.join(posixpath.dirname(path),dest))
            if dest.startswith(('../','/')) or not (o/dest).is_file():
                raise ValueError(dest)
            target=next(('#'+k for k,_,f in sections if f==dest),dest)
            return f'href="{target}"'
        body=re.sub('href="([^"]+)"',relative,body)
        body=body.replace('<table>','<div class="wide"><table>').replace('</table>','</table></div>')
        if key=='hw':
            body='<label>Фильтр таблиц <input type="search" id="query" placeholder="Wi-Fi, звук, UFS…"></label> <output id="count"></output>'+body
        content+=f'<section id="{key}">{body}</section>'
    gallery=''
    for path,desc in [('rescue/menu.png','QEMU user · код меню Recovery с тестовыми показаниями'),
                      ('vm/prompt.png','QEMU system · локальная настройка учётной записи'),
                      ('vm/login.png','QEMU system · локальный вход lab'),
                      ('vm/desktop.png','QEMU system · блокировка Phosh после входа'),
                      ('vm/session.png','QEMU system · сеанс после разблокировки')]:
        if path in files:
            src=base64.b64encode((o/path).read_bytes()).decode()
            gallery+=f'<figure><img src="data:image/png;base64,{src}" alt="{desc}"><figcaption>{desc}</figcaption></figure>'
    bars=''
    for name,path in [('Эталон','reference/reference-rootfs.sqfs'),('Nura','userspace/rootfs.sqfs'),
                      ('Ядро','native/Image'),('Модули','native/modules.sqfs'),('Rescue','rescue/recovery-kit.tar.gz')]:
        size=files[path]['bytes']/2**20
        bars+=f'<div class="bar">{name}<meter min="0" max="900" value="{size}"></meter><b>{size:.1f} МиБ</b></div>'
    (o/'index.html').write_text("""<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>Nura Linux NI-06.0 · Native Hardware Integration &amp; Installation</title>
<style>
*{box-sizing:border-box}html{scroll-padding-top:5rem}body{margin:0;background:#eef3f4;color:#153341;font:16px/1.6 system-ui;overflow-wrap:anywhere}
header{background:#082537;color:#f6ffff;padding:3rem max(5vw,calc(50% - 610px))}header h1{font-size:clamp(2rem,5vw,4rem);letter-spacing:-.04em;line-height:1;margin:.6em 0 .2em}
header small{color:#6ce5bf;letter-spacing:.15em}header strong{display:block;color:#ffd387;margin-top:1.5rem}
nav{position:sticky;top:0;display:flex;justify-content:safe center;gap:1.2rem;overflow:auto;white-space:nowrap;background:#12394b;padding:1rem;z-index:2}
nav a{color:white;text-decoration:none}nav a:hover,nav a:focus{color:#6ce5bf;text-decoration:underline}
main{max-width:1260px;margin:auto;padding:1rem}section{background:white;border-radius:16px;padding:clamp(1rem,3vw,2.4rem);margin:1rem auto}
section:target{box-shadow:inset 4px 0 #08816a}h1,h2{line-height:1.25}h2{color:#176056;margin-top:1.8rem}p,li{max-width:96ch}li+li{margin-top:.55rem}
.wide,pre{overflow:auto}table{border-collapse:collapse;width:100%;font-size:.9rem}td,th{text-align:left;min-width:10rem;vertical-align:top;padding:.7rem;border-bottom:1px solid #d9e4e4}
th{background:#173c4a;color:white}tr:nth-child(even){background:#f3f8f8}td:first-child{font-weight:650}code{font-size:.93em}pre{padding:1rem;background:#102b39;color:white;border-radius:8px}
a{color:#06675d}input{padding:.75rem;border:1px solid #69999c;border-radius:7px;max-width:100%;font-size:1rem}
.gallery{display:grid;grid-template-columns:repeat(auto-fit,minmax(185px,1fr));gap:1rem}figure{margin:0}figcaption{font-size:.85rem}img{width:100%;height:430px;object-fit:contain;cursor:zoom-in;background:#edf4f5}
img.big{position:fixed;inset:0;height:100vh;width:100vw;z-index:4;background:#000d;cursor:zoom-out}
.bar{display:grid;grid-template-columns:5rem 1fr 6rem;gap:.65rem;align-items:center}meter{width:100%;height:1.7rem}.bar b{text-align:right;font-size:.85rem}
@media print{nav,input{display:none}section{break-before:page;padding:0}td,th{min-width:0;font-size:8pt}pre{white-space:pre-wrap}}
</style>
<header><small>ORIOLE / GS101 · ARM64</small><h1>Nura Linux NI-06.0</h1>
Native Hardware Integration &amp; Installation
<strong>Только стенд · Установка на Pixel заблокирована</strong>
"""+rev+"""</header><nav>"""+nav+"""<a href="#screens">Снимки</a></nav><main>
<section><h1>Состав выпуска</h1><p>1 087 пакетов Nura · 790 подписанных модулей · 4 профиля загрузки · отдельный Rescue</p>"""+bars+"""
<p>Размеры файлов на единой шкале до 900 МиБ. <a href="manifest.json">Манифест</a> · <a href="SHA256SUMS">SHA-256</a></p></section>
<section id="screens"><h1>Виртуальный стенд</h1><p>Снимки эмулятора. Нажмите для увеличения. Физической загрузки этой версии не было.</p><div class="gallery">"""+gallery+"""</div></section>"""+content+"""
</main><script>
const q=document.querySelector('#query'),rows=[...document.querySelectorAll('#hw tbody tr')];
function filter(){let visible=0;for(const row of rows){row.hidden=!row.textContent.toLowerCase().includes(q.value.trim().toLowerCase());if(!row.hidden)visible++}
document.querySelector('#count').textContent=visible+' из '+rows.length}
q.oninput=filter;filter();
for(const img of document.images){img.tabIndex=0;img.onclick=()=>img.classList.toggle('big');img.onkeydown=e=>{if(e.key==='Enter')img.click()}}
document.onkeydown=e=>{if(e.key==='Escape')document.querySelector('img.big')?.classList.remove('big')}
</script></html>""")
