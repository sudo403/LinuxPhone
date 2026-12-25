"""Private helper for exercising guest UI only over the owned QEMU socket."""
import sys,time
from pathlib import Path
src=Path.home().joinpath("Apps/LinuxPhone/work/ni0342/src/oriole-safe-a2/lab/interactive/qmp03.py").read_text()
exec(src.split('for a in sys.argv[2:]')[0])
def move(x,y):
 cmd('input-send-event',events=[dict(type='abs',data=dict(axis=k,value=int(v*32767))) for k,v in zip('xy',(x,y))])
def btn(down):
 cmd('input-send-event',events=[dict(type='btn',data=dict(button='left',down=down))])
def click(x,y,pause=.18):
 move(x,y); time.sleep(.1); btn(True); time.sleep(pause); btn(False); time.sleep(.2)
def key(k):
 cmd('send-key',keys=[dict(type='qcode',data=k)]);time.sleep(.26)
def finger(start,end,hold=False):
 def event(action,axis='x',value=0):
  data=dict(type=action,slot=0,axis=axis,value=int(value*32767))
  data['tracking-id']=-1 if action=='end' else 1
  return dict(type='mtt',data=data)
 for i in range(13):
  t=i/12
  x,y=(a*(1-t)+b*t for a,b in zip(start,end))
  cmd('input-send-event',events=[event('begin' if not i else 'update'),event('data','x',x),event('data','y',y)])
  time.sleep(.1 if hold else .035)
 cmd('input-send-event',events=[event('end')])
for a in sys.argv[2:]:
 if a.startswith(('finger=','hold=')):
  v=list(map(float,a.partition('=')[2].split(',')))
  finger(v[:2],v[-2:],a.startswith('hold='))
 elif a in ('up','edge'):
  y=.997 if a=='edge' else .904
  move(.5,y);time.sleep(.15);btn(True)
  for i in range(1,22): move(.5,y-.031*i);time.sleep(.05)
  btn(False)
 elif a=='scroll':
  move(.53,.81)
  for i in range(5):
   cmd('input-send-event',events=[dict(type='btn',data=dict(button='wheel-down',down=v)) for v in (True,False)]);time.sleep(.27)
 elif a=='auth':
  assert 'code' in globals()
  time.sleep(2)
  for n in code:key(n);time.sleep(.45)
  time.sleep(.8);key("ret")
 elif a.startswith('text='):
  for n in a[5:]: key({' ':'spc','-':'minus','\n':'ret'}.get(n,n))
 elif a.startswith('key='): key(a[4:])
 elif a.startswith('click='):click(*map(float,a[6:].split(',')))
 elif a.startswith('wait='):time.sleep(float(a[5:]))
 else:
  from PIL import Image
  cmd('screendump',filename='/tmp/q/output.ppm')
  im=Image.open(d/'output.ppm');im.save(d/(a+'.png'));im.thumbnail((320,680));im.save(d/(a+'-small.png'))
f.close();s.close()
