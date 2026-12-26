"""Bounded host CPU comparison for the same worker trace. Not physical evidence."""
from installer import R, P, OLD
import importlib.util, time, tempfile, json, resource
from pathlib import Path

def load(tag,src):
    spec=importlib.util.spec_from_file_location(tag,src/'oriole-safe-a2/lab/interactive/stability351.py')
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

def run():
    base=load('baseline',OLD/'src')
    new=load('candidate',P/'work/ni0361/src')
    suite=Path((R/'checks/suite.log').read_text().splitlines()[0])
    assert suite.resolve().parent==P/'work/ni0361' and suite.name.startswith('run.')
    wire=suite/'test351_combined.run/wire'
    with tempfile.TemporaryDirectory() as tmp:
        stream=Path(tmp)/'events.jsonl'
        stream.write_text(''.join(json.dumps(dict(source='phone',text=line+'\n'))+'\n' for line in wire.read_text().splitlines()))
        rows,_=new.wire_records(stream)
        assert len(rows)==60 and base.wire_records(stream)[0]==rows
    # The C integration fixture has no physical terminal response.
    life=[dict(return_reason=1,return_source=1,cpufreq_state=1,exit_code=0,signal=0)]
    perf=[dict(kind='thermal',errors=0,invalid=0,limited=0),dict(kind='state',status=0)]
    for module in (base,new,new,base):
        f=module.power_result
        trial=f(rows,life,perf,True,True,True)
        start=time.process_time_ns()
        for _ in range(500):f(rows,life,perf,True,True,True)
        print(module.__name__,len(rows),trial['passed'],trial['rejection_count'],
              round((time.process_time_ns()-start)/500000,2),'us/call',resource.getrusage(0).ru_maxrss,'KiB')
if __name__=='__main__':run()
