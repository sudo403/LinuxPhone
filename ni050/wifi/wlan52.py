"""Connectivity only. Never log arguments, D-Bus errors, SSIDs or SSH output."""
from dataclasses import dataclass
import json
import subprocess as sp
import sys

NM = 'org.freedesktop.NetworkManager'
BASE = '/org/freedesktop/NetworkManager'
ACTIVE = NM + '.Connection.Active'
SETTINGS = NM + '.Settings.Connection'
WIFI = '802-11-wireless'
SECURITY = WIFI + '-security'
FIELDS = frozenset(('controller', 'driver', 'interface', 'associated', 'dhcp', 'route',
                    'dns', 'https', 'tree', 'traffic', 'irq', 'ok', 'transport'))


@dataclass(frozen=True, repr=False)
class Selection:
    owner: str
    active: str
    path: str
    uuid: str
    ssid: bytes
    method: str
    pmf: int

    @property
    def title(self):
        # Quoting also distinguishes whitespace and literal backslashes.
        name = self.ssid.decode('utf-8')
        if not name.isprintable() or not name.strip():
            raise ValueError('SSID')
        return json.dumps(name, ensure_ascii=False)


def _connection():
    import dbus
    bus = dbus.SystemBus(private=True)
    owner = str(bus.get_name_owner(NM))

    def prop(path, iface, key):
        return dbus.Interface(bus.get_object(owner, path, introspect=False),
                              'org.freedesktop.DBus.Properties').Get(iface, key, timeout=3)
    active = str(prop(BASE, NM, 'PrimaryConnection'))
    if (active == '/' or prop(active, ACTIVE, 'Type') != WIFI or
            int(prop(active, ACTIVE, 'State')) != 2):
        raise ValueError('primary WLAN')
    path = str(prop(active, ACTIVE, 'Connection'))
    if not path.startswith(BASE + '/Settings/'):
        raise ValueError('profile')
    con = dbus.Interface(bus.get_object(owner, path, introspect=False), SETTINGS)
    cfg = con.GetSettings(timeout=4)
    radio, sec = cfg[WIFI], cfg[SECURITY]
    if (cfg['connection']['type'] != WIFI or
            radio.get('mode', 'infrastructure') != 'infrastructure' or
            sec['key-mgmt'] not in ('wpa-psk', 'sae') or
            (sec.get('proto') and 'rsn' not in sec['proto']) or
            not 1 <= len(radio['ssid']) <= 32):
        raise ValueError('unsupported')
    selection = Selection(owner, active, path, str(cfg['connection']['uuid']),
                          bytes(radio['ssid']), str(sec['key-mgmt']), int(sec.get('pmf', 0)))
    if not selection.title:
        raise ValueError('title')
    return selection, con


def pick():
    """Only explicit opt-in in the physical launcher. No credential access."""
    try:
        return _connection()[0]
    except Exception:
        return None


def _ssh(session, op, data=b''):
    peer = session.target()
    if peer != 'lab@10.77.0.2' or op not in ('present', 'import', 'probe'):
        raise ValueError('identity')
    return sp.run(['/usr/bin/ssh', '-T', *session.options(), peer,
                   '/usr/local/bin/nura-wlan52 ' + op],
                  input=data, stdout=sp.PIPE, stderr=sp.DEVNULL,
                  check=True, timeout=45 if op == 'probe' else 12).stdout


def _send(selection, session):
    # Called only in a short-lived helper after affirmative launcher consent.
    # Only one setting of the original active object is requested.
    if _ssh(session, 'present') != b'READY\n':
        return 'NO_ADAPTER'
    current, con = _connection()
    if current != selection:
        return 'CHANGED'
    secret = con.GetSecrets(SECURITY, timeout=25)[SECURITY]['psk']
    if pick() != selection:
        return 'CHANGED'
    message = json.dumps([selection.ssid.hex(), selection.method, selection.pmf,
                          str(secret)], ensure_ascii=True).encode()
    if _ssh(session, 'import', message) == b'ACCEPTED\n':
        return 'SAVED_RAM'
    return 'REFUSED'


def provision(selection, session):
    if selection is None:
        return {'profile': 'MANUAL'}
    try:
        # Verify the launcher's active session before creating a separate
        # interpreter. No PSK ever enters the launcher or a command line.
        if session.target() != 'lab@10.77.0.2':
            raise ValueError('target')
        data = dict(vars(selection), ssid=selection.ssid.hex())
        result = sp.run([sys.executable, '-IB', __file__],
                        input=json.dumps(data).encode(), stdout=sp.PIPE,
                        stderr=sp.DEVNULL, check=True, timeout=58)
        status = result.stdout.decode().strip()
        if status in ('SAVED_RAM', 'NO_ADAPTER', 'CHANGED', 'REFUSED', 'UNAVAILABLE'):
            return {'profile': status}
    except Exception:
        pass
    return {'profile': 'UNAVAILABLE'}


def probe(session):
    try:
        row = json.loads(_ssh(session, 'probe'))
        if set(row) == FIELDS and all(type(x) is bool for x in row.values()):
            row['ok'] = all(row.values())
            return row
    except Exception:
        pass
    return dict.fromkeys(FIELDS, False)


if __name__ == '__main__':
    import ctypes
    from pathlib import Path
    import resource
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    if ctypes.CDLL(None).prctl(4, 0, 0, 0, 0):  # PR_SET_DUMPABLE
        sys.exit(2)
    try:
        here = Path(__file__).resolve().parent
        if here.name == 'host03':
            root = here.parents[2]
        elif here.name == 'wifi' and here.parent.name == 'ni050':
            root = here.parents[1]/'oriole-safe-a2'
        else:
            raise ValueError('not installed')
        if not (root/'lab/interactive/host03/session.py').is_file():
            raise ValueError('session')
        sys.path.insert(0, str(root))
        from lab.interactive.host03 import session
        args = json.loads(sys.stdin.buffer.read(2048))
        args['ssid'] = bytes.fromhex(args['ssid'])
        print(_send(Selection(**args), session))
    except Exception:
        print('UNAVAILABLE')
