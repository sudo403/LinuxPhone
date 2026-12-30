"""Prepare the locally provisioned system. All writes are confined to the unpacked tree."""
from pathlib import Path
import os, json, hashlib, subprocess as sp, shutil, fcntl
here=Path(__file__).resolve().parent
p=here.parents[4]
fd=os.open(p,os.O_RDONLY)
fcntl.flock(fd,fcntl.LOCK_SH|fcntl.LOCK_NB)
r=here.parents[2]/'user-build/clean61/root'
out=p/'outputs/oriole-interactive-06.0/userspace'
assert r.is_dir() and not r.is_symlink() and r.resolve()==r
os.chdir(r)
os.umask(0o022)

def put(path,text,mode=0o644):
    f=Path(path)
    assert f.resolve().is_relative_to(r) and not f.is_symlink()
    f.parent.mkdir(parents=True,exist_ok=True)
    f.write_text(text)
    f.chmod(mode)

def edit(path,old,new):
    f=Path(path)
    text=f.read_text()
    if new in text and old in new: return
    if old in text:
        assert text.count(old)==1, path
        put(path,text.replace(old,new),f.stat().st_mode&0o7777)
    elif new not in text:
        raise ValueError(path)

def link(path,dest='/dev/null'):
    f=Path(path)
    f.parent.mkdir(parents=True,exist_ok=True)
    if f.is_symlink() or f.is_file():
        f.unlink()
    f.symlink_to(dest)

for name in ['session','nura-shell','firstboot','nura-usb-access']:
    dest={'session':'bin/nura-session','firstboot':'sbin/nura-first-login',
          'nura-usb-access':'sbin/nura-usb-access','nura-shell':'bin/nura-shell'}[name]
    put('usr/local/'+dest, (here/name).read_text(),0o755)
# Phrog 0.53 sent an empty user to greetd in both VM profiles.
edit('etc/group','input:x:23:\n','input:x:23:greetd\n')
put('usr/local/bin/nura-greeter',(here/'nura-greeter').read_text(),0o755)
edit('etc/phrog/greetd-config.toml','/usr/libexec/phrog-greetd-session','/usr/local/bin/nura-greeter')
# NM r104 warns about this unsupported global default. Leave retry policy per profile.
wifi=Path('usr/lib/NetworkManager/conf.d/90-oriole-wifi.conf')
put(wifi,wifi.read_text().replace('connection.autoconnect-retries=0\n',''))
system='etc/systemd/system/'
for name in ('greetd.service','systemd-udev-trigger.service.d/80-nura.conf','systemd-udevd.service.d/80-nura.conf',
             'bluetooth.service.d/92-nura.conf','graphical.target.wants/nura-desktop.service',
             'sysinit.target.wants/nura-vmlog.service','multi-user.target.wants/nura-usb.service',
             'systemd-rfkill.service','systemd-rfkill.socket'):
    Path(system+name).unlink(missing_ok=True)
for unit in ('nura-desktop','nura-pin','nura-hardware','nura-watch','nura-usb','nura-fallback',
             'nura-vmlog','oriole-mark-boot-successful','oriole-test-boot','oriole-boot-log',
             'oriole-modem','oriole-modem-firmware','oriole-headset','oriole-call-audio',
             'oriole-fingerprint-storage','oriole-fingerprint-trusty','fprintd',
             'oriole-suspend','iio-sensor-proxy','alsa-restore','alsa-state'):
    link(system+unit+'.service')
for unit in ['oriole-cell-alert','oriole-ear','oriole-fingerprint-icon']:
    link('etc/systemd/user/'+unit+'.service')
link('etc/systemd/system-generators/oriole-charging-mode-generator')
link(system+'display-manager.service','/usr/lib/systemd/system/greetd.service')
put(system+'nura-first-login.service',(here/'nura-first-login.service').read_text())
put(system+'greetd.service.d/90-nura.conf','''[Unit]
Requires=nura-first-login.service
After=nura-first-login.service
''')
put('etc/nura-first-login','',0o600)
put('etc/modules-load.d/50-oriole.conf','''exynos_mailbox
gsa_aoc
gs101_drm
s2mpg11_thermal
pcie_gs101
bcmdhd4389
''')
# Avoid the donor's direct slot writes or an automatic flash from package triggers.
for f in ['etc/sudoers.d/80-lab','usr/sbin/oriole-kernel-update','usr/sbin/oriole-upgrade',
          'usr/bin/oriole-upgrade','usr/bin/oriole-kernel-update']:
    Path(f).unlink(missing_ok=True)
for f,line in [('etc/passwd','maint:x:980:980:Maintenance:/var/lib/maint:/bin/bash'),
               ('etc/group','maint:x:980:'),('etc/shadow','maint:!:19700:0:99999:7:::')]:
    lines=Path(f).read_text().splitlines()
    if line not in lines:
        assert not any(x.startswith('maint:') or (f!='etc/shadow' and x.split(':')[2]=='980') for x in lines)
        with open(f,'a') as stream: stream.write(line+'\n')
edit('etc/group','wheel:x:10:root\n','wheel:x:10:root,maint\n')
put('etc/tmpfiles.d/nura-maint.conf','d /var/lib/maint 0700 maint maint -\n')
put('etc/pam.d/base-auth',Path('usr/lib/pam.d/base-auth').read_text().replace(' nullok',''))
Path('home/lab').chmod(0o700)
edit('usr/share/wayland-sessions/phosh.desktop','Exec=phosh-session','Exec=/usr/local/bin/nura-session')
link('etc/systemd/user/mobi.phosh.Shell.target.wants/nura-edge.service','/usr/lib/systemd/user/nura-edge.service')
link('etc/systemd/user/mobi.phosh.Shell.target.wants/nura-graphical.target','/etc/systemd/user/nura-graphical.target')
edit('usr/share/glib-2.0/schemas/99_nura.gschema.override','idle-delay=0','idle-delay=120')
put('usr/share/glib-2.0/schemas/99_nura_auth.gschema.override',"""[org.gnome.desktop.screensaver:Phosh]
lock-enabled=true
lock-delay=0
""")
sp.run(['glib-compile-schemas','usr/share/glib-2.0/schemas'],check=True)
phoc=Path('etc/phosh/phoc.ini')
if Path('etc/phosh/phoc.ini.apk-new').exists():
    shutil.copyfile(phoc,'etc/phosh/60hz.ini')
    Path('etc/phosh/phoc.ini.apk-new').replace(phoc)
    shutil.copyfile(phoc,'etc/phosh/90hz.ini')
put('usr/lib/NetworkManager/system-connections/nura-net.nmconnection',
    (here/'nura-net.nmconnection').read_text(),0o600)
edit('etc/nura39.nft','  ip saddr 10.77.0.1','''  udp sport 67 udp dport 68 accept
  udp sport 547 udp dport 546 accept
  meta l4proto ipv6-icmp accept
  ether saddr 02:77:03:00:00:01 ip saddr 10.77.0.1''')
put('etc/udev/rules.d/61-oriole-lab.rules','SUBSYSTEM=="block", KERNEL=="sd*", ENV{UDISKS_IGNORE}="1"\n')
put('etc/modprobe.d/60-oriole.conf','blacklist cpif\nblacklist cpif_page\nblacklist shm_ipc\nblacklist boot_device_spi\n')
put('etc/systemd/journald.conf.d/80-nura.conf','[Journal]\nStorage=volatile\nRuntimeMaxUse=32M\nRuntimeMaxFileSize=4M\nRuntimeKeepFree=64M\nForwardToKMsg=no\n')
for unit in ['tuned','tuned-ppd']:
    link(system+'multi-user.target.wants/'+unit+'.service','/usr/lib/systemd/system/'+unit+'.service')
edit('etc/wireplumber/wireplumber.conf.d/92-nura.conf','a2dp_source ]','a2dp_source a2dp_sink hfp_ag hsp_ag ]')
edit('etc/wireplumber/wireplumber.conf.d/92-nura.conf','backend = "none"','backend = "native"')
# Make the DSP release gate stricter. The donor permits a low-gain fallback and
# releases the card on EXIT. No release before *both* factory status checks.
audio='usr/lib/oriole-audio/oriole-audio'
edit(audio,'trap release EXIT','trap - EXIT')
edit(audio,"echo \"oriole-audio: AoC audio and speaker DSP active",'''[ "$cal_note" = 'factory calibration applied' ] && cal_ok L && cal_ok R && tuning_ok || exit 1
release
echo "oriole-audio: AoC audio and speaker DSP active''')
put(system+'oriole-speaker-tuning.service.d/90-nura.conf','[Unit]\nConditionPathExists=/run/oriole-audio-ready\n')
profile='google-oriole-aoc.conf'
put('usr/share/alsa-card-profile/mixer/profile-sets/'+profile,
    Path('usr/share/pulseaudio/alsa-mixer/profile-sets/'+profile).read_text().replace('channel-map = left,right','channel-map = front-left,front-right'))
put('etc/udev/rules.d/95-nura-aoc.rules','''SUBSYSTEM=="sound", KERNEL=="card*", ATTR{id}=="googleaocsndcar", TEST!="/run/oriole-audio-ready", ENV{ACP_IGNORE}="1", ENV{SOUND_CLASS}="modem"
SUBSYSTEM=="sound", KERNEL=="card*", ATTR{id}=="googleaocsndcar", TEST=="/run/oriole-audio-ready", ENV{ACP_IGNORE}="", ENV{PULSE_IGNORE}="", ENV{SOUND_CLASS}="", ENV{ACP_PROFILE_SET}="google-oriole-aoc.conf"
''')
# Keep a device-free hardware service check possible even without a speaker.
for path in ['etc/NetworkManager/system-connections','var/lib/bluetooth']:
    Path(path).mkdir(exist_ok=True,parents=True)
    Path(path).chmod(0o700)
put('etc/systemd/system/oriole-audio.service.d/90-nura.conf','[Service]\nSuccessExitStatus=\n')
put('etc/systemd/system/oriole-sensors-prepare.service.d/90-nura.conf','[Unit]\nWants=oriole-audio.service\nAfter=oriole-audio.service\n')
for name in ('sshd','oriole-mark-boot-successful','nura-pin','oriole-fingerprint-storage','oriole-modem-firmware'):
    assert Path(system+name+'.service').readlink()==Path('/dev/null')
for path in ('etc/NetworkManager/system-connections','var/lib/bluetooth'):
    assert not list(Path(path).iterdir())
assert not list(Path('etc/ssh').glob('ssh_host_*key'))
assert not list(Path('home').rglob('authorized_keys'))
assert all(s.split(':')[1].startswith(('!', '*')) for s in Path('etc/shadow').read_text().splitlines() if s.split(':')[0] in ['root','maint','lab'])
for m in json.loads((out/'FIRMWARE_MANIFEST.json').read_text())['packages'].values():
    for file,h in m['files'].items():
        if hashlib.sha256(Path(file).read_bytes()).hexdigest()!=h:
            raise ValueError(file)
