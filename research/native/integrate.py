"""Apply only to the private copy of the 036 userspace, never to the source."""
from pathlib import Path
import shutil
import subprocess

src = Path(__file__).resolve().parent
base = Path.home() / 'Apps/LinuxPhone/work/ni037n/final'
root = base / 'root'
if root.resolve() != root or not (base / 'inventory').is_file():
    raise SystemExit('bad worktree')
bin_dir = root / 'usr/local/bin'
units = root / 'etc/systemd/system'
schemas = root / 'usr/share/glib-2.0/schemas'
mask = units / 'power-profiles-daemon.service'
assert mask.readlink() == Path('/dev/null')
for item in [mask, root / 'usr/share/applications/org.nura.Monitor.desktop',
             root / 'usr/local/lib/nura/network36.py',
             *(bin_dir / f'nura-{n}' for n in ('monitor', 'hud', 'tasks'))]:
    assert item.parent.resolve().is_relative_to(root)
    item.unlink()
for name in ('notify', 'diagnostics'):
    dest = bin_dir / ('nura-' + name)
    shutil.copyfile(src / (name + '.py'), dest)
    dest.chmod(0o755)


def edit(file, old, new):
    text = file.read_text()
    assert text.count(old) == 1, (file, old)
    file.write_text(text.replace(old, new))


shell = bin_dir / 'nura-shell'
edit(shell, 'nice -n 12 /usr/local/bin/nura-tasks', '/usr/local/bin/nura-notify')
for old, new in [('sampler=$!', 'notifier=$!'), ('"$sampler"', '"$notifier"')]:
    edit(shell, old, new)
# Fallback only. Do not append the same style on every boot.
edit(shell, 'mkdir -p "$dir"; echo', 'mkdir -p "$dir"; grep -qF "box-shadow: none; text-shadow: none; transition: none;" "$dir/gtk.css" 2>/dev/null || echo')
session = bin_dir / 'nura-session'
edit(session, 'LANG=ru_RU.UTF-8 LANGUAGE=ru:en LC_ALL=ru_RU.UTF-8', 'LANG="${LANG:-ru_RU.UTF-8}"')
edit(shell, 'LANG LC_ALL LANGUAGE', 'LANG')
edit(schemas / '99_nura.gschema.override',
     "'org.nura.Monitor.desktop','firefox.desktop','nura-diagnostics.desktop'",
     "'org.gnome.SystemMonitor.desktop','firefox.desktop','org.gnome.Settings.desktop'")
drop = units / 'power-profiles-daemon.service.d'
drop.mkdir(exist_ok=True)
(drop / '90-native.conf').write_text('''[Service]
CapabilityBoundingSet=
ProtectKernelTunables=yes
ReadOnlyPaths=/sys
''')
edit(units / 'nura-desktop.target', 'Wants=systemd-oomd.service',
     'Wants=upower.service power-profiles-daemon.service systemd-oomd.service')
edit(root / 'etc/systemd/journald.conf.d/80-nura.conf', 'RuntimeMaxUse=48M',
     'RuntimeMaxUse=32M\nRuntimeMaxFileSize=4M\nRuntimeKeepFree=64M')

# Phoc's native default is user-overridable. No startup writes to dconf.
edit(shell, '    nice -n 10 gsettings set sm.puri.phoc.application:/sm/puri/phoc/application/firefox/ scale-to-fit true || :\n', '')
with (schemas / '99_nura.gschema.override').open('a') as f:
    f.write('\n[sm.puri.phoc]\nscale-to-fit=true\n')
edit(root / 'usr/share/applications/org.nura.Motion.desktop', 'Terminal=false', 'Terminal=false\nNoDisplay=true')
subprocess.run(['glib-compile-schemas', str(schemas)], check=True)
