"""Use mock shell services and the real GtkApplicationWindow exported by fixture.c."""
import os
from pathlib import Path
import subprocess as sp
import sys
if (not Path('/fixture/lab.sh').is_file() or not Path('/tmp/.X11-unix/X99').is_socket()
        or os.environ.get('HOME') != '/tmp/home'):
    sys.exit(2)
import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib
import threading
import time
sys.path.insert(0,'/fixture')
import navigate52 as nav

DBusGMainLoop(set_as_default=True)
main=GLib.MainLoop()
bus=dbus.SessionBus(private=True)
names=[dbus.service.BusName(name,bus) for name in ('org.gnome.ScreenSaver','org.gnome.Shell','sm.puri.OSK0')]
state=dict(locked=True,overview=False,keyboard=True)
hidden=threading.Event()


class Gate(dbus.service.Object):
    @dbus.service.method('org.gnome.ScreenSaver',in_signature='',out_signature='b')
    def GetActive(self):
        return state['locked']

    @dbus.service.method('org.freedesktop.DBus.Properties',in_signature='ss',out_signature='v')
    def Get(self,iface,name):
        if (iface,name)==('org.gnome.Shell','OverviewActive'):
            return dbus.Boolean(state['overview'])
        assert (iface,name)==('sm.puri.OSK0','Visible')
        return dbus.Boolean(state['keyboard'])

    @dbus.service.method('sm.puri.OSK0',in_signature='b',out_signature='')
    def SetVisible(self,value):
        assert not value and not state['locked']
        state['keyboard']=False
        hidden.set()


gates=[Gate(bus,path) for path in ('/org/gnome/ScreenSaver','/org/gnome/Shell','/sm/puri/OSK0')]
threading.Thread(target=main.run,daemon=True).start()
nav.APPS=('org.nura.Fixture',)
with sp.Popen(['/test'],env=dict(os.environ,NURA_BUS_FIXTURE='yes'),stdout=sp.PIPE) as app:
    assert app.stdout.readline()==b'READY\n'
    nav.navigate()
    assert not hidden.is_set()
    state.update(locked=False,overview=True)
    nav.navigate()
    assert not hidden.is_set()
    state.update(overview=False)
    nav.navigate()
    assert hidden.wait(3) and app.poll() is None
    nav.navigate()
    assert app.stdout.readline()==b'POP\n' and app.wait(timeout=2)==0
main.quit()
print('BACK52 org.gtk.Actions lock overview OSK navigation PASS')
