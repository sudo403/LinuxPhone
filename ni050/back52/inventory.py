"""Disposable display only. Read no window titles, URIs, accessible names or text."""
from pathlib import Path
import os
import sys
if not (Path('/fixture/lab.sh').is_file() and Path('/tmp/.X11-unix/X99').is_socket()
        and os.environ.get('HOME')=='/tmp/home' and os.environ.get('DISPLAY')==':99'):
    sys.exit(2)
import dbus
import json

apps={'files':'org.gnome.Nautilus','terminal':'org.gnome.Console','settings':'org.gnome.Settings',
      'mobile':'mobi.phosh.MobileSettings','firefox':'org.mozilla.firefox'}
pids=dict(zip(apps,map(int,sys.argv[1:]),strict=True))
bus=dbus.SessionBus()
rows={name:dict(process=Path('/proc',str(pid)).is_dir(),owner=False,
                frame=False,active=False,window=False,back=False,bridge=False)
      for name,pid in pids.items()}
for name,app in apps.items():
    if not bus.name_has_owner(app):
        continue
    rows[name]['owner']=True
    root='/'+app.replace('.','/')
    for path in (root+'/window/1',root+'/window/2'):
        try:
            api=dbus.Interface(bus.get_object(app,path,introspect=False),'org.gtk.Actions')
            names=api.List(timeout=2)
            rows[name]['window']=True
            rows[name]['back'] |= bool(set(names)&{'back','go-back','navigation.pop','slot.back'})
            rows[name]['bridge'] |= 'nura-back52' in names
        except dbus.DBusException:
            continue
address=dbus.Interface(bus.get_object('org.a11y.Bus','/org/a11y/bus'),'org.a11y.Bus').GetAddress(timeout=2)
acc=dbus.bus.BusConnection(str(address))


def roots(bus_id,path):
    return dbus.Interface(acc.get_object(bus_id,path,introspect=False),'org.a11y.atspi.Accessible')


registry=roots('org.a11y.atspi.Registry','/org/a11y/atspi/accessible/root')
daemon=dbus.Interface(acc.get_object('org.freedesktop.DBus','/org/freedesktop/DBus',
                                    introspect=False),'org.freedesktop.DBus')
for sender,path in registry.GetChildren(timeout=2):
    try:
        pid=daemon.GetConnectionUnixProcessID(sender,timeout=1)
        if pid not in pids.values():
            continue
        label=next(name for name in pids if pids[name]==pid)
        for app,win in roots(sender,path).GetChildren(timeout=2):
            obj=roots(app,win)
            if obj.GetRole(timeout=1) in (23,69):
                rows[label]['frame']=True
                rows[label]['active'] |= bool(int(obj.GetState(timeout=1)[0])&2)
    except dbus.DBusException:
        pass
print(json.dumps(rows,sort_keys=True))
