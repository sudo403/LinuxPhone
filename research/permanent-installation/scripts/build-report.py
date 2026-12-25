#!/usr/bin/env python3
"""Re-render the checked-in HTML shell from all Russian Markdown reports."""
from pathlib import Path
import html,re,markdown
r=Path(__file__).resolve().parents[1]
p=r/'index.html';s=p.read_text()
order=['INSTALLATION_FEASIBILITY','BOOT_ARCHITECTURE','PARTITION_MAP','UFS_RESEARCH','STORAGE_ARCHITECTURE','FILESYSTEM_COMPARISON','PERSISTENT_ROOTFS','UPDATE_STRATEGY','RECOVERY_STRATEGY','VIRTUAL_PROTOTYPE','INSTALLATION_ROADMAP','HARDWARE_READINESS','BLOCKERS']
parts=[]
for n in order:
 text=(r/(n+'.md')).read_text();content=markdown.markdown(text,extensions=['tables','fenced_code'])
 parts.append('<section id="'+n+'">'+content+'<a href="'+n+'.md">Markdown ↗</a></section>')
s=re.sub(r'<main>.*?</main>','<main>'+''.join(parts)+'</main>',s,flags=re.S)
s=s.replace('</style>','table{display:block;overflow:auto;border-collapse:collapse;font-size:.86rem}th,td{padding:.75rem;border:1px solid #354258;text-align:left;min-width:135px}th{background:#1b2b41;color:#a5e9d6}code{font-size:.9em;color:#aedbd3}img{max-width:100%;height:auto;border-radius:12px}li{margin:.4em 0}h1{font-size:2rem}header h1{font-size:clamp(2.5rem,7vw,5.4rem)}</style>') if 'table{display:block' not in s else s
s=re.sub(r'<div class="metrics">.*?</header>', '''<div class="metrics">
<div class="metric"><b>3 / 3</b>минимальные загрузки, включая восстановление после SIGKILL</div>
<div class="metric"><b>512 МиБ</b>виртуальный ext4 для Phosh</div>
<div class="metric"><b>GSettings</b>обои сохранены после перезагрузки</div></div>
<p class="warning">Проверены отдельные файловые образы QEMU с внешним ядром.
UFS выключен. Подписанное обновление базовой системы, загрузка и восстановление Pixel не проверены.</p></header>''',s,flags=re.S)
p.write_text(s)
