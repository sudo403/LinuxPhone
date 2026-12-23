"""Recompute public timing observations without exporting raw device data."""
import os
from pathlib import Path
from lab.timer.timing import parse

root=Path(os.environ['P'])/'logs'
def sample(pattern,expected):
    run,=root.glob(pattern)
    log,=run.glob('*/events.jsonl')
    start,events=parse(log)
    last={}
    gaps=[]
    for when,kind,port in events:
        if kind=='remove':last[port]=when
        elif port in last:
            begin=last.pop(port)
            gap=round((when-begin)*1e6)
            gaps.append(gap)
            if gap in expected:
                print(pattern.split('.')[0],'remove/add',f'{begin:.6f}',f'{when:.6f}', 'gap_us',gap)
    assert all(g in gaps for g in expected)
    if pattern.startswith('timer'):
        assert (run/'android.json').read_bytes()==(run/'after.json').read_bytes()
        assert (run/'before.json').read_bytes()==(run/'now.json').read_bytes()
        assert 'Booting' in (run/'fb.raw').read_text() and start
        print('Android equal, Fastboot before==now, OKAY',round(start,6))
        if pattern.startswith('timer7.'):
            assert (run/'reasons-complete.log').read_text().splitlines()[1:]==['watchdog,apc,early','watchdog','1']
            print('reason after completion: watchdog,apc,early / watchdog / 1')
        return gaps[1]
sample('first.*',[2218287,16339306])
sample('avb.*',[302667731,18388223])
a=sample('timer27.*',[54785102])
b=sample('timer7.*',[35085495])
assert a-b==19699607
print('difference_us',a-b,'residual_us',20000000-(a-b))
