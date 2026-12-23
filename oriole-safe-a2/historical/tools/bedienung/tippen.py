# tippen.py TASTE [TASTE…] – virtuelle Tastatur (uinput), als root
import sys, time
from evdev import UInput, ecodes as e
codes=[getattr(e,'KEY_'+k) for k in sys.argv[1:]]
u=UInput({e.EV_KEY:[getattr(e,'KEY_'+k) for k in ('0','1','2','3','4','5','6','7','8','9','ENTER','ESC','LEFTSHIFT','SPACE')]},name='claude-tastatur')
time.sleep(1.5)
for c in codes:
    u.write(e.EV_KEY,c,1);u.syn();time.sleep(.05);u.write(e.EV_KEY,c,0);u.syn();time.sleep(.25)
time.sleep(.5);u.close()
