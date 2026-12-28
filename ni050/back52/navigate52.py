#!/usr/bin/python3 -IB
"""Optional, session-local dispatcher. No foreground captions or accessible text."""
import re
import subprocess as sp
import sys
import xml.etree.ElementTree as ET

APPS=('org.gnome.Nautilus','org.gnome.Console','org.gnome.Settings','mobi.phosh.MobileSettings')
ACTION='nura-back52'


def current(bus, apps):
    import dbus
    active=[]
    for app in apps:
        if not bus.name_has_owner(app):
            continue
        owner=str(bus.get_name_owner(app))
        root='/'+app.replace('.','/')+'/window'
        group=bus.get_object(owner,root,introspect=False)
        try:
            raw=dbus.Interface(group,'org.freedesktop.DBus.Introspectable').Introspect(timeout=.20)
        except dbus.DBusException as exc:
            if exc.get_dbus_name() in ('org.freedesktop.DBus.Error.UnknownObject',
                                       'org.freedesktop.DBus.Error.UnknownMethod'):
                continue
            raise
        if len(raw)>32768:
            raise ValueError('introspection')
        paths=ET.fromstring(raw).findall('node')
        if len(paths)>24:
            raise ValueError('ambiguous')
        for node in paths:
            ident=node.get('name','')
            if not re.fullmatch('[1-9][0-9]{0,8}',ident):
                continue
            path=root+'/'+ident
            obj=bus.get_object(owner,path,introspect=False)
            actions=dbus.Interface(obj,'org.gtk.Actions')
            if ACTION not in actions.List(timeout=.20):
                continue
            state,kind,values=actions.Describe(ACTION,timeout=.20)
            if state and not kind and not values:
                active.append((app,owner,path))
    if len(active)>1:
        raise ValueError('multiple active windows')
    return active[0] if active else None


def dispatch(bus, apps):
    import dbus
    selected=current(bus,apps)
    if selected is None:
        return False
    if current(bus,apps)!=selected:
        raise ValueError('focus changed')
    app,owner,path=selected
    if str(bus.get_name_owner(app))!=owner:
        raise ValueError('new owner')
    obj=bus.get_object(owner,path,introspect=False)
    dbus.Interface(obj,'org.gtk.Actions').Activate(ACTION,dbus.Array([],signature='v'),
                                                 dbus.Dictionary({},signature='sv'),timeout=1)
    return True


def navigate():
    import dbus
    bus=dbus.SessionBus(private=True)
    for name,path,iface,op in [
        ('org.gnome.ScreenSaver','/org/gnome/ScreenSaver','org.gnome.ScreenSaver','GetActive'),
        ('org.gnome.Shell','/org/gnome/Shell','org.gnome.Shell','OverviewActive')]:
        owner=bus.get_name_owner(name)
        obj=bus.get_object(owner,path,introspect=False)
        flag=(dbus.Interface(obj,iface).GetActive(timeout=.20) if op=='GetActive' else
              dbus.Interface(obj,'org.freedesktop.DBus.Properties').Get(iface,op,timeout=.20))
        if not isinstance(flag,dbus.Boolean) or flag:
            return
    if not dispatch(bus,APPS):
        # NI-05.1 rechecks the lock before hiding the OSK or sending XF86Back.
        sp.run(['/usr/local/bin/nura-navigate'],stdin=sp.DEVNULL,stdout=sp.DEVNULL,
               stderr=sp.DEVNULL,timeout=3,check=True)


if __name__=='__main__':
    try:
        navigate()
    except Exception:
        sys.exit(1)
