"""Power Probe presentation. Software return source is not hardware reset origin."""
import json
from pathlib import Path
if __package__:from .stability351 import read,power_result,native_limits,COLUMNS,X_COLUMNS352,X_COLUMNS036,REASONS352
else:from stability351 import read,power_result,native_limits,COLUMNS,X_COLUMNS352,X_COLUMNS036,REASONS352

def summary(d,verified=None,require352=None,require036=None,*,release=None):
    if release is None:release=read(d,"ni03",{}).get("release")
    policy=read(d,'cpufreq-operations',[]);life=read(d,'lifecycle',[]);perf=read(d,'performance',[])
    if verified is None:verified=read(d,'session-status',{}).get('android_verified',False)
    current=release in ('NI-03.6','NI-03.6.1','NI-04.2','NI-04.3','NI-04.4','NI-04.4.1','NI-05.0','NI-05.1','NI-05.2')
    if require036 is not None:current=require036
    if require352 is None:require352=current or release=='NI-03.5.2'
    proof=power_result(policy,life,perf,verified,require352,current,
                       native=native_limits(release))
    failed=any(r.get('error') for r in policy)
    source=next((r.get('return_source') for r in reversed(life) if r.get('return_source')),None)
    heat=read(d,'power-report',[])
    thermal=any(r.get('reason') in (3,4) for r in heat) or any(r.get('return_reason') in (3,4) for r in life)
    state='PASS' if proof['passed'] else 'FAIL' if failed or source in (4,5,6) else 'INCOMPLETE'
    cpu='VALIDATION ERROR' if any(r.get('error',0)&8 for r in policy) else 'ERROR' if failed else 'CONFIRMED' if proof['passed'] else 'INCOMPLETE'
    return dict(power_state=state,cpufreq=cpu,return_requested_by={1:'Nura probe completion',4:'CPUFreq controller',5:'worker monitor',6:'waitpid monitor'}.get(source,'UNKNOWN'),thermal_shutdown='YES' if thermal else 'NO' if heat else 'UNKNOWN',android_return='VERIFIED' if verified else 'UNKNOWN',hardware_reset_origin='UNKNOWN',observed_us=proof['observed_us'],rejection_count=proof['rejection_count'],rejections=proof['rejections'])

def compact(result):
    lines=[f"Power Probe — {result['power_state']}",f"CPUFreq — {result['cpufreq']}",f"Return requested by — {result['return_requested_by']}",f"Thermal shutdown — {result['thermal_shutdown']}",f"Android return — {result['android_return']}",f"Hardware reset mechanism — {result['hardware_reset_origin']}",f"Delivered observation — {result['observed_us']/1e6:.3f} s"]
    for r in result.get('rejections',[]):
        lines.append('Admission rejected — '+r['reason']+(f" · policy{r['policy_id']} · {r['mono_us']} us" if r.get('policy_id') is not None else ''))
    if result.get('rejection_count',0)>len(result.get('rejections',[])):lines.append('Дополнительные отказы: '+str(result['rejection_count']-len(result['rejections'])))
    return '\n'.join(lines)

class Progress:
    def __init__(self,record):self.record=record;self.rows={};self.extensions={};self.flags=set();self.level=None;self.start=None;self.second=-1;self.status=-1
    def once(self,key,text):
        if key not in self.flags:self.record(text);self.flags.add(key)
    def feed(self,event):
        source=event.get('source');text=event.get('text','');parts=text.split()
        if source=='stability' and parts:
            try:
                if parts[0]=='C351' and len(parts)==33:
                    r=dict(zip(COLUMNS,map(int,parts[1:])));self.rows[r['policy_id']]=r
                    self.once('topology','Power · проверка топологии CPU')
                    self.once('cpu','Power · проверка CPUFreq')
                    self.once('caps','Power · применение ограничений')
                    if len(self.rows)==3 and all(r['actual_governor']==2 for r in self.rows.values()):self.once('gov','Power · schedutil активирован')
                    if r['error']:
                        self.once(('error',r['policy_id']),f"Power · CPUFreq validation failed · Policy {r['policy_id']} · requested {r['requested_max']/1000:g} MHz · observed {r['actual_max']/1000:g} MHz")
                if (parts[0]=='X352' and len(parts)==29) or (parts[0]=='X036' and len(parts)==33):
                    r=dict(zip(X_COLUMNS036 if parts[0]=='X036' else X_COLUMNS352,map(int,parts[1:])));reason=r['validation_failure_reason']
                    if reason not in (0,5,6):self.once(('detail',r['policy_id'],reason),f"Power · Policy {r['policy_id']} · previous confirmed {r['previous_confirmed_max']/1000:g} MHz · reason {REASONS352[reason] if 0<=reason<len(REASONS352) else 'UNKNOWN'}")
                    self.extensions[r['policy_id']]=r
                    if r['pending_max']:self.flags.discard('confirmed')
                    if len(self.extensions)==3 and len({x['mono_us'] for x in self.extensions.values()})==1 and all(x['transition_state'] in (0,2) and not x['pending_max'] for x in self.extensions.values()):self.once('confirmed','Power · ограничения подтверждены')
            except (ValueError,KeyError):return
        if source=='performance' and parts[:2]==['N32','thermal'] and len(parts)==22:
            try:at=int(parts[2]);level=int(parts[3])
            except ValueError:return
            names=('NORMAL','WARM','THROTTLE','CRITICAL')
            if level!=self.level and 0<=level<4:
                if self.level is not None:self.record(f'Power · {names[self.level]} → {names[level]}')
                self.level=level
            if self.start is not None:
                sec=min(18,max(0,(at-self.start)//1000000))
                if sec!=self.second:self.record(f'Power · наблюдение {sec}/18 с');self.second=sec
        if source=='performance' and parts[:2]==['N32','state'] and len(parts)>=4:
            try:status=int(parts[3])
            except ValueError:return
            if status!=self.status:
                self.status=status
                if status==10:
                    self.once('stable','Power · температурная стабилизация')
                    # Thermal samples carry the device clock; next sample anchors observation.
                    self.start=self.last_us if hasattr(self,'last_us') else None
                elif status==0:self.once('done','Power · проверка завершена')
                elif status>0:self.once('stop','Power · проверка остановлена · status '+str(status))
        if source=='performance' and parts[:2]==['N32','thermal'] and len(parts)==22:
            self.last_us=int(parts[2])
            if self.status==10 and self.start is None:self.start=self.last_us
