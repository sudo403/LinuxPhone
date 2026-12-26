"""Offline DT/policy consistency and evidence checks. No actuator or phone access."""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
CFG = json.loads((HERE/'policy.json').read_text())
CPU = {'big':6, 'mid':4, 'little':0}
CDEV = {z:'cpufreq-cpu'+str(i) for z,i in CPU.items()} | {'g3d':'devfreq-1c500000.gpu'}


def check(ok, why):
    if not ok:
        raise ValueError(why)


def header(p):
    q=p['qualification']
    check(p['mode']=='qualification' and p['sensor_failure']=='stop' and
          p['future_return_mC']==dict.fromkeys(['big','mid','little','g3d','tpu','isp']),
          'physical handover not qualified')
    check(p['limits_kHz']==dict(little=1803000,mid=2253000,big=2802000,g3d=848000),'stock limits')
    check([q[k] for k in ('guard_mC','emergency_mC','battery_dC','battery_emergency_dC')]
          ==[70000,90000,420,460],'guard mismatch')
    check(q['legacy_kHz']==[[1803000,1328000,1098000,738000],[1999000,1491000,1197000,799000],
                            [1745000,1277000,851000,500000]],'physical ceiling')
    caps=json.dumps(q['legacy_kHz']).replace('[','{').replace(']','}')
    stock=', '.join(str(p['limits_kHz'][z]) for z in ('little','mid','big'))
    return f"""// Generated from policy.json. No boot parameter can override the guard.
#pragma once
#define NI04_NATIVE_OWNER 0
#define NI04_GUARD {q['guard_mC']}
#define NI04_EMERGENCY {q['emergency_mC']}
#define NI04_BAT {q['battery_dC']}
#define NI04_BAT_EMERGENCY {q['battery_emergency_dC']}
#define NI04_LEGACY {caps}
#define NI04_STOCK {{{stock}}}
"""


def validate_dt(dts,p=CFG):
    def node(s,name):
        m=re.search(r'^(\t+)'+re.escape(name)+r' \{\n(.*?)^\1\};',s,re.M|re.S)
        check(m,'missing '+name)
        return m[2]
    def cells(s,key):
        m=re.search(re.escape(key)+r' = <([^>]+)>',s)
        check(m,key)
        return [int(x,0) for x in m[1].split()]
    check(header(p)==(HERE/'limits.h').read_text(),'stale header')
    check(set(p['zones'])==set(CDEV)|{'tpu'},'zones')
    for z,row in p['zones'].items():
        zone=node(dts,z+'-thermal')
        check(len(row)==11 and row[0]<row[1]<(row[2] or row[4]),z)
        keys=['switch-on','passive','hardlimit','pause','hot']
        if z=='tpu':
            keys=['switch-on','control','alert2','alert4','hot']
        for name,value in zip(keys,row[:5]):
            if value is not None:
                check(cells(node(zone,name),'temperature')==[value],z+' '+name)
        if z in CDEV:
            check(cells(zone,'sustainable-power')==[row[5]] and
                  cells(zone,'polling-delay-passive')==[50],z+' budget')
        if z in CPU:
            for key,value in zip(('k-po','k-pu','k-i','integral-cutoff'),row[6:9]+row[10:]):
                check(cells(node(dts,'tmu'),'google,'+key)[list(CPU).index(z)]==value,z+' gains')


def surface(values,charging,previous=0,light=False):
    """A2 VIRTUAL-SKIN and independent Power HAL LIGHT hint, offline only."""
    if type(charging) is not bool or any(type(values.get(k)) is not int or
        not -40000<=values[k]<=125000 for k in ('qi','gnss_tcxo','usb_pwr2','disp','battery','quiet')):
        return None
    q,g,u,d,b,r=(values[k] for k in ('qi','gnss_tcxo','usb_pwr2','disp','battery','quiet'))
    t=max(25*q+75*g-450000,22*q+78*b-50000 if charging else 25*q+75*r,
          16*u+84*d+150000,215*r-115*b-200000)/100
    s=CFG['surface']
    level=sum(t>=a-(h if previous>i else 0) for i,(a,h) in enumerate(zip(s['external_mC'],s['hysteresis_mC'])))
    hint=t>=s['hint_light_mC']-(s['hysteresis_mC'][0] if light else 0)
    return dict(mC=t,level=level,light=hint,targets={z:s['hint_cpu_gpu_mC'] if hint else
                CFG['zones'][z][:2] for z in CDEV})


def topology(rows):
    check(len(rows)==3,'three thermal snapshots required')
    prev=None
    unverified=['fault shutdown','skin','TPU/ISP cooling','GPU EM','hot control response']
    for r in rows:
        n=r['native']
        check(not r.get('capture_faults') and n['errors']==0 and 0<=n['actors']<=7,'ACPM/TMU')
        check(len(r['irq'])==len(n['irq'])==2 and len(n['samples'])==6 and
              all(type(v) is int and v>=0 for v in n['irq']+list(r['irq'].values())) and
              all(type(v) is int and v>0 for v in n['samples']),'TMU counters')
        if prev:
            check(prev['irq'].keys()==r['irq'].keys() and all(r['irq'][k]>=v for k,v in prev['irq'].items())
                  and all(b>=a for a,b in zip(prev['native']['irq'],n['irq'])) and
                  all(b>a for a,b in zip(prev['native']['samples'],n['samples'])),'TMU reset/stale')
        prev=r
        check({'bat','isp','tpu'}|set(CDEV)<=r['zones'].keys(),'missing sensors')
        check(set(r['cooling'])==set(CDEV.values()),'unexpected or missing cooling device')
        for z,c in CDEV.items():
            zone=r['zones'][z]
            actor=z in CPU and n['actors'] & (1<<list(CPU).index(z))
            check(zone['policy']==('power_allocator' if actor else 'step_wise'),z+' governor')
            switch,target,hard,_,_,budget,*_=CFG['zones'][z]
            links={(l['trip'],l['mC']) for l in zone['links'] if l['type']==c}
            check(links==({('passive',switch),('passive',target)}|({('active',hard)} if hard else set()))
                  and zone['budget_mW']==budget,z+' binding')
            dev=r['cooling'][c]
            opp=r['opp_khz'][z]
            check(opp==sorted(set(opp)) and 0<opp[0]<opp[-1]==CFG['limits_kHz'][z] and
                  len(opp)==dev['max']+1 and 0<=dev['state']<=dev['max'],z+' states')
            if z in CPU:
                check(r['cpu'][z]['governor']=='schedutil',z+' CPUFreq')
        check(r['gpu']['governor']=='simple_ondemand' and r['gpu']['runtime'] in
              ('active','suspended','resuming','suspending') and r['opp_khz']['g3d'][0]==151000,'Devfreq')
    for i,z in enumerate(CPU):
        if not n['actors'] & (1<<i):
            unverified.append('power actor '+z+' (step_wise)')
    for i,count in enumerate(n['irq']):
        if count==rows[0]['native']['irq'][i]:
            unverified.append('IRQ'+str(i)+' event')
    return unverified


if __name__=='__main__':
    import sys
    validate_dt(Path(sys.argv[1]).read_text())
