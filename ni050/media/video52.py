"""Build a standalone local playback measurement for the regular browser."""
import base64
from pathlib import Path
p=Path(__file__).resolve().parents[5]
target=p/'outputs/oriole-interactive-05.2/video/video52.html'
html="""<!doctype html><html lang="ru"><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; media-src data:; script-src 'unsafe-inline'; style-src 'unsafe-inline'">
<title>Nura · кадры Firefox</title><style>
body{background:#112739;color:#f1f8f9;font:17px/1.45 system-ui;max-width:48rem;margin:1.2em auto;padding:0 12px}
video{background:#09131a;width:100%;aspect-ratio:16/9}button{font:inherit;font-weight:700;background:#80e0bd;border:none;border-radius:6px;padding:.55em;margin:.2em}
p,li{max-width:36em}h1{font-size:1.5em}small{color:#91dace}
</style><small>NI-05.2 · H.264 · Локальный тест</small>
<h1>Сколько кадров показал Firefox</h1>
<p>Каждый ролик длится пять секунд. Счётчики относятся к одному проходу. Сравнивайте результаты при одинаковой яркости. При нагреве остановите тест.</p>
<video id="player" controls muted playsinline></video><div id="controls"></div>
<p id="statusline" aria-live="polite">Выберите режим.</p><ol id="results"></ol>
<p>Тип декодера проверьте отдельно в about:support и about:media. Счётчики страницы не различают CPU и аппаратный декодер.</p>
<script>const clips={"""
for size,fps in [('1280x720',30),('1920x1080',30),('1920x1080',60)]:
    data=(p/f'work/ni052/video52/test-{size}-{fps}.mp4').read_bytes()
    html+=f'"{size} · {fps} FPS":"data:video/mp4;base64,'+base64.b64encode(data).decode()+'",'
html+="""};
const v=document.getElementById('player'),statusline=document.getElementById('statusline');
let label='',start=0;
for (const [name,src] of Object.entries(clips)) {
 const b=document.createElement('button'); b.textContent=name;
 b.onclick=()=>{label=name;v.src=src;v.play().catch(()=>statusline.textContent='Ошибка воспроизведения')};
 document.getElementById('controls').append(b);
}
v.onplaying=()=>{if(!start)start=performance.now();statusline.textContent=label+' · идёт воспроизведение'};
v.onloadstart=()=>{start=0};
v.onended=()=>{const q=v.getVideoPlaybackQuality(),li=document.createElement('li');
 li.textContent=label+' · кадров '+q.totalVideoFrames+' · пропущено '+q.droppedVideoFrames+
 ' · '+((performance.now()-start)/1000).toFixed(2)+' с · '+new Date().toISOString();
 document.getElementById('results').prepend(li);statusline.textContent='Готово';start=0};
</script></html>"""
target.write_text(html)
