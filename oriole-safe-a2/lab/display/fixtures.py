"""Compile link-time substitutes for test VMs only. pack.py never includes them."""
from lab.display.userspace import src,build
from pathlib import Path
import os,subprocess as sp
x,t=[Path(os.environ[k]) for k in ('X','T')]
for name,files in [('fault',['fault.c']),('exit',['screen.c','usb-exit.c']),('loop',['screen.c','dummy-host.c'])]:
    d=x/('test-'+name)
    d.mkdir()
    build(d,t/'vendor.cpio.lz4',[src/f for f in files])
    sp.run(['bash',src/'vm.sh','combine',t,d,'test-'+name],check=True)
