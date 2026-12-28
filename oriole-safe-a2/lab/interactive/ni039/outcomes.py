"""Independent observations for the host report. Never grants release admission."""
import json
from pathlib import Path
from .evidence import receipt,stream
from lab.interactive.gate34 import thermal_ok
from safe.installer import Stop


def outcomes(run):
    run=Path(run)
    def load(name,kind):
        path=run/(name+'.json')
        if path.is_symlink() or not path.is_file():return kind()
        try:data=json.loads(path.read_text())
        except (OSError,ValueError):return kind()
        return data if isinstance(data,kind) else kind()

    status=load('session-status',dict)
    life=[x for x in load('lifecycle',list) if isinstance(x,dict)]
    net=load('network39',dict)
    thermal=load('display-report',list)
    valid=bool(thermal) and all(isinstance(x,dict) for x in thermal)
    thermal_guard=thermal_ok(thermal) if valid else None
    observed={}
    for key in ('pid1_alive','supervisor_alive','thermal_alive'):
        samples=[x[key] for x in life if type(x.get(key)) is int and x[key] in (0,1)]
        observed[key]=dict(count=len(samples),alive=sum(samples),last=samples[-1] if samples else None)
    try:
        with stream(run).open() as f:
            stats=receipt(f)
        transport=dict(status='fresh',lag_ns=stats['lag_ns'],bytes=stats['bytes'])
    except Stop as e:
        transport=dict(status='STOP',reason=str(e))
    except (ValueError,OSError,KeyError,TypeError,AttributeError):
        transport=dict(status='STOP',reason='invalid stream')

    rendered=run/'session-report.html'
    report=bool(status and rendered.is_file() and not rendered.is_symlink() and rendered.stat().st_size)
    android=status.get('android_verified') is True
    fields=('route','shared','dns','https','verified','last_verified','closed','disconnected')
    return dict(
        linux=dict(pid1=observed['pid1_alive'],gpu=status.get('gpu_state','unknown'),
                   cpu=status.get('cpufreq','unknown')),
        protection=dict(supervisor=observed['supervisor_alive'],thermal=observed['thermal_alive'],
                        thermal_policy_clear=thermal_guard,hardware='unverified by process liveness'),
        telemetry=transport,report='present' if report else 'incomplete',
        network={k:net.get(k) if type(net.get(k)) is bool else None for k in fields},
        android='reported verified' if android else 'unconfirmed',
        evidence='STOP' if (transport['status']=='STOP' or not report or not android
                           or (run/'collector-failed').exists() or (run/'stop.txt').exists()
                           or thermal_guard is not True or any(not x['count'] for x in observed.values()))
                 else 'requires independent verification')
