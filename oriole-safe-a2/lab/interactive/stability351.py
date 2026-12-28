"""Evidence bounds, not guesses about events after transport loss. Offline only."""
import json
from pathlib import Path

ERRORS={1:'topology',2:'attributes/governor',4:'frequency table',8:'policy changed',16:'max-frequency operation',32:'governor operation',64:'transaction denied'}
X_COLUMNS352=('mono_us policy_id previous_confirmed_max cached_current requested_max validation_observed_max effective_max external_max pending_max direction transition_state transition_age_us readback_attempts first_readback final_readback validation_expected validation_actual validation_failure_reason transition_started_us transition_deadline_us last_confirmed_us last_validation_us cancel_max cancel_errno last_request_us last_request_result pending_from superseded_max').split()
X_COLUMNS036=X_COLUMNS352+['transition_duration_us','transition_completed_us','since_completion_us','timing_error']
REASONS352=('NONE','MIN_CHANGED','MAX_ABOVE_CONFIRMED','MAX_ABOVE_REQUEST','MAX_BELOW_MINIMUM','EXTERNAL_LIMIT','PENDING_TRANSITION','READBACK_TIMEOUT','GOVERNOR_CHANGED','INVALID_VALUE','POLICY_UNAVAILABLE','WRITE_ERROR')
STATES352=('CONFIRMED','PENDING','EXTERNAL_LIMIT','FAILED')
COLUMNS=('mono_us policy_id original_min original_max requested_max actual_max actual_frequency error operation open_errno write_errno write_bytes close_errno readback_errno readback_value result schedutil_available governor_changed thermal_level sched_mask errors cpuinfo_min cpuinfo_max operation_us detected_cpu_mask original_governor requested_governor actual_governor frequency_result governor_result sample_index sensor_us').split()

def decode(mask):
    return {str(policy):{'code':(mask>>(j*7))&127,'operations':[name for bit,name in ERRORS.items() if ((mask>>(j*7))&127)&bit]} for j,policy in enumerate((0,4,6))}

def read(d,name,default):
    p=Path(d)/(name+'.json')
    if not p.is_file() or p.is_symlink():return default
    try:return json.loads(p.read_text())
    except (ValueError,OSError):return default

def evidence(d,android=None,mode=None):
    explicit=mode is not None
    if not explicit:mode=read(d,'ni03',{}).get('mode')
    perf=read(d,'performance',[]);startup=read(d,'startup',[])
    gpu=read(d,'gpu-diagnostics',{});session={} if explicit else read(d,'session-status',{})
    records=gpu.get('records',[])
    # Preserve each source's own clock. Never overwrite a positive observation
    # with an older/later missing sample from another source.
    jobs=[r.get('jobs',-1) for r in perf+startup]
    jobs += [r.get('jobs1',-1) for r in records]
    jobs=[n for n in jobs if isinstance(n,int) and n>=0]
    states=[r for r in perf if r.get('kind')=='state' and r.get('status',-1)!=-1]
    states += [r for r in startup if r.get('status',-1)!=-1]
    final=gpu.get('process_status',-1)
    thermal=[r for r in perf if r.get('kind')=='thermal']
    mask=0
    for r in thermal:mask|=r.get('errors',0)
    for r in read(d,'cpufreq-operations',[]):
        if r.get('policy_id') in (0,4,6):mask|=r.get('error',0)<<((0,4,6).index(r['policy_id'])*7)
    failed=any(r.get('code',0) or r.get('mismatches',0) for r in records)
    # Full success still requires the original strict admission validator.
    try:
        if __package__:from .gate34 import accepted34
        else:from gate34 import accepted34
        passed=mode in ('display','probe','gpu','goff') and accepted34(gpu,perf,mode=='display')
    except (KeyError,TypeError,ValueError,IndexError):passed=False
    started=bool(records or any(r.get('status')==10 or r.get('jobs',0)>0 for r in states))
    verified=android if android is not None else session.get('android_verified',False)
    if final==77 and not started:state='NOT STARTED'
    elif failed or final not in (-1,0,10):state='FAIL'
    elif passed:state='PASS'
    elif started and verified and final in (-1,10):state='INTERRUPTED'
    elif records:state='PARTIAL'
    elif started:state='STARTED'
    elif final==77:state='NOT STARTED'
    else:state='UNKNOWN'
    if mode=='power':state='FAIL' if records else 'NOT STARTED'
    frames={str(k):{'received':64-len(v.get('missing',range(64))),'total':64,'complete':v.get('complete',False)} for k,v in gpu.get('frames',{}).items()}
    reasons=session.get('session_reasons',[])
    if __package__:from .diagnosis35 import guard_file
    else:from diagnosis35 import guard_file
    guard=guard_file(d)
    return dict(gpu_state=state,last_confirmed_test=('G'+str(max(r['test'] for r in records))) if records else None,
        jobs_at_least=max(jobs,default=0),received_mismatches=sum(r.get('mismatches',0) for r in records),
        received_records=len(records),frames=frames,cpufreq='ERROR' if mask else 'VERIFIED' if thermal else 'UNKNOWN',
        cpufreq_errors=decode(mask),thermal_shutdown='OBSERVED' if guard.get('reboot_us') or any(x in (3,4) for x in reasons) else 'UNKNOWN' if guard else 'NOT OBSERVED',
        android_return='VERIFIED' if verified else 'UNKNOWN',reset_origin=guard.get('initiator','UNKNOWN'),
        reset_mechanism='UNKNOWN',kernel_guard=guard,
        source_bounds={'performance_last_us':max((r.get('us',0) for r in perf),default=0),'startup_last_us':max((r.get('mono_us',0) for r in startup),default=0)},
        boundary='Only received complete records; no assertion about the interval after the final packet.')

def compact(data):
    return '\n'.join([f"GPU Probe — {data['gpu_state']}",f"Last confirmed test — {data['last_confirmed_test'] or 'UNKNOWN'}",f"Confirmed GPU jobs — at least {data['jobs_at_least']}",f"Pixel mismatches — {data['received_mismatches']} in received records"]+
       [f"Frame {k} — {v['received']}/{v['total']} blocks received" for k,v in data['frames'].items()]+
       [f"CPUFreq — {data['cpufreq']}"]+[f"policy{k}: {v['code']} ({', '.join(v['operations']) or 'no reported error'})" for k,v in data['cpufreq_errors'].items()]+
       [f"Thermal shutdown — {data['thermal_shutdown']}",f"Android return — {data['android_return']}",f"Reset origin — {data['reset_origin']}",data['boundary']])

def wire_records(path):
    """Keep only complete independently framed numeric records; bounded tail."""
    policies=[];lifecycle=[];pending='';extensions={}
    if not Path(path).is_file():return policies,lifecycle
    with Path(path).open() as stream:
        for raw in stream:
            try:r=json.loads(raw)
            except ValueError:continue
            if not isinstance(r,dict):continue
            if r.get('source')=='event' and str(r.get('text','')).startswith('disconnected'):pending='';continue
            if r.get('source')!='phone' or not isinstance(r.get('text'),str):continue
            pending+=r.get('text','')
            lines=pending.split('\n');pending=lines.pop()[-2048:]
            for line in lines:
                fields=line.strip().split()
                try:
                    if (len(fields)==29 and fields[0]=='X352') or (len(fields)==33 and fields[0]=='X036'):
                        x=dict(zip(X_COLUMNS036 if fields[0]=='X036' else X_COLUMNS352,map(int,fields[1:])))
                        key=(x['mono_us'],x['policy_id'])
                        if key in extensions and extensions[key]!=x:x['wire_conflict']=True
                        extensions[key]=x
                    if len(fields)==33 and fields[0]=='C351':policies.append(dict(zip(COLUMNS,map(int,fields[1:]))))
                    if len(fields)==28 and fields[0]=='S351':lifecycle.append(dict(zip(('mono_us','pid1_alive','supervisor_pid','supervisor_alive','thermal_pid','thermal_alive','startup_pid','startup_alive','logger_pid','logger_alive','input_pid','input_alive','power_pid','power_alive','usb_pid','usb_alive','thermal_sample_us','policy0_operation_us','policy4_operation_us','policy6_operation_us','jobs_at_least','last_record_queued','frame0_blocks_queued','frame1_blocks_queued','frame2_blocks_queued','frame3_blocks_queued','gpu_status'),map(int,fields[1:]))))
                    if len(fields)==10 and fields[0]=='L351':lifecycle.append(dict(zip(('mono_us','pid','exit_code','signal','source','return_reason','cpufreq_state','handoff','return_source'),map(int,fields[1:]))))
                except ValueError:continue
            policies=policies[-4096:];lifecycle=lifecycle[-512:]
            if len(extensions)>4096:extensions=dict(list(extensions.items())[-4096:])
    for row in policies:
        extension=extensions.get((row['mono_us'],row['policy_id']))
        if extension:
            if row['requested_max']!=extension['requested_max']:row['wire_conflict']=True
            row.update(extension);row['observed_max']=row['actual_max']
            row['validation_failure_reason']=REASONS352[row['validation_failure_reason']] if 0<=row['validation_failure_reason']<len(REASONS352) else 'UNKNOWN'
            row['transition_state']=STATES352[row['transition_state']] if 0<=row['transition_state']<len(STATES352) else 'UNKNOWN'
            row['direction']={-1:'DOWN',0:'UNCHANGED',1:'UP'}.get(row['direction'],'UNKNOWN')
            row['diagnostic_version']='NI-03.6' if 'timing_error' in extension else 'NI-03.5.2'
        else:
            row['diagnostic_version']='NI-03.5.1'
            row['validation_failure_reason']='LEGACY_POLICY_VALIDATION_CACHE_NOT_RECORDED' if row.get('error')==8 else 'LEGACY_UNSPECIFIED' if row.get('error') else 'NONE'
        row['detected_cpus']=[i for i in range(8) if row['detected_cpu_mask']&(1<<i)]
        for key in ('original_governor','requested_governor','actual_governor'):
            row[key+'_name']={0:'UNKNOWN/OTHER',1:'ondemand',2:'schedutil'}.get(row[key],'UNKNOWN')
        row['result_name']={0:'CONFIRMED/NO_WRITE',1:'OPEN_ERROR',2:'WRITE_ERROR',3:'SHORT_WRITE',4:'CLOSE_ERROR',5:'READ_ERROR',6:'READBACK_TIMEOUT',7:'SAFE_LOWER_ORIGIN_UNKNOWN',8:'VALIDATION_ERROR',9:'PENDING_TRANSITION'}.get(row['result'],'UNKNOWN')
    return policies,lifecycle

def verified_power(d,identity,release='NI-05.2'):
    """Re-decode the unique original stream. A cached verdict alone is never evidence."""
    if __package__:from .report import performance32
    else:from report import performance32
    try:
        if read(d,'ni03',{}).get('transport')!='physical-usb':return False
        if not identity or any((d/name).is_symlink() for name in ('attempt','result.txt','stop.txt')):return False
        if (d/'attempt').read_text().strip()!=release or (d/'stop.txt').exists():return False
        if not (d/'result.txt').read_text().strip():return False
        if any(read(d,k,{}).get('id')!=identity for k in ('baseline','android','after')):return False
        android,after=read(d,'android',{}),read(d,'after',{})
        if after.get('boot_completed')!='1' or after['ota'] not in (None,'idle'):return False
        if any(android.get(k)!=after.get(k) for k in android.keys()|after.keys() if k not in ('battery','ota')):return False
        path,=d.glob('*/events.jsonl')
        if path.parent.is_symlink() or path.is_symlink() or not path.is_file():return False
        rows,life=wire_records(path)
        perf=[]
        def collect(name,raw):
            if name=='performance.json':perf.extend(json.loads(raw))
        performance32(path,collect,'power')
        if any(read(d,key,None)!=data for key,data in (
                ('cpufreq-operations',rows),('lifecycle',life),('performance',perf))):return False
        proof=power_result(rows,life,perf,True,True,True,native=native_limits(release))
        session=read(d,'session-status',{})
        summary=read(d,'power-summary',{})
        return (proof['passed'] and proof==read(d,'power-probe',{}) and
                summary.get('power_state')=='PASS' and summary.get('cpufreq')=='CONFIRMED' and
                summary.get('rejections')==[] and summary.get('observed_us')==proof['observed_us'] and
                session.get('android_verified') is True and session.get('power_status')==0 and
                all(session.get(k)==v for k,v in summary.items()))
    except (OSError,ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError):
        return False

def power_eligible(logs,identity,build,revision):
    try:
        runs=sorted((x for x in Path(logs).glob('ni.*') if not x.is_symlink() and (x/'attempt').is_file()),
                    key=lambda x:(x/'attempt').stat().st_mtime_ns,reverse=True)
        for d in runs:
            if (d/'attempt').is_symlink():return False
            if (d/'attempt').read_text().strip()!='NI-05.2':continue
            cfg=read(d,'ni03',{})
            if cfg.get('release')!='NI-05.2' or not cfg.get('mode'):return False
            if cfg['mode']!='power':continue
            return cfg.get('revision')==revision and cfg.get('build')==build and verified_power(d,identity)
    except (OSError,ValueError,TypeError,AttributeError):
        return False
    return False

def native_limits(release):
    # Only the checked source tree can opt in. Standalone legacy decoders
    # and previous releases always require a positive userspace request.
    if release in ('NI-04.2','NI-04.3','NI-04.4','NI-04.4.1','NI-05.0','NI-05.1','NI-05.2') and __package__:
        from .ni04.policy import native_stock
        return native_stock()
    return None


def native_observation(r,stock):
    top=stock.get(r['policy_id'])
    value=r['actual_max']
    return (top and r['diagnostic_version']=='NI-03.6' and
            r['cpuinfo_max']==r['original_max']==top and 0<r['original_min']<=value<=top and
            r['requested_max']==r['pending_max']==r['last_request_us']==r['write_bytes']==0 and
            r['operation']==3 and r['governor_changed']==0 and r['actual_governor']==2 and
            value==r['cached_current']==r['validation_observed_max']==r['effective_max'] and
            r['transition_state']==('CONFIRMED' if value==top else 'EXTERNAL_LIMIT') and
            r['thermal_level']==0)


def power_result(policies,lifecycle,perf,verified,require352=False,require036=False,*,native=None):
    """Strict admission with bounded, explicit rejection evidence. No repaired history."""
    by={p:[r for r in policies if r['policy_id']==p] for p in (0,4,6)}
    duration=min((max(r['mono_us'] for r in rows)-min(r['mono_us'] for r in rows) for rows in by.values() if rows),default=0)
    rejected=[]
    def reject(reason,row=None):
        item={'reason':reason}
        if row is not None:item.update(policy_id=row.get('policy_id'),mono_us=row.get('mono_us'))
        rejected.append(item)
    modern=bool(policies) and all(r.get('diagnostic_version') in ('NI-03.5.2','NI-03.6') for r in policies)
    current=bool(policies) and all(r.get('diagnostic_version')=='NI-03.6' for r in policies)
    if not verified:reject('ANDROID_NOT_VERIFIED')
    if require352 and not modern:reject('ASYNC_EVIDENCE_REQUIRED')
    if require036 and not current:reject('NI036_EVIDENCE_REQUIRED')
    for policy,rows in by.items():
        if not rows:reject('POLICY_MISSING',{'policy_id':policy})
    if duration<15000000:reject('OBSERVATION_UNDER_15_SECONDS')
    for r in policies:
        if r.get('error'):reject('CPUFREQ_ERROR',r)
        if r['actual_max']<=0:reject('INVALID_ACTUAL_MAX',r)
        if r['actual_governor']!=2:reject('SCHEDUTIL_NOT_CONFIRMED',r)
        if r['detected_cpu_mask']!={0:15,4:48,6:192}.get(r['policy_id']):reject('TOPOLOGY_MISMATCH',r)
        asynchronous=r.get('diagnostic_version') in ('NI-03.5.2','NI-03.6')
        if asynchronous and (r.get('sensor_us',0)<=0 or not 0<=r['mono_us']-r['sensor_us']<=1500000):reject('SENSOR_TIMESTAMP_INVALID_OR_STALE',r)
        if native is not None:
            if not native_observation(r,native):reject('INVALID_NATIVE_OBSERVATION',r)
        elif asynchronous and r.get('transition_state')=='PENDING':
            if not 0<=r['transition_age_us']<=1000000:reject('PENDING_AGE_OUT_OF_BOUNDS',r)
            if r['pending_max']<=0:reject('PENDING_TARGET_MISSING',r)
            if r['actual_max'] not in (r['pending_from'],r['pending_max'],r['superseded_max']):reject('UNEXPECTED_PENDING_READBACK',r)
        elif r['actual_max']>r['requested_max']:reject('ACTUAL_ABOVE_REQUEST',r)
        if r.get('diagnostic_version')=='NI-03.6':
            state=r.get('transition_state')
            if state not in ('PENDING','CONFIRMED','EXTERNAL_LIMIT'):reject('INVALID_TRANSITION_STATE',r)
            start=r.get('transition_started_us',0)
            if start and r.get('transition_deadline_us')!=start+1000000:reject('INVALID_DEADLINE',r)
            if state=='PENDING':
                if r.get('transition_completed_us') or r.get('transition_duration_us') or r.get('since_completion_us'):
                    reject('PENDING_ALREADY_COMPLETED',r)
                if r.get('pending_max')!=r.get('requested_max'):reject('PENDING_TARGET_CONFLICT',r)
            elif r.get('pending_max') or (start and not r.get('transition_completed_us')):
                reject('INCOMPLETE_CONFIRMATION',r)
            if r.get('wire_conflict'):reject('WIRE_CONFLICT',r)
            if r.get('timing_error') or r.get('transition_age_us',-1)<0:reject('MONOTONIC_CHRONOLOGY_INVALID',r)
            if r.get('transition_state')=='PENDING' and (not r.get('transition_started_us') or
                    r['transition_age_us']!=r['mono_us']-r['transition_started_us']):
                reject('PENDING_AGE_MISMATCH',r)
            for key in ('transition_started_us','last_confirmed_us','last_validation_us','last_request_us','transition_completed_us'):
                if not 0<=r.get(key,-1)<=r['mono_us']:reject('EVENT_TIMESTAMP_INVALID:'+key,r)
            completed=r.get('transition_completed_us',0)
            if completed:
                expected=completed-r.get('transition_started_us',0)
                if expected<0 or expected!=r.get('transition_duration_us'):reject('COMPLETED_DURATION_MISMATCH',r)
                if expected>1000000:reject('COMPLETED_DURATION_OUT_OF_BOUNDS',r)
                if r.get('transition_state')!='PENDING' and r.get('transition_age_us')!=r.get('transition_duration_us'):reject('COMPLETED_AGE_MISMATCH',r)
                if r.get('since_completion_us')!=r['mono_us']-completed:reject('COMPLETION_AGE_MISMATCH',r)
    if current:
        for rows in by.values():
            if any(b['mono_us']<=a['mono_us'] for a,b in zip(rows,rows[1:])):reject('NON_MONOTONIC_SAMPLE')
        if len({tuple(r['mono_us'] for r in rows) for rows in by.values()})!=1:reject('PARTIAL_POLICY_BATCH')
        states=[r['status'] for r in perf if r.get('kind')=='state' and r.get('status')!=-1]
        if not states or states[-1]!=0 or any(n not in (0,10) for n in states):reject('BAD_FINAL_STATUS')
        exits=[r for r in lifecycle if r.get('return_reason')]
        if not exits or any(r['return_reason']!=1 or r.get('cpufreq_state')!=1 or
                            r.get('return_source')!=1 or r.get('signal') or r.get('exit_code') for r in exits):
            reject('BAD_FINAL_RETURN')
        if any(r.get('kind')=='thermal' and (r.get('lost') or r.get('reason') not in (None,0,1)) for r in perf):
            reject('THERMAL_LOSS_OR_STOP')
    if modern:
        for rows in by.values():
            if not rows:continue
            r=rows[-1]
            if not (r.get('transition_state') in ('CONFIRMED','EXTERNAL_LIMIT') and not r['pending_max'] and r['actual_max']==r['cached_current']==r['effective_max']):reject('FINAL_POLICY_NOT_CONFIRMED',r)
    masks=[r for r in perf if r.get('kind')=='thermal']
    if not masks:reject('THERMAL_EVIDENCE_MISSING')
    for r in masks:
        for key in ('errors','invalid','limited'):
            if r.get(key):reject('THERMAL_'+key.upper(),r)
    if not any(r.get('kind')=='state' and r.get('status')==0 for r in perf):reject('SUCCESSFUL_POWER_STATUS_MISSING')
    if not any(r.get('return_reason')==1 and r.get('cpufreq_state')==1 for r in lifecycle):reject('CONFIRMED_SOFTWARE_RETURN_MISSING')
    return dict(passed=not rejected,observed_us=duration,policies={str(k):v[-1] if v else None for k,v in by.items()},physical=None,
        diagnostic_version='NI-03.6' if current else 'NI-03.5.2' if modern else 'NI-03.5.1',rejection_count=len(rejected),rejections=rejected[:256])
