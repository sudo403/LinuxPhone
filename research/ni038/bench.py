"""Matched host decoder and decoder + observer costs over identical bytes."""
import argparse
import json
import resource
import statistics
import time
from pathlib import Path
from consumer import consume
from telemetry import records

p=argparse.ArgumentParser()
p.add_argument('logs',type=Path)
p.add_argument('mode',choices=['decode','observe'])
a=p.parse_args()
fn=records if a.mode=='decode' else consume
cost=[]
for iteration in range(4):
    n=size=flights=0
    start=time.process_time_ns()
    for path in sorted(a.logs.glob('ni.*/*/events.jsonl')):
        with path.open() as stream:
            for row in fn(stream):
                n+=1
                size+=len(json.dumps(row,separators=(',',':')))+1
                flights+=len(row.get('flight',[]))
    cost.append((time.process_time_ns()-start)/1e6)
print(a.mode,n,size,flights,round(statistics.median(cost),2),
      resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
