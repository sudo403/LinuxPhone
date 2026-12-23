import secrets,subprocess,os
from pathlib import Path
os.umask(0o077)
p=Path('account.pin')
if not p.exists():
 with p.open('x') as f:f.write(''.join(secrets.choice('0123456789') for i in range(14))+'\n')
h=subprocess.check_output(['openssl','passwd','-6','-stdin'],input=p.read_bytes())
assert h.startswith(b'$6$')
Path('guest/initrd/credential').write_bytes(b'lab:'+h)
