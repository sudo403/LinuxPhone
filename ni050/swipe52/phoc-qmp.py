"""One slow, short, upward synthetic touch. No keyboard and no PIN entry."""
import json
from pathlib import Path
import socket
import sys
import time
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parent))
import phoc_check

stage=Path(sys.argv[1]).resolve(strict=True)
results=Path(__file__).resolve().parents[3]/'bt52/swipe'
if stage.parent != Path('/tmp') or not stage.name.startswith('swp52.') or not (stage/'qmp.sock').is_socket():
    raise ValueError('isolated test guest required')


def log():
    return (stage/'serial.private').read_text(errors='replace')


def cmd(name,**params):
    sock.sendall(json.dumps({'execute':name,'arguments':params}).encode()+b'\n')
    while True:
        response=json.loads(stream.readline())
        if 'error' in response:
            raise RuntimeError(response['error']['desc'])
        if 'return' in response:
            return response['return']


def screenshot(tag):
    cmd('screendump',filename='/tmp/q/scene.ppm')
    im=Image.open(stage/'scene.ppm')
    if im.size != (720,1600):
        raise RuntimeError('unexpected resolution')
    if tag=='locked' and phoc_check.layout(im)!='locked':
        raise RuntimeError('touch requires the expected locked scene')
    frame=results/(tag+'.png')
    if frame.is_symlink():
        raise ValueError('expected regular screenshot file')
    im.save(frame)
    print('Captured',tag,flush=True)


def touch(kind,x,y):
    def point(event,axis='x',value=0):
        data={'type':event,'axis':axis,'slot':0,'tracking-id':-1 if event=='end' else 0,'value':int(value*32767)}
        return {'type':'mtt','data':data}
    events=[point(kind)]
    if kind!='end':
        events.extend([{'type':'btn','data':{'button':'touch','down':True}},point('data','x',x),point('data','y',y)])
    cmd('input-send-event',events=events)


markers=['SWP52_ELF','SWP52_REQUIRED','SWP52_PHOC','SWP52_TOUCH','SWP52_READY']
if not all(marker in log() for marker in markers):
    raise RuntimeError('guest not ready')
with socket.socket(socket.AF_UNIX) as sock:
    sock.settimeout(20)
    sock.connect(str(stage/'qmp.sock'))
    stream=sock.makefile('r')
    json.loads(stream.readline())
    cmd('qmp_capabilities')
    screenshot('locked')
    time.sleep(1)
    touch('begin',.30,.35)
    for n in range(1,13):
        time.sleep(.09)
        touch('update',.30,.35-.008*n)
    touch('end',.30,.254)
    for tag,delay in [('gesture',1.4),('keypad',2.3),('after',4.0),('idle',11.0)]:
        time.sleep(delay)
        screenshot(tag)
    stream.close()
time.sleep(2)
print('Locked observations',log().count('SWP52_LOCKED'),flush=True)
for _ in range(380):
    if 'SWP52_END' in log() or 'SWP52_FAIL' in log():
        break
    time.sleep(1)
if 'SWP52_END' not in log():
    raise RuntimeError('unconfirmed guest')
