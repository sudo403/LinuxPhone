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


def strong_node(z):
    return 'alert1' if z=='g3d' else 'alert2'


def active_trips(z,p=CFG):
    row=p['a2'][z]
    if z=='tpu':
        # A2 notification slots only. No Linux control loop.
        return dict(zip(('switch-on','control','alert2','alert4','hot'),row[:5]))
    low,control,strong=p['desktop'][z]
    return {'switch-on':low,'passive':control,strong_node(z):strong,
            'hardlimit':row[2],'pause':row[3],'hot':row[4]}


def linux_dtsi(p=CFG):
    """Only thermal properties. Keep slot order, trip types, hysteresis and maps."""
    check(p['fields']==['switch_mC','target_mC','hard_mC','pause_mC','hot_mC','mW',
                        'k_po','k_pu','k_i','i_max','cutoff_C'],'A2 columns')
    check(set(p['a2'])==set(CDEV)|{'tpu'},'zones')
    lines=['/* Generated from ni04/policy.json */','&{/firmware/power-management/tmu} {']
    for key,i in [('k-po',6),('k-pu',7),('k-i',8),('integral-cutoff',10)]:
        values=[p['a2'][z][i] for z in CPU]
        check(all(type(v) is int and 0<v<=1000 for v in values),'PI gain')
        lines.append('    google,'+key+' = <'+' '.join(map(str,values))+' 0 0 0>;')
    lines.append('};')
    for z,row in p['a2'].items():
        check(len(row)==11 and all(v is None or type(v) is int for v in row) and
              0<row[0]<row[1]<(row[2] or row[4])<=row[4] and row[5]>0,z+' trip order')
        path='/thermal-zones/'+z+'-thermal'
        if z in CDEV:
            lines.append('&{'+path+'} { sustainable-power = <'+str(row[5])+'>; polling-delay = <'+
                         str(p['timing']['idle_ms'])+'>; polling-delay-passive = <'+
                         str(p['timing']['passive_ms'])+'>; };')
        for name,value in active_trips(z,p).items():
            if value is not None:
                lines.append('&{'+path+'/trips/'+name+'} { temperature = <'+str(value)+'>; };')
    return '\n'.join(lines)+'\n'


ZONE_ORDER=('big','mid','little','g3d','isp','tpu')


def zone_guards(p=CFG):
    # Switch-on, hardlimit and hot are never defaults for software return.
    qualification=p['qualification']['guard_mC']
    return {z:(p['return_mC'][z] if p['mode']=='native'
               else qualification) for z in ZONE_ORDER}


def native_stock(p=CFG):
    # The selected build decides ownership, never a zero in the wire data.
    if p['mode']=='qualification':
        return None
    check(p['mode']=='native' and p['target']['cpu_owner']=='linux','CPU owner')
    return {cpu:p['limits_kHz'][z] for z,cpu in CPU.items()}


def active_text(p=CFG):
    q=p['qualification']
    caps=native_stock(p)
    if caps is None:
        names=('NORMAL','WARM','THROTTLE','CRITICAL')
        freqs=', '.join(name+' '+ '/'.join(str(v//1000) for v in row)
                        for name,row in zip(names,zip(*q['legacy_kHz'])))
    else:
        boot='/'.join(str(v[0]//1000) for v in q['legacy_kHz'])
        freqs=f'на проверке {boot}, после неё Linux '+ '/'.join(str(caps[i]//1000) for i in (0,4,6))
    guards=zone_guards(p)
    zones=', '.join(f'{z} {v/1000:g}' for z,v in guards.items())
    points=' · '.join(z+' '+ '/'.join(f'{v/1000:g}' for v in p['desktop'][z]) for z in CDEV)
    return (f'Потолки A55/A76/X1 в МГц · {freqs}. Более строгий QoS имеет приоритет. '
            f'Старт, цель или вторая ступень, усиление в °C · {points}. '
            f'До передачи управления предел SoC {q["guard_mC"]/1000:g} °C. '
            f'Возврат в графическом сеансе при достижении в °C · {zones}, '
            f'аккумулятор {q["battery_dC"]/10:g}. Аварийные пределы SoC и батареи '
            f'{q["emergency_mC"]/1000:g} и {q["battery_emergency_dC"]/10:g} °C.')


def header(p):
    q=p['qualification']
    check(p['writers']==dict(cpu=['cpufreq'],gpu=['devfreq']),'frequency writers')
    check(p['units']==dict(temperature='mC',battery='dC',frequency='kHz',time='ms'),'units')
    check(set(p['desktop'])==set(CDEV) and p['monitor_only']==['tpu','isp'],'missing actuator')
    t=p['timing']
    check(all(type(x) is int and x>0 for x in t.values()) and
          t['passive_ms']<=t['idle_ms']<=100 and t['response_ms']==100 and
          t['rise_mC_s']>=45360 and t['reserve_mC']>=2000,'latency budget')
    margin=(t['rise_mC_s']*(t['idle_ms']+t['response_ms'])+999)//1000+t['reserve_mC']
    for z,(start,target,strong) in p['desktop'].items():
        check(all(type(x) is int and x%1000==0 for x in (start,target,strong)) and
              0<start<target<strong<=p['return_mC'][z]-margin,z+' guard margin')
    check(p['startup']==dict(android_battery_dC=350,cold_mC=55000,graphics_mC=65000,cold_battery_dC=380,
                             graphics_battery_dC=400),'startup')
    check(p['target']==dict(cpu_owner='linux',governor='schedutil',thermal='power_allocator',
                            fallback='step_wise'),'target ownership')
    check(p['mode']=='native' and p['sensor_failure']=='stop' and
          p['return_mC']==dict(big=90000,mid=90000,little=90000,g3d=70000,tpu=70000,isp=70000),
          'independent guards')
    check(all(p['a2'][z][:3]==[70000,90000,98000] for z in ('g3d','tpu')),'A2 GPU/TPU')
    check([p['a2'][z][:3] for z in CPU]==[[70000,90000,103000],[70000,90000,98000],
                                             [70000,95000,None]],'A2 CPU trips')
    check(p['limits_kHz']==dict(little=1803000,mid=2253000,big=2802000,g3d=848000),'stock limits')
    check([q[k] for k in ('guard_mC','emergency_mC','battery_dC','battery_emergency_dC')]
          ==[70000,90000,420,460],'guard mismatch')
    check(q['legacy_kHz']==[[1803000,1328000,1098000,738000],[1999000,1491000,1197000,799000],
                            [1745000,1277000,851000,500000]],'physical ceiling')
    caps=json.dumps(q['legacy_kHz']).replace('[','{').replace(']','}')
    stock=', '.join(str(p['limits_kHz'][z]) for z in ('little','mid','big'))
    guards=', '.join(map(str,zone_guards(p).values()))
    return f"""// Generated from policy.json. No boot parameter can override the guard.
#pragma once
#define NI04_NATIVE_OWNER {int(native_stock(p) is not None)}
#define NI04_COLD {p['startup']['cold_mC']}
#define NI04_GRAPHICS {p['startup']['graphics_mC']}
#define NI04_BAT_COLD {p['startup']['cold_battery_dC']}
#define NI04_BAT_GRAPHICS {p['startup']['graphics_battery_dC']}
#define NI04_RESPONSE_MS {p['timing']['response_ms']}
#define NI04_GPU_MAX_KHZ {p['limits_kHz']['g3d']}
#define NI04_TRIPS {{{', '.join('{'+', '.join(map(str,p['desktop'][z]))+'}' for z in CDEV)}}}
#define NI04_ZONE_GUARDS {{{guards}}}
#define NI04_GUARD {q['guard_mC']}
#define NI04_EMERGENCY {q['emergency_mC']}
#define NI04_BAT {q['battery_dC']}
#define NI04_BAT_EMERGENCY {q['battery_emergency_dC']}
#define NI04_LEGACY {caps}
#define NI04_STOCK {{{stock}}}
#ifdef __KERNEL__
int ni04_release_boot(void);
struct thermal_cooling_device;
int ni04_gpu_cap(struct thermal_cooling_device *cdev, unsigned long state);
#endif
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
    check(set(p['a2'])==set(CDEV)|{'tpu'},'zones')
    opp={}
    for i,z in enumerate(('little','mid','big')):
        table=node(dts,'opp-table-'+str(i))
        hz=[int(x,0) for x in re.findall(r'opp-hz = <0x00 (0x[0-9a-f]+)>;',table)]
        opp[z]=sorted(hz)
        check(hz and max(hz)==1000*p['limits_kHz'][z] and
              all(v*1000 in hz for v in p['qualification']['legacy_kHz'][i]),z+' OPP')
    gpu=node(dts,'gpu@1c500000')
    opp['g3d']=sorted(int(x,0) for x in re.findall(r'opp-hz = <0x00 (0x[0-9a-f]+)>;',node(gpu,'opp-table')))
    check(opp['g3d'] and opp['g3d'][0]==151000000 and
          opp['g3d'][-1]==1000*p['limits_kHz']['g3d'],'G3D OPP')
    check(cells(dts,'google,chg-temp-limits')==[0,100,200,p['qualification']['battery_dC'],
          p['qualification']['battery_emergency_dC'],480,550],'battery tiers')
    slots={}
    for index,z in enumerate(ZONE_ORDER):
        zone=node(dts,z+'-thermal')
        check(cells(zone,'thermal-sensors')==cells(node(dts,'tmu'),'phandle')+[index],z+' TMU')
        trips=node(zone,'trips')
        names=re.findall(r'^\t+([\w-]+) \{',trips,re.M)
        check(len(set(names))==len(names)==8,z+' slots')
        slots[z]=[(name,cells(node(trips,name),'temperature')[0],
                        cells(node(trips,name),'hysteresis')[0]) for name in names]
        check('type = "hot";' in node(trips,'hot'),z+' hot')
        if z not in CDEV:
            check('cooling-maps' not in zone and 'type = "passive";' not in trips,z+' unexpected control')
            continue
        for name,kind in [('switch-on','passive'),('passive','passive'),(strong_node(z),'active')]:
            check('type = "'+kind+'";' in node(trips,name),z+' '+name+' mode')
        count={'big':2,'mid':2,'little':4}
        actors=[gpu] if z=='g3d' else [node(dts,'cpu@'+format(n*256,'x')) for n in range(CPU[z],CPU[z]+count[z])]
        ph=[cells(a,'phandle')[0] for a in actors]
        for i,name in enumerate(['passive']+(['hardlimit'] if p['a2'][z][2] else [])):
            link=node(node(zone,'cooling-maps'),'map'+str(i))
            spec=cells(link,'cooling-device')
            check(cells(link,'trip')==cells(node(trips,name),'phandle') and
                  len(spec)==len(ph)*3 and spec[::3]==ph and spec[1::3]==spec[2::3] and
                  all((0<v<len(opp[z])) if i else v==0xffffffff for v in spec[1::3]),z+' binding')
    for z,row in p['a2'].items():
        zone=node(dts,z+'-thermal')
        check(len(row)==11 and row[0]<row[1]<(row[2] or row[4]),z)
        for name,value in active_trips(z,p).items():
            if value is not None:
                check(cells(node(zone,name),'temperature')==[value],z+' '+name)
        if z in CDEV:
            check(cells(zone,'sustainable-power')==[row[5]] and
                  cells(zone,'polling-delay-passive')==[p['timing']['passive_ms']] and
                  cells(zone,'polling-delay')==[p['timing']['idle_ms']],z+' budget')
        if z in CPU:
            for key,value in zip(('k-po','k-pu','k-i','integral-cutoff'),row[6:9]+row[10:]):
                check(cells(node(dts,'tmu'),'google,'+key)[list(CPU).index(z)]==value,z+' gains')
    return slots,opp


def validate_config(config):
    keys="""THERMAL THERMAL_OF EXYNOS_ACPM_PROTOCOL GS101_ACPM_TMU
    THERMAL_DEFAULT_GOV_STEP_WISE THERMAL_GOV_STEP_WISE THERMAL_GOV_POWER_ALLOCATOR
    ENERGY_MODEL CPU_FREQ_THERMAL CPU_FREQ_DEFAULT_GOV_SCHEDUTIL CPU_IDLE DEVFREQ_THERMAL PM
    PM_DEVFREQ DEVFREQ_GOV_SIMPLE_ONDEMAND DRM_PANFROST BATTERY_MAX17042 CHARGER_MAX77759"""
    enabled=set(config.splitlines())
    for key in keys.split():
        check('CONFIG_'+key+'=y' in enabled,key)
    check(not re.search(r'^CONFIG_.*UFS.*=[ym]$',config,re.M),'UFS')


def document(dts,config):
    validate_config(config)
    shell=(HERE.parent/'mobile/desktop342/nura-thermal').read_text()
    startup=CFG['startup']
    for name,key in [('peak','cold_mC'),('batt','graphics_battery_dC')]:
        check(re.findall(name+r'<([0-9]+)',shell)==[str(startup[key])],'Phoc '+name)
    slots,opp=validate_dt(dts)
    print('# NI-04.1 · собранный профиль рабочего стола\n')
    print('Из vendor_boot DTB, kernel.config и сверенного limits.h. Физические показания появятся только при запуске.\n')
    print(active_text()+'\n')
    print('|Зона|Пуск / цель или вторая ступень / усиление, °C|Возврат, °C|Governor и привод|')
    print('|---|---|---:|---|')
    for z,guard in zone_guards().items():
        points=' / '.join(f'{v/1000:g}' for v in CFG['desktop'].get(z,[]))
        mode='power_allocator при проверенной EM, иначе step_wise' if z in CPU else 'step_wise'
        control=mode+' · '+CDEV[z] if z in CDEV else 'наблюдение без привода'
        print(f'|{z}|{points or "—"}|{guard/1000:g}|{control}|')
    print('|Батарея|—|%g / %g аварийно|MAX170xx, отдельный контроль|'%
          (CFG['qualification']['battery_dC']/10,CFG['qualification']['battery_emergency_dC']/10))
    print('\n## Штатные OPP из DTB, МГц\n')
    for z,values in opp.items():
        print('* '+z+' · '+', '.join(f'{v/1e6:g}' for v in values))
    print('\n## Слоты TMU в порядке DTB, °C (гистерезис в скобках)\n')
    for z,row in slots.items():
        print('* '+z+' · '+', '.join(f'{name} {t/1000:g} ({h/1000:g})' for name,t,h in row))
    print('\nСлоты без привода не задают цель регулятора. Hot не подтверждает отключение. См. THERMAL_ARCHITECTURE.md.')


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
                CFG['a2'][z][:2] for z in CDEV})


def cold(kernel, snapshots, policies, *, native=None):
    """Reconstruct the synchronous test from raw /dev/kmsg and C351/X036."""
    def rows(tag, width):
        result=[]
        for line in kernel.splitlines():
            if 'NI04 '+tag+' ' not in line:
                continue
            m=re.fullmatch(r'6,\d+,\d+,[-a-z]+;NI04 '+tag+r'((?: -?\d+){'+str(width)+'})',line)
            check(m,'damaged '+tag)
            result.append(list(map(int,m[1].split())))
        check([r[0] for r in result]==[0,4,6],tag+' order/count')
        return result

    votes=rows('cold',24)
    polls=rows('polls',7)
    last=0
    result={}
    for j,z in enumerate(('little','mid','big')):
        cpu,temp,target,level,*raw=votes[j]
        opp=snapshots[0]['opp_khz'][z]
        check(all(r['opp_khz'][z]==opp for r in snapshots),z+' OPP drift')
        check(raw[-2:]==[0,0] and 1000<temp<CFG['startup']['cold_mC'],z+' cold/return')
        a,b,c=[raw[i:i+6] for i in (0,6,12)]
        # Each row is monotonic us, userspace vote, QoS max, policy max,
        # CPUFreq current (cached), and the actual cooling device state.
        cap=a[3]
        check(cap in opp and target in opp and target<cap and
              opp.index(target)+1==opp.index(cap) and level==len(opp)-1-opp.index(target),
              z+' next lower OPP')
        check(last<a[0]<b[0]<c[0] and c[0]-a[0]<=500000,z+' clock')
        check(a[1]==b[1]==c[1] and a[1]>=cap,z+' concurrent writer')
        for row,limit,state in ((a,cap,0),(b,target,level),(c,cap,0)):
            check(row[2]==row[3]==limit and 0<row[4]<=limit and row[5]==state,z+' QoS/state')
        history=[p for p in policies if p['policy_id']==cpu]
        before=[p for p in history if 0<a[0]-p['mono_us']<=2000000]
        after=[p for p in history if 0<p['mono_us']-c[0]<=2000000]
        check(before and after and not any(a[0]<=p['mono_us']<=c[0] for p in history),z+' C351 gap')
        p=before[-1]
        check(not p['pending_max'] and p['actual_max']==p['cached_current']==cap,z+' C351 conflict')
        if native is None:
            check(p['requested_max']==cap and p['thermal_level'] in (0,1) and
                  cap<=CFG['qualification']['legacy_kHz'][j][p['thermal_level']],z+' Nura cap')
        else:
            check(p['requested_max']==0 and p['thermal_level']==0 and
                  p['cpuinfo_max']==native[cpu]<=a[1] and
                  cap==CFG['qualification']['legacy_kHz'][j][0],z+' native cap')
        last=c[0]
        result[z]=dict(sample_mC=temp,state=level,us=[r[0] for r in (a,b,c)],
                       user_kHz=a[1],qos_max_kHz=[r[2] for r in (a,b,c)],
                       policy_max_kHz=[r[3] for r in (a,b,c)],cur_kHz=[r[4] for r in (a,b,c)])
    check(all(0<=x<=y<=z for x,y,z in zip(*(p[1:] for p in polls))),'poll counters')
    gpu=None
    if native is not None:
        captures=list(re.finditer(r'^6,\d+,\d+,[-a-z]+;NI04 GPU QoS kHz (\d+) (\d+) (\d+)$',kernel,re.M))
        check(len(captures)==1,'GPU cooling readback')
        gpu=list(map(int,captures[0].groups()))
        check(all(len(r['opp_khz']['g3d'])>=2 and gpu==[r['opp_khz']['g3d'][i] for i in (-1,-2,-1)]
                  for r in snapshots),'GPU QoS range')
        # printk timestamps and CLOCK_MONOTONIC need not share an epoch.
        releases=list(re.finditer(r'^6,\d+,\d+,[-a-z]+;NI04 bootstrap QoS released$',kernel,re.M))
        check(len(releases)==1 and releases[0].start()>captures[0].start()>kernel.rindex('NI04 polls 6 '),'bootstrap release')
        check(all(polls[-1][1:]),'no fallback poll')
        batches={}
        for row in policies:
            if 0<row['mono_us']-last<=2000000:
                batches.setdefault(row['mono_us'],{})[row['policy_id']]=row['actual_max']
        check(native in batches.values(),'stock ceilings not observed')
    return dict(cpu=result,gpu_max_kHz=gpu,polls=dict(zip(('big','mid','little','g3d','isp','tpu'),polls[-1][1:])))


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
            _,_,hard,_,_,budget,*_=CFG['a2'][z]
            switch,target,strong=CFG['desktop'][z]
            links={(l['trip'],l['mC']) for l in zone['links'] if l['type']==c}
            check(links==({('passive',switch),('passive',target),('active',strong)}|({('active',hard)} if hard else set()))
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
    if sys.argv[1:]==['--dtsi']:
        print(linux_dtsi(),end='')
    elif sys.argv[1:]==['--header']:
        print(header(CFG),end='')
    elif len(sys.argv)==3:
        document(Path(sys.argv[1]).read_text(),Path(sys.argv[2]).read_text())
    else:
        validate_dt(Path(sys.argv[1]).read_text())
