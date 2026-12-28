"""Installed generation only. Not packaged into the RAM SSH receiver."""
import os
from pathlib import Path
import re
import stat

TARGET = Path('/etc/NetworkManager/system-connections')
BASE = '/org/freedesktop/NetworkManager/Settings/'
IFACE = 'org.freedesktop.NetworkManager.Settings.Connection'


def require(value):
    if not value:
        raise ValueError('protected profile store required')


def protected():
    require(os.geteuid() == 0 and TARGET.resolve(strict=True) == TARGET)
    state = TARGET.stat()
    require(stat.S_ISDIR(state.st_mode) and state.st_uid == 0 and state.st_mode & 0o077 == 0)
    dev = Path('/sys/dev/block') / f'{os.major(state.st_dev)}:{os.minor(state.st_dev)}'
    require((dev / 'dm/uuid').read_text().startswith('CRYPT-LUKS2-'))
    require((dev / 'dm/name').read_text().strip() == 'nura-data')
    return state.st_dev


def save_authorized(connection_path):
    # Call only after local administrative consent for this specific D-Bus object.
    from gi.repository import Gio, GLib
    require(re.fullmatch(re.escape(BASE)+r'[0-9]+', connection_path))
    dev = protected()
    proxy = Gio.DBusProxy.new_for_bus_sync(Gio.BusType.SYSTEM, Gio.DBusProxyFlags.NONE,
        None, 'org.freedesktop.NetworkManager', connection_path, IFACE, None)
    cfg, = proxy.call_sync('GetSettings', None, Gio.DBusCallFlags.NONE, 3000, None).unpack()
    props = cfg['connection']
    require(props['id'] == 'Nura WLAN' and props['interface-name'] == 'wlan0'
            and props['type'] == '802-11-wireless' and protected() == dev)
    require(Path(proxy.get_cached_property('Filename').unpack()).parent ==
            Path('/run/NetworkManager/system-connections'))
    owner = proxy.get_name_owner()
    require(owner)
    bus = proxy.get_connection()
    bus.call_sync(owner,connection_path,IFACE,'Save',None,None,Gio.DBusCallFlags.NONE,5000,None)
    filename, = bus.call_sync(owner,connection_path,'org.freedesktop.DBus.Properties','Get',
                              GLib.Variant('(ss)', (IFACE, 'Filename')),None,
                              Gio.DBusCallFlags.NONE,3000,None).unpack()
    path = Path(filename)
    require(path.parent == TARGET and path.resolve(strict=True)==path)
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o600
            and info.st_uid == 0 and info.st_dev == dev and protected() == dev)
