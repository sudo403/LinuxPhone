"""One offline stage at a time. No execution, transport or eligibility output."""
import argparse
import json
from shadow import GAP, ZONES
from topology import runtime, CPU

SECONDS = dict(A=15,B=5,C=2,D=15,E=2,F=2,G=15,H=1)
EVIDENCE = dict(A='idle', B='plausible', C='bindings', D='readback', E='gpu_trace',
                F='daily_task', G='recovery', H='android_verified')


def assess(stage, packet):
    def result(status, reason):
        return dict(stage=stage, verdict=status, reason=reason, physical_allowed=False)
    if stage not in SECONDS:
        raise ValueError('one stage only')
    if stage=='H':
        return result('observed','return') if all(packet.get(x) is True for x in
            ('orderly_exit','android_verified','identity_unchanged')) else result('stop','return unknown')
    if not all(packet.get(k) is True for k in ('guard','owner','admitted','caps_preserved')):
        return result('stop','admission')
    if stage!='A' and packet.get('prior')!=chr(ord(stage)-1):
        return result('stop','prior')
    rows=packet['rows']
    if not rows:
        return result('stop','missing')
    last=-1
    for r in rows:
        t=r.get('us')
        if type(t) is not int or t<=last or (last>=0 and t-last>GAP):
            return result('stop','timeline')
        last=t
        if (r.get('action') not in ('NATIVE','WATCH') or r.get('faults')!=[] or
                r.get('limited')!=0 or r.get('clock')!='batch' or r.get('hot') or r.get('hard')):
            return result('stop','thermal')
        for name in ZONES:
            z=r['zones'].get(name,{})
            if not (0<=z.get('age_us',-1)<=GAP and
                    (-40<=z['C']<42 if name=='bat' else 0<=z['C']<70)):
                return result('stop','zone:'+name)
        m=r['telemetry']
        if not (m.get('usb') is True and m.get('guard_alive') is True and m.get('reason')==0
                and m['available_kB']>=65536 and 15<m['battery']<=100):
            return result('stop','health')
        if stage in 'DEFG':
            seen=set()
            for p in m['policies']:
                if (p['format']!='X036' or p['clock_error'] or not 0<=r['now_us']-p['us']<=GAP
                        or p['errno'] or p['governor']!=2 or p['state'] not in (0,1,2)
                        or not 0<=p['duration_us']<=1_000_000 or p['readback_khz']<=0
                        or (p['state']!=1 and p['readback_khz']>p['request_khz'])):
                    return result('stop','QoS')
                seen.add(p['policy'])
            if seen!=set(CPU.values()):
                return result('stop','policy coverage')
    span=(last-rows[0]['us'])/1e6
    if span>dict(E=3,F=5).get(stage,60):
        return result('stop','deadline')
    if span<SECONDS[stage] or packet.get(EVIDENCE[stage]) is not True:
        return result('incomplete','evidence')
    if stage in 'CDEFG':
        audit=runtime(packet['snapshot'],packet.get('previous'))
        if audit['faults']:
            return result('stop',audit['faults'])
    if stage in 'DEFG' and any(p['state']==1 for p in rows[-1]['telemetry']['policies']):
        return result('incomplete','pending')
    return result('observed',EVIDENCE[stage])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('stage',choices=list(SECONDS))
    parser.add_argument('evidence',type=argparse.FileType('r'))
    args=parser.parse_args()
    try:
        verdict=assess(args.stage,json.load(args.evidence))
    except (KeyError,TypeError,ValueError,AttributeError,IndexError):
        verdict=dict(verdict='stop',reason='malformed',physical_allowed=False)
    print(json.dumps(verdict))
    raise SystemExit(verdict['verdict']!='observed')
