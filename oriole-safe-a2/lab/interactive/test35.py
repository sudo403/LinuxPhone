"""Replay real local logs in a separate report directory. No device client."""
from pathlib import Path
import json,os,tempfile
from lab.interactive import diagnosis35 as d,eligibility341 as e,report
from PIL import Image
def check():
    for kind in ('thermal','leaders','flight','budget'):
        body='N32 '+kind+' '+' '.join(map(str,range(20)))
        assert report.perf32(dict(source='performance',text=body))['kind']==kind
        assert not report.perf32(dict(source='performance',text=body+' 0'))
        assert not report.perf32(dict(source='performance',text=body+' x'))
    assert 'датчиков' in d.outcome([dict(reason=6)],[dict(kind='limits',mask=8)])
    assert 'пользователем' in d.outcome([dict(reason=2)],[])
    assert 'графического' in d.outcome([dict(reason=7)],[])
    assert not d.outcome([],[])
    p=Path(os.environ['P'])
    for file in (Path(os.environ['X'])/'root/usr/share/backgrounds/nura').glob('*.png'):
        with Image.open(file) as im:
            im.load()
            assert im.size==(1080,2400)
    logs=p/'logs'
    root=Path(tempfile.mkdtemp(dir=os.environ['X'],prefix='reports35.'))
    for name in ('9ord7txd','09njkgk9','pati_ndl','yw7ylmwo','jsk1ifek','aabkkf2n','i9jev0qs'):
        run=logs/('ni.'+name)
        dest=root/name
        path,=run.glob('*/events.jsonl')
        report.one(path,dest)
        status=e.data(dest,'session-status')
        if name=='aabkkf2n':assert '92 °C' in status['phase']
        if name!='pati_ndl':continue
        assert '73 °C' in d.summarize(run) and '73 °C' in d.live(run) and '73 °C' in status['phase']
        assert e.data(dest,'composition')['correlated']
        lines=e.timeline(run,e.data(dest,'display-report'),e.data(dest,'performance'))
        assert len([x for x in lines if x.startswith('Reason ')])==1
        assert any(x.startswith('Completion') and 'beats=0 ' in x for x in lines)
        assert all(any(x.startswith('Desktop '+s) and 'beats=0 ' not in x for x in lines) for s in ('startup','ready','idle','interactive','shutdown'))
        assert 'desktop_p95' in (dest/'session-report.html').read_text()
    print('PASS NI-03.5 seven sessions, desktop phases, trip, replay, offline report',root)
if __name__=='__main__':check()
