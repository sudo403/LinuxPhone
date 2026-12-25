"""Build a local shareable chart without raw logs, identifiers or screenshots."""
from pathlib import Path
import base64,hashlib,html,json,sys
from lab.interactive.report import CSS,JS,chart_data
from lab.interactive.diagnosis35 import enrich,load,summarize

def build(source,out):
    power=load(source,'power-report',[])
    frames=load(source,'performance',[])
    display={x['beat']:x for x in load(source,'display-report',[])}
    graphics={x['beat']:x for x in load(source,'graphics-report',[])}
    data=[{**x,**display.get(x['beat'],{}),**graphics.get(x['beat'],{})} for x in power]
    assert data and frames
    values=chart_data(enrich(data,frames))
    values['charts']={k:v for k,v in values['charts'].items() if v and k not in
                      ('FPS интерфейса','Время кадра интерфейса, мс','Частота ввода, Гц')}
    payload=html.escape(json.dumps(values,separators=(',',':')))
    digest=base64.b64encode(hashlib.sha256(JS.encode()).digest()).decode()
    # Source is a closed local trial. Only the derived, numeric timeline leaves it.
    title='Nura · NI-03.4.2 на Pixel 6 · повторный анализ NI-03.5'
    summary=html.escape(summarize(source).partition(' · ')[2])
    with out.open('x') as f:
        f.write(f"""<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'sha256-{digest}'">
<title>{title}</title><style>{CSS}</style><h1>{title}</h1><pre>{summary}</pre>
<p>Физический сеанс до изменения политики. Причина 6 вместе с маской 128 указывает на CPU Big. Пробелы в FPS обозначают окна без измеренных интервалов. Новых физических замеров нет.</p>
<nav><label for="pos">Linux</label><input id="pos" type="range" min="0" step="1"><output id="clock"></output></nav>
<section id="graphs"></section><div id="stats" hidden>{payload}</div><script>{JS}</script></html>""")
if __name__=='__main__':build(Path(sys.argv[1]),Path(sys.argv[2]))
