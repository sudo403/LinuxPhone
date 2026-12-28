#!/bin/bash
# Synthetic empty regular file, temporary secret over stdin, no mapper or device access.
set -euo pipefail
exec bwrap --unshare-all --new-session --die-with-parent --clearenv \
  --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib /lib64 --symlink usr/bin /bin \
  --dev /dev --proc /proc --tmpfs /run --tmpfs /tmp --setenv PATH /usr/bin python3 -B - <<'PY'
import os
from pathlib import Path
import secrets
import subprocess as sp
os.umask(0o077)
image=Path('/tmp/empty-volume')
with image.open('xb') as f:f.truncate(64*1024**2)
assert image.is_file() and not Path('/dev/mapper/control').exists()
key=secrets.token_bytes(64)
sp.run(['cryptsetup','luksFormat','--type','luks2','--batch-mode','--key-file','-',image],
       input=key,check=True,timeout=90)
sp.run(['cryptsetup','isLuks','--type','luks2',image],check=True,timeout=10)
sp.run(['cryptsetup','open','--type','luks2','--test-passphrase','--key-file','-',image],
       input=key,check=True,timeout=60)
print('PASS LUKS2 empty tmpfs fixture and test-passphrase, no mapping or user data')
PY
