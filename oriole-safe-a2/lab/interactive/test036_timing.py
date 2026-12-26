"""Production C chronology and strict admission, offline no device access."""
import copy,json,os,re,resource,subprocess,tempfile,time
from pathlib import Path
from stability351 import power_result,power_eligible,read,wire_records,X_COLUMNS036
here=Path(__file__).resolve().parent
old=subprocess.check_output(['git','show','a011924052b4fd01ff1b203bec42f4278ac50809:oriole-safe-a2/lab/interactive/flight35.h'],text=True)
expression=re.search(r'c\[i\].transition_started_us\?now-c\[i\].transition_started_us:0',old).group()
helper=(here/'thermal35.h').read_text().split('static int64_t elapsed036',1)[1].split('struct cluster35',1)[0]
c='#include <stdint.h>\n#include <assert.h>\n#include <stdio.h>\nstatic int64_t elapsed036'+helper+"\nint main(void){struct {uint64_t transition_started_us;}c[1]={{60096856}};int i=0;uint64_t now=60096417;int64_t old="+expression+";assert(old==-439);assert(elapsed036(now,c[0].transition_started_us)==-1);now=60097000;assert(elapsed036(now,c[0].transition_started_us)==144);assert(elapsed036(now,0)==0);puts(\"PASS exact baseline unsigned underflow and production checked delta\");}"
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp);(d/'clock.c').write_text(c)
 subprocess.run(['clang','-O1','-g','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-fno-sanitize-recover=all',str(d/'clock.c'),'-o',str(d/'clock')],check=True)
 subprocess.run([str(d/'clock')],check=True)
rows=[]
for at in (2000000,18000000):
 for policy,mask in ((0,15),(4,48),(6,192)):
  rows.append(dict(mono_us=at,policy_id=policy,actual_max=100,requested_max=100,actual_governor=2,detected_cpu_mask=mask,error=0,sensor_us=at-10,diagnostic_version='NI-03.6',transition_state='CONFIRMED',pending_max=0,cached_current=100,effective_max=100,transition_age_us=250000,transition_started_us=1000000,transition_deadline_us=2000000,transition_completed_us=1250000,transition_duration_us=250000,since_completion_us=at-1250000,timing_error=0,last_confirmed_us=1250000,last_validation_us=at-1,last_request_us=1000000))
perf=[dict(kind='thermal',errors=0,invalid=0,limited=0),dict(kind='state',status=0)]
life=[dict(return_reason=1,return_source=1,cpufreq_state=1)]
def proof(r=rows,l=life,p=perf):return power_result(r,l,p,True,True,True)
assert proof()['passed']
for key,value,want in [('sensor_us',2000001,'SENSOR_TIMESTAMP'),('last_request_us',2000001,'EVENT_TIMESTAMP'),('transition_duration_us',0,'COMPLETED_DURATION'),('since_completion_us',0,'COMPLETION_AGE'),('timing_error',1,'MONOTONIC')]:
 r=copy.deepcopy(rows);r[0][key]=value;q=proof(r);assert not q['passed'] and any(want in x['reason'] for x in q['rejections']),q
r=copy.deepcopy(rows);r[0].update(transition_state='PENDING',transition_age_us=-439,pending_max=100,pending_from=100,superseded_max=0)
assert not proof(r)['passed']
r[0].update(transition_age_us=1)
assert any(x['reason']=='PENDING_AGE_MISMATCH' for x in proof(r)['rejections'])
assert not proof(l=[])['passed'] and not proof(p=[])['passed']
r=copy.deepcopy(rows)
for x in r:x['diagnostic_version']='NI-03.5.2'
assert not proof(r)['passed'] # no inherited eligibility
with tempfile.TemporaryDirectory() as tmp:
 root=Path(tmp);d=root/'ni.fixture';d.mkdir();(d/'attempt').write_text('NI-03.9.1');(d/'result.txt').write_text('verified')
 def put(name,data):(d/(name+'.json')).write_text(json.dumps(data))
 put('ni03',dict(release='NI-03.9.1',build='fixture-build',revision='fixture-revision',mode='power'))
 for name in ('baseline','android','after'):put(name,{'id':'fixture-identity'})
 put('power-probe',dict(passed=True,diagnostic_version='NI-03.5.2'))
 assert not power_eligible(root,'fixture-identity','fixture-build','fixture-revision')
 put('power-probe',dict(passed=True,diagnostic_version='NI-03.6'))
 assert not power_eligible(root,'fixture-identity','fixture-build','fixture-revision')
 assert not power_eligible(root,'other','fixture-build','fixture-revision')
 assert not power_eligible(root,'fixture-identity','other','fixture-revision')
 assert not power_eligible(root,'fixture-identity','fixture-build','other')
 (d/'attempt').write_text('NI-03.5.2')
 assert not power_eligible(root,'fixture-identity','fixture-build','fixture-revision')
 (d/'attempt').write_text('NI-03.9.1')
 (d/'stop.txt').touch();assert not power_eligible(root,'fixture-identity','fixture-build','fixture-revision')
if os.environ.get('NI036_LOG'):
 d=Path(os.environ['NI036_LOG']);before={p.name:p.read_bytes() for p in d.glob('*.json')}
 result=power_result(read(d,'cpufreq-operations',[]),read(d,'lifecycle',[]),read(d,'performance',[]),True,True)
 assert not result['passed'] and result['observed_us']==26369559
 assert len(result['rejections'])==5 and all(x['reason']=='PENDING_AGE_OUT_OF_BOUNDS' for x in result['rejections'])
 assert before=={p.name:p.read_bytes() for p in d.glob('*.json')}
 print('PASS original physical evidence unchanged: exactly five pending-age rejections, no other rejected gate')
t=time.perf_counter();cpu=time.process_time()
for _ in range(10000):assert proof()['passed']
print(json.dumps(dict(validation_iterations=10000,wall_s=time.perf_counter()-t,cpu_s=time.process_time()-cpu,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)))
print('PASS NI036 chronology/sensor race/completion duration/freshness/fail-closed regressions')
