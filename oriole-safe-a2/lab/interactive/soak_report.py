"""Validate the uninterrupted, release-ramdisk virt run. No host devices."""
from pathlib import Path
import hashlib
import re
import statistics
import sys
from PIL import Image

root=Path(sys.argv[1])
log=(root/'screen-vm.log').read_text(errors='replace')
if any(e in log for e in ('Restarting system','BUG:', 'Kernel panic', 'Oops:',
                           'initramfs unpacking failed','NURA GUI respawn','TIMER STOP')):
    raise ValueError('failure in guest log')
if log.count('TIMER guards OK') != 1:
    raise ValueError('guard confirmation')
rows=[tuple(map(int,row)) for row in re.findall(
    r'NURA NI-02 PID=1 beat=(\d+) uptime_ms=(\d+) free_kb=(\d+) screen=(\d+) respawns=(\d+) reason=(\d+)',log)]
if len(rows)<1801 or rows[-1][1]-rows[0][1]<1800000:
    raise ValueError('short run')
if any(i!=r[0] or r[4] or r[5] or (i>=10 and (r[3]!=2 or not r[2])) for i,r in enumerate(rows,1)):
    raise ValueError('missing beat, display, memory, restart or exit')
gaps=[b[1]-a[1] for a,b in zip(rows,rows[1:])]
if min(gaps)<=0:
    raise ValueError('clock')
mem=[r[2] for r in rows if r[0]>=60]
print('beats',len(rows),'uptime_ms',rows[-1][1], 'span_ms',rows[-1][1]-rows[0][1],
      'largest_interval_ms',max(gaps),'respawns=0 reason=0')
print('MemAvailable KiB after beat 60',min(mem),max(mem),
      'median first 60',statistics.median(mem[:60]),'median last 60',statistics.median(mem[-60:]))
seen=set()
for beat in (10,55,175,301,900,1801):
    with Image.open(root/f'screen-qemu-{beat}.png') as im:
        if im.size!=(1080,2400) or im.mode!='RGB' or bytes.fromhex('60e6d2') not in im.tobytes():
            raise ValueError('bad guest image')
        sig=hashlib.sha256(im.tobytes()).hexdigest()
        seen.add(sig)
        print('RGB',beat,sig)
if len(seen)<3:
    raise ValueError('no sustained display updates')
print('PASS 30 minutes or more in virt with SimpleDRM')
