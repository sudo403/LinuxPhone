"""Audit a captured guest console. No use of host or device data sources."""
import json
import re
import sys
from pathlib import Path
from monitor import SHA

def require(ok, msg):
    if not ok:
        raise SystemExit('incomplete VM check: '+msg)

rows = [json.loads(x) for x in Path(sys.argv[1]).read_text().splitlines()]
require(rows[-1]['text'] == 'session-stop', 'unclean capture')
data = ''.join(x['text'] for x in rows if x['source']=='vm').replace('\r','')
for s in ('PTY: ORIOLE GO live1','PTY: ORIOLE RX COMPLETE','ORIOLE VERIFIED '+SHA,
          'ORIOLE MOUNTED squashfs loop0 ro overlay tmpfs','ORIOLE HANDOFF systemd',
          'MODULE_ABI_OK','ORIOLE HEARTBEAT','DRIVERS begin','VM_WITH_UI','wayland-0',
          'ORIOLE_GUEST_OK','reboot: Power down'):
    require(s in data,s)
for s in ('phoc','phosh'):
    require(re.search(r'\d+\s+lab\s+'+s+r'$',data,re.M),s)
samples = [tuple(map(int,m)) for m in re.findall(
    r'^MemTotal:(\d+) MemAvailable:(\d+) SwapTotal:(\d+) Shmem:(\d+) CmaTotal:(\d+) CmaFree:(\d+)',data,re.M)]
require(samples and all(r[2]==0 for r in samples),'swap')
with_ui = data.split(']: VM_WITH_UI\n',1)[1]
ui = {k:int(re.search(k+r':\s*(\d+) kB',with_ui)[1]) for k in
      ['MemTotal','MemAvailable','SwapTotal','Shmem','CmaTotal']}
require(ui['SwapTotal']==0,'UI swap')
bad = Path(sys.argv[2]).read_bytes()
require(b'\nORIOLE STOP checksum' in bad and b'ORIOLE MOUNTED' not in bad and
        b'ORIOLE HANDOFF' not in bad and b'ORIOLE VERIFIED' not in bad,'tamper')
print(json.dumps(dict(guest_mib=3072,samples=len(samples),with_ui_kib=ui,
    ui_used_mib=(ui['MemTotal']-ui['MemAvailable'])/1024,
    ui_including_reserved_mib=3072-ui['MemAvailable']/1024,
    max_sample_used_mib=max((r[0]-r[1])/1024 for r in samples),
    max_sample_including_reserved_mib=3072-min(r[1] for r in samples)/1024,
    tampered='STOP checksum before mount',shutdown_loop_busy='Could not detach loopback' in data),indent=2))
