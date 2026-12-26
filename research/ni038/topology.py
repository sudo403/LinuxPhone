"""Offline audit of a config, dtc -O dts dump or an exported runtime snapshot."""
import argparse
import json
import re
from pathlib import Path
from shadow import ZONES

REQUIRED = """EXYNOS_ACPM_PROTOCOL EXYNOS_ACPM_CLK MAILBOX EXYNOS_MBOX
GS101_ACPM_TMU THERMAL THERMAL_OF THERMAL_GOV_POWER_ALLOCATOR
THERMAL_GOV_STEP_WISE CPU_THERMAL CPU_FREQ_THERMAL DEVFREQ_THERMAL
CPUFREQ_DT CPU_FREQ_GOV_SCHEDUTIL ENERGY_MODEL CPU_IDLE ARM_PSCI_CPUIDLE PM
DRM_PANFROST PM_DEVFREQ DEVFREQ_GOV_SIMPLE_ONDEMAND PM_OPP""".split()
CPU = {'little': 0, 'mid': 4, 'big': 6}
CDEV = {z: 'cpufreq-cpu'+str(i) for z, i in CPU.items()} | {'g3d':'devfreq-1c500000.gpu'}
SCOPE = {'little':[0,1,2,3], 'mid':[4,5], 'big':[6,7]}


def static(config, dts):
    enabled = set(re.findall(r'^CONFIG_(\w+)=y$', config, re.M))
    faults = sorted(set(REQUIRED)-enabled)
    faults += sorted(enabled.intersection({'SCSI_UFSHCD','PHY_SAMSUNG_UFS'}))

    def block(name):
        m = re.search(r'^(\t+)'+re.escape(name)+r' \{\n(.*?)^\1\};', dts, re.M|re.S)
        return m[2] if m else ''

    def cells(s, key):
        m = re.search(re.escape(key)+r' = <([^>]+)>', s)
        return [int(x, 0) for x in m[1].split()] if m else []

    ipc, tmu = block('power-management'), block('tmu')
    if not all(cells(ipc,k) for k in ['shmem','mboxes']) or 'gs101-acpm-ipc' not in ipc:
        faults.append('IPC')
    if len(cells(tmu,'interrupts')) != 8 or 'gs101-acpm-tmu' not in tmu:
        faults.append('TMU IRQ')
    zones = {}
    for i,z in enumerate(ZONES[:-1]):
        s = block(z+'-thermal')
        if not s or cells(s,'thermal-sensors') != cells(tmu,'phandle')+[i]:
            faults.append('sensor:'+z)
        if z in CDEV:
            actor = [block('cpu@'+format(j*0x100,'x')) for j in SCOPE[z]] if z in CPU else [block('gpu@1c500000')]
            handles = [cells(a,'phandle') for a in actor]
            if any(not h or h[0] not in cells(s,'cooling-device')[::3] for h in handles):
                faults.append('map:'+z)
            if z in CPU and any(not cells(a,'dynamic-power-coefficient') or
                                not cells(a,'cpu-idle-states') for a in actor):
                faults.append('CPU dependency:'+z)
            table = block('opp-table-'+str(['little','mid','big'].index(z))) if z in CPU else actor[0]
            hz = [int(x,0) for x in re.findall(r'opp-hz = <0x00 (\w+)>',table)]
            if not hz or any(cells(a,'operating-points-v2') != cells(table.split('opp-table {')[-1],'phandle')
                             for a in actor):
                faults.append('OPP:'+z)
            if z == 'g3d' and 'opp-microwatt' not in table and 'dynamic-power-coefficient' not in table:
                faults.append('no DT GPU power data')
            zones[z] = dict(opps_hz=hz, budget_mW=cells(s,'sustainable-power'),
                            maps=s.count('cooling-device ='), trips=s.count('temperature ='))
    return dict(faults=faults, zones=zones, irq=cells(tmu,'interrupts'), hardware_verified=False)


def runtime(r, previous=None):
    errors = list(r.get('capture_faults',[]))
    def check(ok, msg):
        if not ok:
            errors.append(msg)
    observed = set()
    for name in ZONES:
        z = r.get('zones',{}).get(name,{})
        check(bool(z), 'sensor:'+name)
        if name != 'bat':
            check(z.get('policy') == ('power_allocator' if name in CPU else 'step_wise'), 'policy:'+name)
        if name not in CDEV:
            continue
        actor = CDEV[name]
        links = z.get('links',[])
        observed.update(link.get('type') for link in links)
        check(any(link.get('type') == actor and link.get('trip') == 'passive'
                  for link in links), 'binding:'+name)
        c = r.get('cooling',{}).get(actor,{})
        state, highest = c.get('state'), c.get('max')
        check(type(state) is int and type(highest) is int and 0 <= state <= highest and highest>0,
              'cooling:'+name)
        em = r.get('em',{}).get(name,{})
        frequencies = r.get('opp_khz',{}).get(name,[])
        power = em.get('uW',[])
        check(bool(frequencies) and frequencies == sorted(set(frequencies)) and
              type(highest) is int and len(frequencies)==highest+1, 'levels:'+name)
        check(em.get('khz') == frequencies and bool(power) and len(power)==len(frequencies)
              and all(type(x) is int and x>0 for x in power) and power==sorted(power)
              and em.get('artificial') is False and em.get('cpus')==SCOPE.get(name), 'EM:'+name)
        if name in CPU:
            check(c.get('power_actor') is True and (z.get('budget_mW') or 0)>0, 'power_actor:'+name)
            check(r.get('cpu',{}).get(name,{}).get('governor')=='schedutil', 'CPUFreq:'+name)
    for actor in r.get('cooling',{}):
        check(actor in observed,'unbound:'+actor)
    check(r.get('gpu',{}).get('governor')=='simple_ondemand','GPU Devfreq')
    check(r.get('writers')==['CPUFreq351'], 'writers')
    check(r.get('drivers_ok') is True, 'driver dependencies')
    check(r.get('thermal_faults')==[], 'sample validity')
    irq = r.get('irq',{})
    check(len(irq)==2 and all(type(v) is int and v>=0 for v in irq.values()),'IRQ lines')
    check(r.get('irq_errors')==[], 'IRQ errors or unknown')
    if previous:
        check(previous['us'] < r['us'], 'snapshot chronology')
        check(irq.keys()==previous['irq'].keys() and all(v>=previous['irq'][k] for k,v in irq.items()),
              'IRQ reset')
        for k in r.get('expected_irq',[]):
            check(irq.get(k,0)>previous['irq'].get(k,0), 'IRQ no progress:'+k)
    return dict(faults=errors, hardware_verified=False)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('file',type=Path)
    p.add_argument('--dts',type=Path)
    p.add_argument('--previous',type=Path)
    a=p.parse_args()
    result=(static(a.file.read_text(),a.dts.read_text()) if a.dts else
            runtime(json.loads(a.file.read_text()),json.loads(a.previous.read_text()) if a.previous else None))
    print(json.dumps(result,indent=2))
    raise SystemExit(bool(result['faults']))
