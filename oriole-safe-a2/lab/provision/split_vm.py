from pathlib import Path
s=Path('vm-install').read_text()
a=s.split('if ! test -s')[0]
b=s[s.index('umount /target/run'):]
Path('guest/initrd/init').write_text(a+Path('vm-config').read_text()+b)
