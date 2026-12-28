"""Compare alternating, externally logged screen-off and s2idle windows.
No phone, device path, power action, credentials or raw log output.
"""
import argparse
import json
import os
from pathlib import Path
import stat
from statistics import median
import sys

P=Path(__file__).resolve().parents[5]


def check(value, reason):
    if not value:
        raise ValueError(reason)


def integer(d,key,lo,hi):
    n=d[key]
    check(type(n) is int and lo<=n<=hi,key)
    return n


def compare(obj):
    windows=obj['windows']
    unit=obj['unit']
    check(type(obj['synthetic']) is bool,'source type')
    check(obj['source'] in ('calibrated-gauge','external-meter'),'counter provenance')
    check(unit in ('uAh','uWh'),'unit')
    step=integer(obj,'resolution',1,10**6)
    check(isinstance(windows,list) and 6<=len(windows)<=64 and len(windows)%2==0,'pairs')
    power=[]
    previous=-1
    for pos,w in enumerate(windows):
        start=integer(w,'start_s',0,10**9)
        end=integer(w,'end_s',start+60,start+3600)
        duration=end-start
        check(start>=previous,'overlap')
        previous=end
        check(w['online_any'] is False and w['complete'] is True and w['counter_stable'] is True,
              'external power, missing coverage or gauge discontinuity')
        check(w['radio'] in ('off','wifi-idle') and w['radio']==windows[0]['radio'],'radio state')
        a=integer(w,'remaining_begin',0,10**9)
        b=integer(w,'remaining_end',0,10**9)
        check(a-b>=5*step,'direction or resolution')
        temperature=integer(w,'start_temp_dC',-400,1000)
        soc=integer(w,'start_soc',1,100)
        sleep=integer(w,'suspended_s',0,duration)
        if w['mode']=='screen-off':
            check(sleep==0,'sleep in control')
        else:
            check(w['mode']=='s2idle' and w['wake_irq_verified'] is True and
                  sleep>=0.90*duration,'incomplete or unverified sleep')
        rate=(a-b)*3.6/duration
        if pos%2==0:
            ref=(w['mode'],duration,temperature,soc,w['radio'],rate)
        else:
            check(w['mode']!=ref[0] and duration==ref[1] and abs(temperature-ref[2])<=20
                  and abs(soc-ref[3])<=5 and w['radio']==ref[4],'unmatched conditions')
            rates={ref[0]:ref[5],w['mode']:rate}
            diff=rates['screen-off']-rates['s2idle']
            power.append(dict(first=ref[0],baseline=round(rates['screen-off'],4),
                              trial=round(rates['s2idle'],4),difference=round(diff,4),
                              resolution_bound=round(4*step*3.6/duration,4)))
    check(all(a['first']!=b['first'] for a,b in zip(power,power[1:])),'alternate order')
    differences=[v['difference'] for v in power]
    return dict(synthetic=obj['synthetic'],unit='mA' if unit=='uAh' else 'mW',pairs=power,median_difference=median(differences),
                min_difference=min(differences),max_difference=max(differences),
                scope='Declared paired windows only. Positive difference = lower measured rate during trial.')


def example():
    rows=[]
    for i in range(6):
        awake=i%4 in (0,3)
        rows.append(dict(mode='screen-off' if awake else 's2idle',start_s=i*900,end_s=i*900+600,
                         start_temp_dC=315,start_soc=72,online_any=False,radio='off',complete=True,
                         remaining_begin=2000000,remaining_end=1980000 if awake else 1990000,
                         counter_stable=True,suspended_s=0 if awake else 594,wake_irq_verified=not awake))
    return dict(synthetic=True,source='external-meter',unit='uWh',resolution=100,windows=rows)


def synthetic_test():
    tested=0
    for unit in ('uAh','uWh'):
        obj=example()
        obj['unit']=unit
        check(compare(obj)['median_difference']==60,'arithmetic')
        tested+=1
    invalid=[('online_any',True),('complete',False),('counter_stable',False),('remaining_end',2050000),
             ('remaining_end',1999999),('remaining_end',True),('wake_irq_verified',False),
             ('start_temp_dC',365),('start_soc',58),('suspended_s',500),('start_s',1),
             ('end_s',1510),('radio','wifi-idle'),('mode','screen-off')]
    for key,val in invalid:
        obj=example()
        obj['windows'][1][key]=val
        try:
            compare(obj)
        except ValueError:
            continue
        raise ValueError('invalid synthetic input admitted '+key)
    return dict(accepted=tested,rejected=len(invalid),source='synthetic only')


def audit():
    path=P/'outputs/oriole-interactive-05.2/checks/observe52.json'
    obj=json.loads(path.read_text())
    check(obj['order']==['first','min','median','max','last'],'unknown aggregate order')
    result=[]
    for row in obj['battery']:
        online=row['power']['online']
        check(row['release'] in ('NI-05.0','NI-05.1') and online[1]==online[3]==1,'reassess source')
        result.append(dict(release=row['release'],rows=row['power_rows'],usb_only=True))
    check({r['release'] for r in result}=={'NI-05.0','NI-05.1'},'both baselines required')
    return dict(eligible_pairs=0,reason='Input power online throughout, aggregate data only',observations=result)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('command',choices=('example','self-test','audit','compare'))
    args=cli.parse_args()
    if args.command=='compare':
        mode=os.fstat(sys.stdin.fileno()).st_mode
        check(stat.S_ISREG(mode) or stat.S_ISFIFO(mode),'use a text capture')
        data=sys.stdin.buffer.read((1<<20)+1)
        check(len(data)<=1<<20,'limit 1 MiB')
        result=compare(json.loads(data))
    else:
        result={'example':example,'self-test':synthetic_test,'audit':audit}[args.command]()
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    try:
        main()
    except (KeyError,TypeError,ValueError,IndexError,RecursionError) as e:
        raise SystemExit('BLOCKED: incomplete or incomparable observations') from None
