"""Offline VM assertions. Print aggregate results, never copy a guest journal."""
from pathlib import Path
import re,sys

def load(p):
    raw=(Path(p)/'serial').read_text(errors='replace')
    assert not re.search(r'Kernel panic|Out of memory: Killed|BUG: unable|Oops:|invoked oom-killer',raw)
    assert 'NURA VM ARM64 digest + mounts OK' in raw and 'NURA Phoc renderer=pixman' in raw
    samples={}
    kills=[]
    for line in raw.splitlines():
        m=re.search(r'NI03 sample (\d+) ready=(\d) fallback=(\d) MemTotal:\s+(\d+) kB MemAvailable:\s+(\d+) kB SwapTotal:\s+(\d+) kB',line)
        if not m:continue
        t,ready,fb,total,avail,swap=map(int,m.groups())
        assert not swap and not (ready and fb) and t not in samples
        pids=dict(re.findall(r'(phoc|phosh|squeekboard)=(\d+)',line))
        if ready:assert len(pids)==3
        if 'VM-only stop' in line:
            assert ready and ('stop Phoc pid '+pids['phoc']+' rc=0') in line
            kills.append(t)
        samples[t]=(ready,fb,pids,(total-avail)/1024)
    assert list(samples)==list(range(0,max(samples)+1,30))
    return raw,samples,kills

def double(p):
    raw,s,k=load(p)
    assert 'NURA GPU unavailable' in raw and len(k)==2 and s[k[0]][2]['phoc']!=s[k[1]][2]['phoc']
    assert 'start-limit-hit' in raw and 'Finished Hand off to diagnostic supervisor' in raw
    assert s[max(s)][:2]==(0,1)
    print('PASS gpu to pixman, two Phoc deaths at',*k,'terminal fallback flag, no physical UI test')

def soak(p):
    raw,s,k=load(p)
    assert max(s)>=1800 and k==[300]
    assert raw.count('NURA_PHOSH_UP')==2
    first=next(t for t in s if s[t][0])
    after=next(t for t in s if t>300 and s[t][0])
    assert after<=420 and all(s[300][2][x]!=s[after][2][x] for x in s[300][2])
    for t,(r,f,pids,used) in s.items():
        assert f==0
        if first<=t<=300:assert r and pids==s[300][2]
        if t>=after:assert r and pids==s[after][2]
    print('PASS duration',max(s),'samples',len(s),'ready samples from',first,'recovered by',after,'no OOM, panic, swap or further PID changes')
    print('MemTotal minus MemAvailable, MiB, peak %.1f, end %.1f' % (max(a[3] for a in s.values()),s[max(s)][3]))

if __name__=='__main__':
    if not __debug__:raise SystemExit('assertions required')
    double(sys.argv[1])
    soak(sys.argv[2])
