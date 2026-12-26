"""Re-run original RAM transfer, PIN in process memory, guest-only UI exercises."""
from installer import LAB, ROOTS
import os,sys
s=(LAB/'vmwire03.py').read_text()
def replace(a,b):
    global s
    if s.count(a)!=1:raise ValueError(a)
    s=s.replace(a,b)
replace('here=Path(__file__).resolve().parent',f'here=Path({str(LAB)!r})')
replace('work/ni036/vm','work/ni037/vm')
touch=(LAB/'touch32.py').read_text()
qmp=(LAB/'qmp03.py').read_text().replace('work/ni036/vm','work/ni037/vm')
touch=touch.replace(touch.splitlines()[3], 'src='+repr(qmp))
assert 'ni036/src' not in touch
touch=touch.replace(" if a.startswith(('finger='", """ if a=='closeapp':
  cmd('send-key',keys=[dict(type='qcode',data=n) for n in ('alt','f4')]);time.sleep(6)
 elif a=='pair':
  def mt(kind,i,axis='x',v=0):
   return dict(type='mtt',data={'type':kind,'slot':i,'axis':axis,'value':int(v*32767),'tracking-id':-1 if kind=='end' else 20+i})
  for k in range(10):
   ev=[]
   for i in (0,1):
    ev.extend([mt('begin' if not k else 'update',i),mt('data',i,'x',.5+(i*2-1)*(.1+.015*k)),mt('data',i,'y',.65)])
   cmd('input-send-event',events=ev);time.sleep(.08)
  cmd('input-send-event',events=[mt('end',0),mt('end',1)])
 elif a.startswith(('finger='""")
hook="(here/'touch32.py').read_text()"
if s.count(hook)!=2:raise ValueError('touch source changed')
s=s.replace(hook,repr(touch))
replace("sys.argv.extend(['click=.625,.145','wait=52','firefox-home',","""sys.argv.extend(['click=.125,.171','wait=20','terminal','text=uname -m','key=ret','wait=4','uname','closeapp','launcher1',
                             'click=.125,.265','wait=18','files','closeapp','launcher2',
                             'click=.125,.51','wait=26','settings','closeapp','launcher3',
                             'click=.625,.17','wait=52','firefox-home',""")
replace("'wait=4','canvas-touch']","'wait=4','canvas-touch','pair','wait=4','after-pair','wait=90','soak']")
replace("    print('RAM QEMU waiting',flush=True)","""    text=(q/'serial').read_text(errors='replace')
    assert 'NURA_VM_PACKAGE_STATUS_OK' in text and 'NURA VM ARM64 digest + mounts OK' in text
    assert 'Kernel panic' not in text and 'Out of memory:' not in text
    print('RAM transfer, systemd helper, QMP sequence complete, inspect screenshots',flush=True)
    sys.argv=['qmp',q.name,'quit']
    exec(qmp_source,{})
    vm.wait(timeout=20)
    sys.exit(0)""")
sys.path[:0]=[str(LAB),str(LAB.parents[1])]
if sys.argv[1:]==['--input']:
    # Dedicated second run. Verify results visually, since QMP acknowledgements alone prove no UI state.
    parts=s.split("if os.getenv('NI_VM_UI')=='accept36':\n            sys.argv.extend(")
    assert len(parts)==2
    sequence=['click=.625,.17','wait=52','firefox-home','finger=.42,.40,.42,.40','wait=18','browser-lab',
              'hold=.74,.78,.74,.32','wait=5','before-webgl','finger=.36,.725,.36,.725','wait=18','webgl',
              'finger=.36,.51,.36,.51','wait=12','webgl-check',
              'key=home','wait=4','reset','finger=.45,.402,.45,.402','wait=11','keyboard',
              'finger=.45,.86,.45,.86','wait=4','osk','finger=.55,.86,.55,.86','wait=4','osk2']
    replace(parts[1].split(")\n        if os.getenv('NI_VM_UI')=='settings35'")[0],repr(sequence))
    name='input-final'
elif len(sys.argv)==1:
    name='audit'
else:
    raise SystemExit('only optional --input supported')
sys.argv=['vmwire03.py',name,str(ROOTS['B'][0])]
os.environ.update(NI_MTT='1',NI_VM_UI='accept36',NI_EIGHT='1',NI_VM_AUTO='1')
exec(compile(s,'vmwire037','exec'),dict(qmp_source=qmp))
