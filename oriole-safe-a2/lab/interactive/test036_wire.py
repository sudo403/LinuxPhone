"""Validate the real watch35/ACM wire from the bounded synthetic C fixture."""
import json,sys,tempfile
from pathlib import Path
from stability351 import wire_records
wire=Path(sys.argv[1]);lines=wire.read_text().splitlines()
with tempfile.TemporaryDirectory() as tmp:
 p=Path(tmp)/'wire.jsonl';p.write_text(''.join(json.dumps({'source':'phone','text':s+'\n'})+'\n' for s in lines))
 rows,_=wire_records(p)
 assert len(rows)>=15 and {r['policy_id'] for r in rows}=={0,4,6}
 assert all(r['diagnostic_version']=='NI-03.6' and r['timing_error']==0 for r in rows)
 assert all(r['transition_age_us']>=0 and r['since_completion_us']>=0 and 0<r['sensor_us']<=r['mono_us'] for r in rows)
 for r in rows:
  if r['transition_completed_us']:
   assert r['transition_duration_us']==r['transition_completed_us']-r['transition_started_us']
   assert r['since_completion_us']==r['mono_us']-r['transition_completed_us']
 batches={r['mono_us'] for r in rows}
 assert any({r['policy_id'] for r in rows if r['mono_us']==t}=={0,4,6} for t in batches)
 print(json.dumps({'fixture_only':True,'policies':3,'decoded_rows':len(rows),'timing_errors':0,'sensor_future_rows':0,'shared_publish_clock':True,'completed_duration_consistent':True}))
