"""Build the self-contained Russian report from reviewed, local results."""
import base64
from html import escape
import hashlib
import re
from pathlib import Path
import markdown

root = Path(__file__).resolve().parents[4]/'outputs/oriole-interactive-05.2'
sections = '''REPORT-052 CHANGES PHYSICAL_TEST_PLAN HARDWARE_SUPPORT_MATRIX
REGRESSION_REPORT HARDWARE_BLOCKERS WIFI_BRINGUP WIFI_PROVISIONING BLUETOOTH_BRINGUP
AUDIO_BRINGUP UFS_BRINGUP STORAGE_AND_INSTALLATION PERSISTENT_SYSTEM RECOVERY POWER_MANAGEMENT
BATTERY_HEALTH SENSORS CAMERAS GNSS MODEM VIDEO_DECODING GRAPHICS_AND_GESTURES BACK_GESTURE
LOCK_SCREEN USER_SECURITY USB_DEVELOPMENT KNOWN_ISSUES HANDOFF SOURCE_REFERENCES BUILD'''.split()
pictures = {
    'settings':'Настройки GNOME · выбор фона',
    'mobile':'Phosh Mobile Settings · первый экран',
    'monitor':'Системный монитор · ресурсы виртуальной машины',
    'loupe':'Loupe · локальное изображение',
    'osk':'Клавиатура · видна на экране ввода',
    'hidden':'То же поле после скрытия клавиатуры',
    'nautilus':'Nautilus · окно ещё загружает каталог',
    'softpipe':'Системный монитор · отдельный тест softpipe',
    'firefox':'Firefox · интерфейс браузера до заполнения about:support',
}
style = """
*{box-sizing:border-box}body{margin:0;background:#edf2f2;color:#122b34;font:17px/1.6 system-ui,sans-serif}
main,header div,nav div{max-width:1150px;margin:auto;padding:1.4rem}
header{background:#102d3b;color:#f7fbfc;border-bottom:5px solid #42d4bb}
header h1{font-size:clamp(32px,5vw,60px);line-height:1.16;margin:.3em 0}
header small{color:#8be2d1;letter-spacing:.11em}
header p{max-width:72ch}nav{background:white}nav div{display:flex;flex-wrap:wrap;gap:1rem}
a{color:#006366;text-underline-offset:3px}section{background:white;padding:clamp(12px,3vw,36px);margin:0 0 1.2em;border-radius:12px;overflow-wrap:anywhere}
h2,h3,h4{line-height:1.25;color:#163b4d}section h2:first-child{margin-top:0}h3{margin-top:1.6em}
.table{overflow:auto}table{border-collapse:collapse;width:100%;font-size:.92em;line-height:1.45}th,td{padding:10px;text-align:left;vertical-align:top;border-bottom:1px solid #cedcde;min-width:135px}
th{background:#d3ebe8}tbody tr:nth-child(even){background:#f6f9f9}td:first-child{font-weight:600}
pre{background:#112c3b;color:#d6fbef;overflow:auto;padding:16px;border-radius:7px;font-size:14px}code{font-family:monospace}
.gallery{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:20px}
figure{margin:0;background:#f2f6f7;border:1px solid #dfebea;text-align:center;padding:12px;border-radius:10px}figure img{height:auto;width:100%;max-width:245px}figcaption{font-size:14px}
.index{columns:2;column-gap:2rem}.index li{break-inside:avoid;margin-bottom:.32em}svg{width:100%;min-width:650px}
.top{float:right;font-size:14px;margin-left:1rem}small{font-weight:600}li{margin:.32em 0}
@media(max-width:650px){.index{columns:1}main{padding:8px}body{font-size:16px}}
@media print{body{background:white;font-size:10pt}.top,nav{display:none}section{padding:0}figure,tr,svg{break-inside:avoid}.gallery{grid-template-columns:repeat(3,1fr)}pre{white-space:pre-wrap;color:black;background:#eee}td,th,svg{min-width:0}}
"""


def flow(title, rows):
    content = []
    for i, row in enumerate(rows):
        y = 10+66*i
        for j, label in enumerate(row):
            x = 7+245*j
            fill = ['#15495e','#17695e','#286563','#855016' if i==len(rows)-1 else '#15495e'][j]
            content.append(f'<rect x="{x}" y="{y}" width="219" height="52" rx="8" fill="{fill}"/>'
                           f'<text x="{x+109}" y="{y+32}" fill="white">{escape(label)}</text>')
            if j<3:
                content.append(f'<text x="{x+232}" y="{y+32}" fill="#13465b">→</text>')
    return (f'<h3>{title}</h3><div class="table"><svg viewBox="0 0 970 {len(rows)*66+10}" role="img" '
            f'aria-label="{title}" font-size="15" text-anchor="middle">'+''.join(content)+'</svg></div>')


def figure(path, caption):
    data = base64.b64encode((root/'vm-tests'/path).read_bytes()).decode()
    return f'<figure><img loading="lazy" alt="{caption}" src="data:image/png;base64,{data}"><figcaption>{caption}</figcaption></figure>'


def document(name):
    source = (root/(name+'.md')).read_text()
    html = markdown.markdown(source, extensions=['tables','fenced_code','sane_lists'])
    html = re.sub(r'<(/?)h([1-5])>',lambda m:f'<{m[1]}h{int(m[2])+1}>',html)
    html = html.replace('<table>', '<div class="table"><table>').replace('</table>', '</table></div>')
    for target in sections:
        html = html.replace('href="'+target+'.md"', 'href="#'+target+'"')
    html = re.sub('href="(?!https?://|#|[.][.]/)([^"]+)"',r'href="../\1"',html)
    return '<section id="'+name+'"><a class="top" href="#index">К разделам ↑</a>'+html+'</section>'


def render():
    parts = [f'''<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>NI-05.2 · Nura Linux · Pixel 6</title><style>{style}</style>
<header><div><small>NURA LINUX　/　ORIOLE　/　GS101</small>
<h1>NI-05.2 · Подготовка к испытанию на Pixel 6</h1>
<p>Одна временная загрузка для Wi-Fi, Bluetooth и звука. Аппаратных запусков этой версии ещё не было. Доступ к внутреннему накопителю закрыт.</p></div></header>
<nav><div><a href="#PHYSICAL_TEST_PLAN">Запуск</a><a href="#HARDWARE_SUPPORT_MATRIX">Поддержка</a><a href="#gallery">Экраны</a>
<a href="#REGRESSION_REPORT">Испытания</a><a href="#HARDWARE_BLOCKERS">Ограничения</a><a href="#images">SHA-256</a></div></nav><main>''']
    parts.append(document(sections[0]))
    parts.append('<section id="index"><h2>Разделы отчёта</h2><ol class="index">')
    for name in sections:
        label=(root/(name+'.md')).read_text().splitlines()[0].strip('# ')
        parts.append(f'<li><a href="#{name}">{escape(label)}</a></li>')
    parts.append('</ol></section><section><h2>Путь от запуска к результату</h2>')
    parts.append(flow('Загрузка и возврат', [
        ['Android A2 и допуск','Fastboot · только RAM','Phosh + ACM + NCM','Проверка Android'],
        ['Независимый Recovery','Свои ядро и PID 1','Кнопки, экран и ACM','Проверка Android'],
        ['Виртуальный диск','Проверка A или B','Пробный запуск B','При отказе — A'],
        ['Storage Probe','Проверка допуска','Нет данных handoff','STOP до host / DMA']]))
    parts.append(flow('Аппаратные зависимости',[
        ['HSI2 → PCIe1','BCM4389 + DHD','wlan0 + NetworkManager','DHCP → TLS → APK'],
        ['UART16 + serdev','ROM → HCD → HCI','BlueZ + WirePlumber','HID / A2DP'],
        ['PipeWire → Nura_USB','FIFO → SSH','NCM → pacat','Динамики ноутбука'],
        ['HSI2 + VCC / VCCQ','PHY → UniPro','UFS → LU → GPT','Только виртуально']]))
    parts.append('<p>PCIe1 и UFS используют общие ресурсы HSI2. Для них собраны разные ядра. Ветвь с поколениями A и B проверена на виртуальном диске.</p></section>')
    for name in sections[1:]:
        parts.append(document(name))
        if name=='REGRESSION_REPORT':
            parts.append('<section id="gallery"><h2>Экраны ARM64 QEMU</h2><p>Настоящие окна Stable в Phosh и Phoc. Работа с программной графикой. Снимки первого буфера не гарантируют полной загрузки содержимого.</p><div class="gallery">')
            for key, label in pictures.items():
                parts.append(figure('gui/boot1-'+key+'.png',label))
            parts.append(figure('recovery/menu.png','Recovery · результат отрисовки в памяти со стендовыми значениями'))
            parts.append('</div><h3>Отдельный прототип Phosh</h3><p>Эти два кадра получены в другой ARM64 VM. Тестовые ELF в штатные образы не установлены. Никакие цифры не вводились.</p><div class="gallery">')
            parts.append(figure('ui/locked.png','Заблокированный экран перед движением вверх'))
            parts.append(figure('ui/keypad.png','Штатный запрос кода после жеста в свободной области'))
            parts.append('</div></section>')
    parts.append('<section id="images"><h2>Контроль образов</h2><div class="table"><table><tr><th>Файл</th><th>Размер, Б</th><th>SHA-256</th></tr>')
    for name in ('connectivity','desktop','rescue','storage-probe'):
        for f in ('boot.img','vendor_boot.img','ram-overlays.img','Image','gs101-oriole.dtb','nura.sqfs'):
            file=root/name/f
            if f=='nura.sqfs' and name in ('rescue','storage-probe'):continue
            with file.open('rb') as stream:
                sha=hashlib.file_digest(stream,'sha256').hexdigest()
            parts.append(f'<tr><td>{name}/{f}</td><td>{file.stat().st_size:,}</td><td><code>{sha}</code></td></tr>')
    parts.append('</table></div><p>Сверьте <a href="../SHA256SUMS">манифест</a> по отдельно полученному SHA-256. <a href="../REVISION">Ревизия исходников</a>.</p></section></main></html>')
    (root/'reports/NI-05.2.html').write_text('\n'.join(parts))


if __name__ == '__main__':
    render()
