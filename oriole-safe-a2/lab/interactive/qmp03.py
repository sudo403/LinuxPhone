import socket,sys,json,time
from pathlib import Path
d=Path.home()/'Apps/LinuxPhone/work/ni0341/vm'/sys.argv[1]
s=socket.socket(socket.AF_UNIX);s.connect(str(d/'sock'))
f=s.makefile('r')
def cmd(c,**kw):
 s.sendall(json.dumps(dict(execute=c,arguments=kw)).encode()+b'\n')
 while True:
  j=json.loads(f.readline())
  if 'return' in j:return j['return']
  if 'error' in j:raise Exception(j)
assert 'QMP' in json.loads(f.readline())
cmd('qmp_capabilities')
for a in sys.argv[2:]:
 if a=='quit':cmd('quit')
 elif a.startswith('click='):
  x,y=map(float,a[6:].split(','))
  def btn(down):return dict(type='btn',data=dict(button='left',down=down))
  cmd('input-send-event',events=[dict(type='abs',data=dict(axis=k,value=int(v*32767))) for k,v in zip('xy',(x,y))]+[btn(True)])
  time.sleep(.15)
  cmd('input-send-event',events=[btn(False)])
 elif a.startswith('wait='):time.sleep(float(a.split('=')[1]))
 elif a.startswith('key='):cmd('send-key',keys=[dict(type='qcode',data=a[4:])])
 else:
  from PIL import Image
  cmd('screendump',filename='/tmp/q/output.ppm')
  im=Image.open(d/'output.ppm')
  print(im.size)
  im.save(d/(a+'.png'))
  im.thumbnail((320,680))
  im.save(d/(a+'-small.png'))
