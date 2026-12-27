"""Prepare a disposable copy of the pinned Native root."""
import shutil
import sys
from pathlib import Path

root=Path(sys.argv[1])
src=Path(__file__).resolve().parent
assert root.resolve()==Path.home()/'Apps/LinuxPhone/work/ni044/final/root'
units=root/'etc/systemd/system'
lib=root/'usr/local/lib/ni039'
lib.mkdir()
def edit(path,old,new):
    content=path.read_text()
    assert content.count(old)==1,(path,old)
    path.write_text(content.replace(old,new))

shutil.copyfile(src.parents[3]/'research/ni038/capture.py',lib/'capture.py')
edit(lib/'capture.py','from topology import CPU',"CPU = {'little':0,'mid':4,'big':6}")
shutil.copyfile(src/'collect.py',lib/'collect.py')
shutil.copyfile(src/'filter.nft',root/'etc/nura39.nft')
for service in ('collect','filter'):
    shutil.copyfile(src/(service+'.service'),units/('ni039-'+service+'.service'))
for target in ['nura-probe.target','nura-desktop.target']:
    edit(units/target,'[Unit]','[Unit]\nWants=ni039-collect.service')
for name in ['NetworkManager.service','nura-usb.service']:
    drop=units/(name+'.d')
    drop.mkdir(exist_ok=True)
    (drop/'39-filter.conf').write_text('[Unit]\nRequires=ni039-filter.service\nAfter=ni039-filter.service\n')
# Refuse a software renderer after an admitted native GPU launch.
session=root/'usr/local/bin/nura-session'
edit(session,'if [[ -z ${WLR_RENDERER:-} ]]; then',
     'if [[ $mode == gpu || $mode == goff ]];then\n [[ ${WLR_RENDERER:-} == gles2 ]] || { echo 78 >"$ux/status"; exec sleep infinity; }\nfi\nif [[ -z ${WLR_RENDERER:-} ]]; then')
diag=root/'usr/local/bin/nura-diagnostic'
edit(diag,'rc=0','rc=0\nif [[ $mode == probe && -e trial39 && $(<trial39) == devfreq ]];then mode=devfreq;fi')
edit(root/'usr/local/bin/nura-return',"    subprocess.run(['systemctl','reboot'],check=True)", """    # Only Supervisor may commit an attended return.
    import os,time
    with open('/run/nura/ux/return39.tmp','x') as f:
        print(time.monotonic_ns()//1000,file=f)
    os.rename('/run/nura/ux/return39.tmp','/run/nura/ux/return39')
    d.set_sensitive(False)
    d.format_secondary_text("Штатный возврат в Android…")
    while True:
        while Gtk.events_pending():
            Gtk.main_iteration()
        time.sleep(.1)""")

# Use the packaged session manager for presence and idle resume. Only add
# SettingsDaemon.Power to the two components the old shell started directly.
def put(path,data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x') as f:
        f.write(data)
put(root/'etc/systemd/user/gnome-session@phosh.target.d/session.conf',
    '[Unit]\nRequires=mobi.phosh.Shell.target\nWants=mobi.phosh.OSK.target org.gnome.SettingsDaemon.Power.target\n')
put(root/'etc/systemd/logind.conf.d/95-phosh-key.conf',
    '[Login]\nHandlePowerKey=ignore\nHandlePowerKeyLongPress=ignore\n')
# Keep the existing kernel and systemd suspend blocks. Do not request suspend
# through the settings daemon, including on loss of external power.
put(root/'usr/share/glib-2.0/schemas/99_ni044.gschema.override',"""[org.gnome.settings-daemon.plugins.power]
sleep-inactive-ac-type='nothing'
sleep-inactive-battery-type='nothing'
power-button-action='nothing'
ambient-enabled=false

[org.gnome.desktop.screensaver]
lock-enabled=true
lock-delay=uint32 0

[mobi.phosh.shell.lockscreen]
require-unlock=true
""")
import subprocess
subprocess.run(['glib-compile-schemas','--strict',str(root/'usr/share/glib-2.0/schemas')],check=True)
edit(session,' export GDK_DISABLE=vulkan GSK_RENDERER=cairo VK_LOADER_DRIVERS_DISABLE=',
             ' export GDK_DISABLE=vulkan VK_LOADER_DRIVERS_DISABLE=')
shell=root/'usr/local/bin/nura-shell'
text=shell.read_text()
a=text.index('if [[ $(cat /run/nura/mode) != offline')
b=text.index('echo 6 >',a)
text=text[:a]+'''# Do not export compositor-private Mesa or a software override to native clients.
vars=(WAYLAND_DISPLAY XDG_CURRENT_DESKTOP XDG_SESSION_TYPE XDG_SESSION_DESKTOP GDK_BACKEND LANG MOZ_ENABLE_WAYLAND)
if [[ $(cat /run/nura/mode) == gpu || $(cat /run/nura/mode) == goff ]]; then
 unset GSK_RENDERER LIBGL_ALWAYS_SOFTWARE
 systemctl --user unset-environment GSK_RENDERER LIBGL_ALWAYS_SOFTWARE
 vars+=(GDK_DISABLE VK_LOADER_DRIVERS_DISABLE)
else
 export GDK_DISABLE=vulkan GSK_RENDERER=cairo LIBGL_ALWAYS_SOFTWARE=1
 vars+=(GDK_DISABLE GSK_RENDERER LIBGL_ALWAYS_SOFTWARE)
fi
dbus-update-activation-environment --systemd "${vars[@]}"
'''+text[b:]
a=text.index('squeekboard &')
b=text.index('    if gdbus call',a)
text=text[:a]+'''gnome-session --session=phosh &
manager=$!
trap 'kill "$manager" "$notifier" 2>/dev/null || :' EXIT
for i in {1..120}; do
    kill -0 "$manager"
    if ! systemctl --user is-active --quiet mobi.phosh.OSK.service; then sleep 1; continue; fi
'''+text[b:]
text=text.replace('wait -n "$shell" "$kbd"','wait "$manager"')
shell.write_text(text)

# Limit the one-shot observation to named GTK4 GUI entry points. Do not
# change global library resolution, compositor, login services or Firefox.
import re
for name,exe in [('org.gnome.Settings','gnome-control-center'),
                 ('mobi.phosh.MobileSettings','phosh-mobile-settings'),
                 ('org.gnome.Nautilus','nautilus'),('org.gnome.Loupe','loupe'),
                 ('org.gnome.SystemMonitor','gnome-system-monitor')]:
    for path in (root/'usr/share/applications'/(name+'.desktop'),
                 root/'usr/share/dbus-1/services'/(name+'.service')):
        data,n=re.subn(r'^Exec=(?:/usr/bin/)?'+re.escape(exe)+r'(?= |$)',
                       'Exec=/usr/bin/env LD_PRELOAD=/usr/lib/ni44-app.so /usr/bin/'+exe,
                       path.read_text(),flags=re.M)
        assert n, path
        path.write_text(data)
