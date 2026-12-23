from pathlib import Path
c=Path('components')
d=c/'oriole-android-parts'
(d/'data/dummy.pol').unlink()
(d/'.binary-allowlist').write_text('')
for p in (d/'manifest/packages').glob('*.json'):
 s=p.read_text()
 if 'dummy.pol' in s:p.write_text(''.join(l for l in s.splitlines(True) if 'dummy.pol' not in l))
disabled='#!/bin/sh\necho "No qualified Android security domain" >&2\nexit 77\n'
fp=c/'oriole-fingerprint'
gn=c/'oriole-gnss'
for p in [fp/'src/fp-storage',fp/'src/fp-env',gn/'src/gnss-oriole-start',gn/'src/gnss-oriole-chain']:
 p.write_text(disabled)
for repo in [fp,gn]:
 p=repo/'Makefile'
 s=p.read_text()
 s=s[:s.index('install:\n')]+'''install:
	@echo "Blocked: hardware security policy not qualified" >&2
	@exit 77

''' +s[s.index('check:\n'):]
 p.write_text(s)
 for unit in (repo/'systemd').glob('*.service'):
  unit.write_text('''[Unit]
Description=Isolated hardware service under qualification
RefuseManualStart=yes
[Service]
Type=oneshot
DynamicUser=yes
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectKernelLogs=yes
ProtectControlGroups=yes
PrivateDevices=yes
PrivateNetwork=yes
PrivateTmp=yes
CapabilityBoundingSet=
DevicePolicy=closed
RestrictNamespaces=yes
RestrictAddressFamilies=AF_UNIX
InaccessiblePaths=-/sys/fs/selinux -/sys/kernel/debug
ExecStart=/bin/false
''')
p=c/'oriole-system/Makefile'
s=p.read_text()
s=s[:s.index('check:\n')]+'''check:
	for f in src/oriole-sleep-hook src/oriole-haptics-calibration src/oriole-charging-mode-generator src/oriole-time; do sh -n $$f || exit 1; done
	python3 tests/test_oriole_suspend.py
	python3 tests/test_wifi_recovery.py
	python3 tests/test_boot_log.py
'''
p.write_text(''.join(l for l in s.splitlines(True) if not any(x in l for x in ['haptics-calibration','71-oriole-haptics','oriole-boot-log.service','src/oriole-boot-log ']) or 'for f in' in l))
p=c/'pmaports-oriole/device/device-google-oriole/APKBUILD'
p.write_text(''.join(l for l in p.read_text().splitlines(True) if l.strip() not in ('android-tools','oriole-gnss','oriole-gnss-android')))
