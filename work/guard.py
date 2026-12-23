from pathlib import Path
import re,hashlib
d=Path('components/pmaports-oriole/device')
f=d/'device-google-oriole/kernel-cmdline.conf'
f.write_text('''# No deep suspend, experimental idle levels, link states or display hibernation.
cma=128M
pcie_aspm=off
# Preserve the existing translated display IOMMU configuration.
samsung_iommu.durchlass=0
''')
a=f.parent/'APKBUILD'
s=re.sub('[a-f0-9]{128}  kernel-cmdline.conf',hashlib.sha512(f.read_bytes()).hexdigest()+'  '+f.name,a.read_text())
s=s.replace('pkgrel=75','pkgrel=76')
for n in ['firmware-google-oriole-audio','oriole-audio','oriole-audio-android','oriole-plasma','plasma-mobile-back-gesture','oriole-sensors','firmware-google-oriole-sensors']:
 s=s.replace('\t'+n+'\n','')
s=s[:s.index('\t# Suspend,')]+'}\n\n'+s[s.index('sha512sums='):]
a.write_text(s)
for n in ['oriole-system','oriole-fde','oriole-gnss','oriole-fingerprint','oriole-modem','oriole-camera','oriole-audio']:
 a=d/n/'APKBUILD'
 s=a.read_text()
 if n=='oriole-system':
    s=re.sub('source=.*','source="oriole-system-1.9.0.tar.gz"',s)
    s=re.sub('pkgdesc=.*','pkgdesc="Google Pixel 6 local service subset"',s)
    s=s.replace('pkgrel=0','pkgrel=1').replace('python3 py3-cairo tuned iw e2fsprogs-extra','python3 iw')
    s=re.sub('[a-f0-9]{128}  oriole-system','@SHA512@  oriole-system',s)
 a.write_text('return 77 2>/dev/null || exit 77  # quarantined template\n'+s)
t=d.parent/'tools/install-into-pmaports.sh'
t.write_text('#!/bin/sh\necho "Disabled. Use python3 -m safe.prepare" >&2\nexit 77\n')
f=Path('components/oriole-system/Makefile')
s=f.read_text()
s=s[:s.index('install:\n')]+'''install:
	test -n "$(DESTDIR)"
	$(I644) config/10-oriole-keep-names.link $(DESTDIR)$(LIBDIR)/systemd/network/10-oriole-keep-names.link
	$(I644) config/oriole-video.js $(DESTDIR)$(LIBDIR)/firefox/defaults/pref/oriole-video.js
	$(I755) src/oriole-wifi-recovery $(DESTDIR)$(PROGDIR)/oriole-wifi-recovery
	$(I644) systemd/oriole-wifi-recovery.service $(DESTDIR)$(UNITDIR)/oriole-wifi-recovery.service
	$(I755) src/oriole-time $(DESTDIR)$(PROGDIR)/oriole-time
	$(I644) systemd/oriole-time.service $(DESTDIR)$(UNITDIR)/oriole-time.service
	$(I644) systemd/oriole-time.timer $(DESTDIR)$(UNITDIR)/oriole-time.timer

'''+s[s.index('check:\n'):]
f.write_text(s)
