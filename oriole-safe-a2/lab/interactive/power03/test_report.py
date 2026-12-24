"""Offline regression using a temporary folder. No device discovery or process launch."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import report


def run():
    with tempfile.TemporaryDirectory() as scratch:
        d=Path(scratch)
        (d/'run').mkdir()
        data=('ORIOLE HEARTBEAT 00000000-0000-0000-0000-000000000000 1\n'
              'NURA NI-03 SUP=1 beat=1 uptime_ms=1250 app=1 frames=44 reason=0\n'
              'NURA DETAIL PM fg=1 raw=65532 brid=2 cnhs_present=1 overflow=1 offset=655 '
              'cycles=1310 plausible=1 boot_repsoc_q8=24576 reported_soc=96 '
              'task=11520 boot_capnom_raw=1785 health10=760 full_mah=3440 design_mah=4524\n')
        sample='NI03-ILIM tcpm_ua=0 request_ua=500000 rc=0 cached_ua=500000 cnfg09=247 chgprot=0'
        data+=f'ORIOLE KMSG offset=0 bytes={len(sample)}\n{sample}\n'
        (d/'run/events.jsonl').write_text(json.dumps(dict(source='phone',text=data,utc='00:00'))+'\n')
        (d/'desktop.log').write_text('<script>bad</script>')
        report.report(d)
        o=json.loads((d/'observations.json').read_text())
        assert o['observer']['accepted_estimate']==1310
        assert o['observer']['boot_nominal_mah']==3570
        assert o['limits'][0]['hw_ua']==3000000 and o['limits'][0]['auto_disabled']==1
        assert json.loads((d/'power-report.json').read_text())[0]['pm_detail']['health10']==760
        html=(d/'session-report.html').read_text()
        assert 'NI-03' in html and '&lt;script&gt;bad' in html
        p=dict(o['observer'],fg=1,raw=65532)
        assert report.observer_snapshot(p)['accepted_estimate']==1310
        for k,v in dict(plausible=0,overflow=None,offset=0,raw=None,cycles=655,fg=-19).items():
            assert report.observer_snapshot(dict(p,**{k:v}))['accepted_estimate'] is None
        for raw in range(256):
            row=report.input_limits([sample.replace('cnfg09=247',f'cnfg09={raw}')])[0]
            assert row['hw_ua']==(max(100000,((raw%128)+1)*25000) if raw%128 else None)
        if len(sys.argv)==2:
            old=Path(sys.argv[1])
            out=d/'ni02'
            report.one(next(old.glob('*/events.jsonl')),out)
            for f in out.rglob('*'):
                if f.is_file():
                    assert f.read_bytes()==(old/f.relative_to(out)).read_bytes(),f.name
    print('power03 report OK')


if __name__=='__main__':
    run()
