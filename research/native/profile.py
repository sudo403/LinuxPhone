import json, os, time, subprocess
from pathlib import Path

def cmd(*args):
    return subprocess.check_output(args)

def snapshot():
    text = Path('/proc/stat').read_text().splitlines()
    ticks = list(map(int, text[0].split()[1:9]))
    return time.monotonic(), sum(ticks)-ticks[3]-ticks[4], sum(ticks), int(next(
        line for line in text if line.startswith('ctxt ')).split()[1])

trace = Path('/sys/kernel/tracing')
wakes = None
try:
    (trace/'tracing_on').write_text('0')
    (trace/'events/sched/sched_wakeup/enable').write_text('1')
    (trace/'trace').write_text('\n')
    (trace/'tracing_on').write_text('1')
except OSError:
    trace = None
stamp = time.time()
a = snapshot()
time.sleep(15)
b = snapshot()
if trace:
    (trace/'tracing_on').write_text('0')
    wakes = sum(int(line.split(':')[1]) for f in trace.glob('per_cpu/cpu*/stats')
                for line in f.read_text().splitlines() if line.startswith(('entries:', 'overrun:')))
    (trace/'events/sched/sched_wakeup/enable').write_text('0')
procs = list(Path('/proc').glob('[0-9]*'))
mem = {x.split(':')[0]: int(x.split()[1]) for x in Path('/proc/meminfo').read_text().splitlines()}
dt = b[0]-a[0]
journal = cmd('journalctl','--no-pager','--quiet','--since=@%.6f'%stamp,'--until=@%.6f'%(stamp+dt),'-o','export')
data = dict(mode=os.environ['PHASE'], processes=len(procs), ram_mib=round((mem['MemTotal']-mem['MemAvailable'])/1024,1),
            seconds=round(dt,3), cpu_s=round((b[1]-a[1])/os.sysconf('SC_CLK_TCK'),2),
            cpu_percent=round(100*(b[1]-a[1])/(b[2]-a[2]),2), ctxt_s=round((b[3]-a[3])/dt,1),
            wake_s=round(wakes/dt,1) if wakes is not None else None, journal_bytes=len(journal),
            services=len(cmd('systemctl','list-units','--state=active','--type=service','--no-legend','--plain','--no-pager').splitlines()),
            sensors=sum(len(list(Path('/sys/class').glob(glob))) for glob in ('thermal/thermal_zone*/temp','power_supply/*/capacity','hwmon/*/temp*_input')))
print('PROFILE37',json.dumps(data))
