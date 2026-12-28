"""NI-03 uplink and file transfer. Never invokes ADB or Fastboot."""
import ipaddress
import fcntl
import stat
import json
import os
from pathlib import Path
import re
import secrets
import select
import shutil
import subprocess as sp
import threading
import time
import uuid

from lab.interactive.report import parse_events
from safe.installer import require, Stop

NM = 'org.freedesktop.NetworkManager'
USB = Path('/sys/bus/usb/devices')
NET = Path('/sys/class/net')
ROOT = Path('/run/user') / str(os.getuid()) / 'nura-ni03'
MAC = '02:77:03:00:00:01'
GATE = '10.77.0.1'
ADDR = '10.77.0.2'
REMOTE = 'lab@' + ADDR
PUBLIC = r'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI[A-Za-z0-9+/]{43}'
ENV = dict(PATH='/usr/bin', LC_ALL='C')


def interface(port):
    # No global scan for a matching vendor or Ethernet adapter. Require ancestry,
    # MAC, cdc_ncm and both gadget strings on the specific pre-flight port.
    require(re.fullmatch(r'\d+-[\d.]+', port), 'порт')
    node = USB / port
    try:
        attrs = tuple((node / x).read_text().strip() for x in (
            'idVendor', 'idProduct', 'manufacturer', 'product'))
        if attrs != ('1d6b', '0104', 'Oriole Linux lab', 'RAM status only'):
            return None
        choices = []
        for child in node.glob('*/net/*'):
            name = child.name
            dev = NET / name
            if ((dev / 'address').read_text().strip() == MAC and
                    (dev / 'device' / 'driver').resolve().name == 'cdc_ncm' and
                    child.samefile(dev) and (dev / 'device').resolve().parent.samefile(node)):
                require(re.fullmatch('[a-zA-Z0-9_.-]{1,15}', name), 'имя NCM')
                choices.append((name, int((dev / 'ifindex').read_text())))
        require(len(choices) <= 1, 'неоднозначный NCM')
        return choices[0] if choices else None
    except OSError:
        return None


def routes(*args):
    return json.loads(sp.check_output(['/usr/bin/ip', '-4', '-j', 'route', *args],
                                      timeout=3, env=ENV, stdin=sp.DEVNULL))


def conflict(entries):
    subnet = ipaddress.ip_network(GATE + '/29', strict=False)
    return any(ipaddress.ip_network(r['dst'], strict=False).overlaps(subnet)
               for r in entries if r.get('dst') not in (None, 'default', '0.0.0.0/0'))


def ready(name):
    try:
        return any(r.get('dev') == name and r.get('prefsrc') == GATE
                   and 'gateway' not in r for r in routes('get', ADDR))
    except sp.SubprocessError:
        return False



def default_safe(name):
    """Read only: never repair/restore the laptop's routes from an old snapshot."""
    for family in ('-4', '-6'):
        entries = json.loads(sp.check_output(
            ['/usr/bin/ip', family, '-j', 'route', 'show', 'table', 'all', 'default'],
            timeout=3, env=ENV, stdin=sp.DEVNULL))
        if any(r.get('dev') == name or any(n.get('dev') == name for n in r.get('nexthops', []))
               for r in entries):
            return False
    return True


# The remote shell sends only a fixed probe. Never persist stderr, headers,
# DNS answers or proxy URLs. curl exit status travels in a separate record.
INDEX44 = """export LC_ALL=C
date_s=$(date +%s)
ca=0; test -s /etc/ssl/certs/ca-certificates.crt && ca=1
usb_route() {
 ip -4 route get 1.1.1.1 | grep -Eq 'via 10[.]77[.]0[.]1 dev [^ ]+ .*src 10[.]77[.]0[.]2( |$)'
}
route=0; usb_route && route=1
echo "SYS44 $date_s $ca $route"
curl -q -4 --noproxy '*' --silent --show-error --fail --range 0-0 --output /dev/null \
 --connect-timeout 4 --max-time 8 --write-out '\\nWEB44 %{http_code} %{ssl_verify_result} %{time_namelookup} %{time_connect} %{time_appconnect} %{size_download}\\n' \
 https://dl-cdn.alpinelinux.org/alpine/edge/main/aarch64/APKINDEX.tar.gz 2>&1
echo "RC44 $?"
usb_route && echo USB52
"""


def web44(data, ssh):
    detail=dict(ssh=ssh, curl=None, nat='unverified')
    if ssh:
        return dict(detail,error='SSH transport')
    data=data[:4096].decode('ascii','replace')
    system=re.search(r'^SYS44 (\d{1,12}) ([01]) ([01])$',data,re.M)
    rc=re.search(r'^RC44 (\d{1,3})$',data,re.M)
    web=re.search(r'^WEB44 (\d{3}) (-?\d{1,8}) ([0-9]{1,3}\.\d+) ([0-9]{1,3}\.\d+) ([0-9]{1,3}\.\d+) (\d{1,12})$',data,re.M)
    if system:
        detail['usb_route']=system[3]=='1' and 'USB52' in data.splitlines()
        detail.update(clock_delta_s=int(system[1])-int(time.time()),ca_bundle=system[2]=='1',default_route=system[3]=='1')
    if rc:
        n=int(rc[1])
        detail.update(curl=n,error={0:'OK',6:'DNS',7:'TCP connect',22:'HTTP failure',28:'timeout',
            35:'TLS handshake',56:'receive',60:'certificate verification',77:'CA file',127:'curl missing'}.get(n,'curl failure'))
        for hint in ('certificate has expired','certificate is not yet valid','unable to get local issuer certificate',
                     'network is unreachable','connection refused','connection timed out','connection reset by peer'):
            if hint in data.lower():
                detail['message']=hint
                break
    if web:
        detail.update(http=int(web[1]),ssl_verify=int(web[2]),lookup_s=float(web[3]),tcp_s=float(web[4]),
                      tls_s=float(web[5]),received=int(web[6]))
        if detail['tcp_s']>0:
            detail['nat']='outbound TCP observed; translation not measured'
    detail['ok']=bool(system and web and detail['curl']==0 and detail['http'] in (200,206)
                      and detail['ssl_verify']==0 and detail['tls_s']>0 and detail['received']>0)
    if not detail['ok'] and detail['curl'] in (None,0):
        detail['error']='missing metrics or unexpected response'
    return detail


def internet_probe(cancel, port, dev, record=None):
    results = []
    detail={}
    for step, cmd in [('DNS', 'timeout 6 getent hosts dl-cdn.alpinelinux.org >/dev/null'),
                      ('HTTPS APK', INDEX44)]:
        if cancel.is_set() or interface(port) != dev:
            break
        try:
            r=sp.run(['/usr/bin/ssh', *options(), REMOTE, cmd],
                     stdin=sp.DEVNULL, stdout=sp.PIPE if cmd==INDEX44 else sp.DEVNULL,
                     stderr=sp.DEVNULL, timeout=12, env=ENV)
            if cmd==INDEX44:
                detail.update(web44(r.stdout,r.returncode))
                ok=detail.get('ok',False)
            else:
                detail['dns_rc']=r.returncode
                ok=r.returncode==0
        except (sp.TimeoutExpired, OSError) as exc:
            detail[step+'_transport']=type(exc).__name__
            ok=False
        results.append((step,ok))
    if record:
        record(detail)
    return tuple(results)



def settings(name):
    import dbus as d
    return d.Dictionary({
        'connection': {'id': 'nura-ni03', 'type': '802-3-ethernet', 'interface-name': name,
                       'uuid': str(uuid.uuid4()), 'autoconnect': False},
        '802-3-ethernet': {'mac-address': d.ByteArray(bytes.fromhex(MAC.replace(':', ''))),
                           'assigned-mac-address': 'preserve', 'mtu': d.UInt32(1500)},
        'ipv4': {'method': 'shared', 'never-default': True,
                 'address-data': d.Array([{'address': GATE, 'prefix': d.UInt32(29)}],
                                         signature='a{sv}'),
                 'shared-dhcp-range': '10.77.0.3,10.77.0.6'},
        'ipv6': {'method': 'disabled', 'never-default': True}}, signature='sa{sv}')


def activate(bus, port, dev):
    import dbus as d
    mgr = d.Interface(bus.get_object(NM, '/org/freedesktop/NetworkManager'), NM)
    path = mgr.GetDeviceByIpIface(dev[0], timeout=3)
    obj = bus.get_object(NM, path)
    props = d.Interface(obj, 'org.freedesktop.DBus.Properties')
    require(props.Get(NM + '.Device', 'Managed', timeout=3), 'NCM не управляется NM')
    require(str(props.Get(NM + '.Device.Wired', 'PermHwAddress', timeout=3)).lower() == MAC,
            'другой постоянный MAC NCM')
    require(not conflict(routes('show', 'table', 'all')), 'конфликт маршрутов 10.77.0.0/29')
    require(interface(port) == dev, 'смена NCM')
    # One activation per enumerated device. The private system bus connection is
    # the lease, so even SIGKILL cannot leave the shared profile active.
    # The legacy D-Bus cloned-mac-address is ay, not the string used by nmcli.
    requested = settings(dev[0])
    profile, active, _ = mgr.AddAndActivateConnection2(requested, path, '/',
                                  {'persist': 'volatile', 'bind-activation': 'dbus-client'},
                                  timeout=15)
    saved = d.Interface(bus.get_object(NM, profile), NM + '.Settings.Connection').GetSettings(timeout=3)
    check_profile(saved, requested)
    require(interface(port) == dev, 'смена NCM')
    return active


def check_profile(saved, requested):
    con = saved['connection']
    ip = saved['ipv4']
    require(con['uuid'] == requested['connection']['uuid'] and
            con['interface-name'] == requested['connection']['interface-name'] and
            not con.get('autoconnect', True) and ip['method'] == 'shared' and
            ip['never-default'] and saved['ipv6']['method'] == 'disabled' and
            [(a['address'], int(a['prefix'])) for a in ip['address-data']] == [(GATE, 29)],
            'NetworkManager вернул другой профиль вместо shared')


def host_key(events):
    # Take a snapshot without waiting for monitor's exclusive lock. The last
    # incomplete record is intentionally ignored. Never trust ssh-keyscan.
    with events.open('rb') as stream:
        ring = parse_events(stream)[1].decode(errors='replace')
    keys = set(re.findall(r'(?m)^\d+,\d+,\d+,[-c];NURA_HOSTKEY (' + PUBLIC + r')$', ring))
    require(len(keys) < 2, 'несколько ключей SSH в одном сеансе')
    return next(iter(keys), None)


def options():
    return ['-F', '/dev/null', '-i', str(ROOT / 'id'), '-o', 'IdentityAgent=none',
            '-o', 'IdentitiesOnly=yes', '-o', 'GlobalKnownHostsFile=/dev/null',
            '-o', 'UserKnownHostsFile=' + str(ROOT / 'hosts'),
            '-o', 'StrictHostKeyChecking=yes', '-o', 'UpdateHostKeys=no',
            '-o', 'HostKeyAlgorithms=ssh-ed25519', '-o', 'BindAddress=' + GATE,
            '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=4', '-o', 'ServerAliveInterval=10',
            '-o', 'ServerAliveCountMax=2']


def target():
    require((ROOT / 'online').is_file(), 'сеанс SSH пока недоступен')
    port = (ROOT / 'port').read_text().strip()
    dev = interface(port)
    require(dev and ready(dev[0]) and interface(port) == dev, 'нет маршрута через этот NCM')
    return REMOTE


def transfer(op, path):
    require(re.fullmatch(r'[A-Za-z0-9._/+\-]+', str(path)) and
            '..' not in path.parts and path.name not in ('', '.', '..'), 'недопустимое имя')
    remote = target() + ':'
    if op == 'push':
        require(path.is_file() and not path.is_symlink(), 'нужен обычный файл')
        pair = [str(path.resolve()), remote + './' + path.name]
    else:
        out = Path.cwd() / path.name
        require(not out.exists() and not out.is_symlink(), 'файл уже существует')
        pair = [remote + str(path), str(out)]
    sp.run(['/usr/bin/scp', *options(), '--', *pair], check=True)


def speed():
    peer = target()
    with sp.Popen(['/usr/bin/ssh', *options(), peer,
                   'timeout 12 iperf3 -1 -s -B ' + ADDR], stdin=sp.DEVNULL) as server:
        # Optional, short and rate limited. Never run an automatic load test.
        for _ in range(8):
            if server.poll() is not None:
                break
            time.sleep(.4)
            target()
            result = sp.run(['/usr/bin/iperf3', '-c', ADDR, '-B', GATE, '-b', '10M',
                             '-t', '2', '--connect-timeout', '500'], timeout=6)
            if result.returncode == 0:
                return
        raise RuntimeError('iperf3 недоступен')


def write(path, data):
    with path.open('x') as f:
        f.write(data)


class Session:
    def __init__(self, run, port, mode, image):
        self.run, self.port, self.mode, self.image = run, port, mode, image
        self.cancel = threading.Event()
        self.worker = None
        self.pin = self.public = ''
        self.owns = False
        self.runtime_fd = None
        self.sent = False
        self.bus = None
        self.bus_lock = threading.Lock()
        self.forward = None
        self.forward_attempted = False

    def record(self, text):
        print(text, flush=True)
        with (self.run / 'desktop.log').open('a') as f:
            print(time.strftime('%FT%T%z'),time.monotonic_ns(),text,file=f,flush=True)
            os.fsync(f.fileno())

    def claim_runtime(self):
        # Flock lives with the runner. A killed runner cannot keep the directory
        # locked. Never remove files from a previous version or another owner.
        try:
            ROOT.mkdir(mode=0o700)
            fresh=True
        except FileExistsError:
            fresh=False
        fd=os.open(ROOT,os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
        try:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            info=os.fstat(fd)
            require(os.path.samestat(info,ROOT.lstat()) and info.st_uid==os.getuid()
                    and info.st_mode & 0o777==0o700,'небезопасный runtime')
            entries=list(ROOT.iterdir())
            for path in entries:
                item=path.lstat()
                require(path.name in ('.lease50','port','id','id.pub','hosts','online') and
                        stat.S_ISREG(item.st_mode) and item.st_uid==os.getuid() and item.st_nlink==1,
                        'неизвестный файл runtime')
            marker=ROOT/'.lease50'
            if fresh:
                marker.touch(mode=0o600,exist_ok=False)
            else:
                require(marker in entries and marker.stat().st_size==0,'неизвестный runtime')
                for path in entries:
                    if path!=marker:path.unlink()
        except BaseException:
            os.close(fd)
            raise
        self.runtime_fd=fd
        self.owns=True

    def prepare(self):
        if self.mode == 'diagnostics':
            return
        from lab.interactive.delivery import send
        self.send = send
        self.pin = str(100000 + secrets.randbelow(900000))
        if self.mode in ('power','offline','goff','probe','display','safe'):
            return
        import dbus
        require(shutil.which('dnsmasq', path='/usr/bin') and shutil.which('ssh', path='/usr/bin'),
                'нужны dnsmasq и openssh, доступен --desktop-offline')
        require(not conflict(routes('show', 'table', 'all')), 'занята 10.77.0.0/29, используйте --desktop-offline')
        require(ROOT.parent.stat().st_uid == os.getuid() and not ROOT.parent.stat().st_mode & 0o077,
                'небезопасный runtime')
        self.claim_runtime()
        write(ROOT / 'port', self.port)
        sp.run(['/usr/bin/ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-C', '',
                '-f', str(ROOT / 'id')], check=True, timeout=8, env=ENV)
        self.public = (ROOT / 'id.pub').read_text().strip()
        require(re.fullmatch(PUBLIC, self.public), 'формат ключа SSH')

    def start(self):
        if self.worker or self.mode == 'diagnostics':
            return
        # Avoid leaking a session credential into redirected console logs.
        with open('/dev/tty', 'w') as terminal:
            print('Временный PIN lab ·', self.pin, '· не записывайте экран ноутбука', file=terminal, flush=True)
        self.record("PROGRESS · ожидание приёмника NI-05.2")
        self.worker = threading.Thread(target=self.work, daemon=True)
        self.worker.start()

    def work(self):
        journal=None
        try:
            from lab.interactive.delivery import Journal
            journal=Journal(self.run,self.record)
            self.send(self.port, self.image, getattr(self,"wire39",self.mode), self.public, self.cancel, self.pin,journal)
            end=time.monotonic()+425
            while not self.cancel.is_set() and journal.poll()!='READY':
                status=getattr(journal.power,'status',-1) if self.mode=='power' and hasattr(journal,'power') else getattr(journal,'gpu_status',-1)
                if self.mode in ('power','probe','display') and status not in (-1,10):
                    self.sent=True
                    self.record(('Power · status ' if self.mode=='power' else 'Статус GPU ')+str(status)+' · ожидание причины возврата')
                    return
                if time.monotonic()>=end:raise RuntimeError('desktop deadline')
                self.cancel.wait(.2)
            if self.cancel.is_set():
                return
            self.sent = True
            self.record('READY · Phosh подтвердил запуск через ACM 00.')
            if self.public:
                self.network(journal)
            while not self.cancel.wait(.5):
                journal.poll()
        except Exception as e:
            if not self.cancel.is_set():
                # Never print potentially sensitive wire data from exceptions.
                if isinstance(e,RuntimeError) and str(e) in {'target stopped','ACM deadline','ACM disconnected','no verification progress','desktop deadline','diagnostic session changed','transfer stopped'}:
                    self.record('ERROR · '+str(e))
                self.record('ERROR · сбой ' + failure34(journal,self.sent) +
                            ' (' + type(e).__name__ + '). Журнал и контроль возврата продолжаются.')

    def close_lease(self, bus=None):
        # Cancel must close the actual private D-Bus connection even while a
        # bounded SSH/D-Bus call is still finishing on the worker thread.
        with self.bus_lock:
            if bus is not None and self.bus is not bus:
                return
            lease, self.bus = self.bus, None
        if lease is not None:
            lease.close()

    def web_lease(self, dev=None):
        """Send only a validated interface/index pair, or release it on NM loss."""
        if not (self.owns and self.public and getattr(self, 'direct', False)):
            return
        try:
            if dev and not self.forward_attempted:
                self.forward_attempted = True
                # Reuse launcher sudo -v. Never prompt from the ACM worker.
                # An isolated interpreter needs no access to a writable import path.
                src = Path(__file__).with_name('forward51.py').read_text()
                self.forward = sp.Popen(['/usr/bin/sudo', '-n', '/usr/bin/setpriv',
                    '--no-new-privs', '--bounding-set=-all,+net_admin',
                    '/usr/bin/python3', '-IB', '-c', src, self.port], env=ENV,
                    stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.DEVNULL, bufsize=0)
            proc = self.forward
            if proc is None:
                return
            message = f'{dev[0]} {dev[1]}\n' if dev else '-\n'
            proc.stdin.write(message.encode('ascii'))
            if not select.select([proc.stdout], [], [], 6)[0]:
                raise TimeoutError()
            status = proc.stdout.readline(64).strip().decode('ascii')
            if status not in ('web', 'unchanged', 'unavailable', 'closed'):
                raise OSError()
        except (OSError, ValueError, sp.SubprocessError):
            status = 'unavailable'
            if self.forward:
                self.forward.stdin.close()
        if dev:
            self.net39['forward_lease'] = status
        else:
            self.net39['forward_release'] = status
        self.record('NCM · ' + {
            'web':'пересылка TCP 80/443 разрешена для Nura',
            'unchanged':'автоматическое исключение FORWARD неприменимо',
            'closed':'временное исключение FORWARD снято',
            'unavailable':'проверьте sudo, iptables, NAT и FORWARD · SSH остаётся доступным'
        }[status])

    def network(self, journal):
        try:
            self._network(journal)
        finally:
            if self.forward:
                # EOF is also delivered after SIGKILL of the launcher.
                self.forward.stdin.close()
                try:
                    ok = self.forward.wait(timeout=15) == 0
                except sp.TimeoutExpired:
                    ok = False
                self.forward.stdout.close()
                self.net39['forward_cleanup'] = ok
                if not ok:
                    self.record('NCM · очистка не подтверждена, проверьте правила nura51- в FORWARD')

    def _network(self, journal):
        import dbus
        stage=getattr(self,'wire39',None)
        self.net39={}
        relink=None
        direct = bool(getattr(self, "direct", False))
        probed52=False
        seen = False
        events, = self.run.glob('*/events.jsonl')
        while not self.cancel.wait(.8):
            dev = interface(self.port)
            if not dev:
                if direct and not seen and not self.net39:
                    self.net39=dict(error='NCM / порт, MAC или cdc_ncm не подтверждены')
                    self.record(self.net39['error']+' · ожидание')
                continue
            if relink:
                require(dev==relink and not ready(dev[0]),'смена NCM при восстановлении')
            phase = 'NetworkManager / D-Bus'
            try:
                bus = dbus.SystemBus(private=True)
            except dbus.DBusException:
                self.net39=dict(error=phase)
                self.record('Нет системного D-Bus ноутбука · offline')
                if direct and not self.cancel.wait(3):
                    continue
                return
            with self.bus_lock:
                if self.cancel.is_set():
                    bus.close()
                    return
                self.bus = bus
            try:
                require(default_safe(dev[0]), 'NCM стал основным маршрутом')
                phase = 'NetworkManager / активация shared'
                owner = bus.get_name_owner(NM) if direct else None
                active = activate(bus, self.port, dev)
                package = None
                self.net39 = dict(interface=dev[0], ifindex=dev[1], profile='shared', reconnected=seen)
                seen = True
                phase = 'IPv4 / маршрут 10.77.0.2'
                self.record('NCM · ' + dev[0] + ' · ожидаю маршрут и ключ по ACM')
                connected = False
                next_probe = 0
                next_guard = 0
                previous = None
                start = time.monotonic()
                while not self.cancel.wait(1) and interface(self.port) == dev:
                    journal.poll()
                    # Uplink Wi-Fi may roam legitimately. Only reject a USB
                    # default, never overwrite unrelated routes or firewall.
                    if time.monotonic() >= next_guard:
                        require(default_safe(dev[0]), 'NCM стал основным маршрутом')
                        next_guard = time.monotonic() + 15
                    if (not connected or time.monotonic() >= next_probe) and not ready(dev[0]):
                        (ROOT / 'online').unlink(missing_ok=True)
                        if connected:
                            self.web_lease()
                            self.net39.update(route=False,dns=False,https=False,verified=False)
                            package=None
                            next_probe=0
                            connected=False
                            start=time.monotonic()
                        require(time.monotonic() < start + 30, 'нет NCM маршрута')
                        continue
                    if direct:
                        # A restarted NM can reuse the same object path.
                        if bus.get_name_owner(NM)!=owner:
                            raise RuntimeError('NM restarted')
                        props = dbus.Interface(bus.get_object(NM, active), 'org.freedesktop.DBus.Properties')
                        state = int(props.Get(NM + '.Connection.Active', 'State', timeout=3))
                        if state != 2:
                            require(not connected and state == 1 and time.monotonic() < start+30, 'NM shared не активен')
                            continue
                        self.net39.update(shared=True, route=True,
                            forwarding=Path('/proc/sys/net/ipv4/ip_forward').read_text().strip()=='1')
                        if not connected:phase = 'ACM / ключ SSH'
                    if not (ROOT / 'hosts').exists():
                        require(time.monotonic() < start + 120, 'нет SSH host key в kmsg')
                        key = host_key(events)
                        if not key:
                            continue
                        write(ROOT / 'hosts', ADDR + ' ' + key + '\n')
                    if self.cancel.is_set():
                        return
                    if not connected:
                        phase = 'SSH / NCM'
                        require(interface(self.port)==dev and ready(dev[0]), 'смена маршрута')
                        code = sp.run(['/usr/bin/ssh', *options(), REMOTE, 'true'],
                                      stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=sp.DEVNULL,
                                      timeout=8, env=ENV).returncode
                        if code:
                            require(time.monotonic() < start + 120, 'нет SSH')
                            continue
                        if self.cancel.is_set():
                            return
                        write(ROOT / 'online', '')
                        self.record('Проверен ключ Nura. Доступны ssh, push, pull.')
                        self.web_lease(dev)
                        connected = True
                    if time.monotonic() >= next_probe:
                        require(interface(self.port)==dev and ready(dev[0]),'смена маршрута')
                        def save_probe(detail):
                            nonlocal package
                            if direct:
                                from . import probe50, session
                                extra=probe50.diagnose(session,self.cancel,self.port,dev,detail,package)
                                package=extra.get('package') if extra.get('ok') else None
                                detail['extended']=extra
                                self.net39.update(verified=bool(extra.get('ok')))
                                self.record('NCM · ' + ' · '.join(label + (' OK' if success else ' нет')
                                    for label, success in [('USB/IP/SSH', detail.get('ssh') == 0),
                                        ('DNS', detail.get('dns_rc') == 0),
                                        ('HTTPS Alpine', detail.get('ok')),
                                        ('HTTPS kernel.org', extra.get('kernel_org', {}).get('ok')),
                                        ('apk (предыдущий результат)' if extra.get('package_cached') else 'репозиторий apk', (extra.get('package') or {}).get('ok'))]))
                            self.net39['probe']=detail
                            self.record('Проба сети через SSH · '+('маршрут USB' if detail.get('usb_route') else 'иной маршрут или неизвестен'))
                            self.record('NCM probe '+json.dumps(detail,sort_keys=True))
                        result = internet_probe(self.cancel, self.port, dev, save_probe)
                        if direct and not self.cancel.is_set():
                            from . import session, hardware52
                            hardware52.run(self,session,probed52)
                            probed52=True
                        if stage in ('netprobe','gpu'):
                            if self.cancel.is_set():
                                return
                            ok=result==(('DNS',True),('HTTPS APK',True))
                            if getattr(self,'direct',False):
                                if interface(self.port)!=dev:
                                    break
                                self.net39.update(dns=dict(result).get('DNS',False),https=dict(result).get('HTTPS APK',False))
                                phase = 'IPv4 / маршрут 10.77.0.2'
                            else:
                                self.net39=dict(dns=ok,https=ok,shared=True,recovered=bool(relink))
                                require(ok,'DNS/HTTPS STOP')
                            if not relink and not getattr(self,'direct',False):
                                self.record('NCM · TLS OK · закрытие временного профиля')
                                self.net39={}
                                self.close_lease(bus)
                                (ROOT/'online').unlink(missing_ok=True)
                                until=time.monotonic()+12
                                while ready(dev[0]):
                                    require(time.monotonic()<until,'маршрут не снят')
                                    if self.cancel.wait(.25):
                                        return
                                relink=dev
                                break
                            if relink and result != previous:
                                self.record('NCM · восстановление и повторный TLS OK')
                        if result != previous:
                            for step, ok in result:
                                self.record(step + (' · OK' if ok else ' · нет доступа; повтор через 60 с'))
                            previous = result
                        # No restart of Phosh/USB/SSH on loss of laptop uplink.
                        next_probe = time.monotonic() + 60
            except Exception as exc:
                if stage and not self.cancel.is_set():
                    failure = str(exc) if isinstance(exc, Stop) else type(exc).__name__
                    self.net39 = dict(error=phase, reason=failure)
                    self.record('USB-сеть недоступна · '+phase+' · '+failure+' · автономный стол и возврат доступны')
                    if direct:
                        # Never repair conflicts or relax identity checks. Release
                        # the private lease before waiting for another activation.
                        self.close_lease(bus)
                        (ROOT / 'online').unlink(missing_ok=True)
                        if interface(self.port)!=dev:
                            continue
                        retry=(isinstance(exc,dbus.DBusException) or
                               (isinstance(exc,RuntimeError) and str(exc)=='NM restarted') or
                               failure in ('NM shared не активен','нет NCM маршрута','NCM не управляется NM'))
                        if retry and not self.cancel.wait(3):
                            continue
                    return
                if not self.cancel.is_set():
                    self.record('NCM · ' + type(exc).__name__ + ' · профиль закрывается; offline и возврат доступны')
                    # A same-cable configuration failure is terminal for this
                    # network lease, not for ACM/Android return control.
                    if interface(self.port) == dev:
                        return
            finally:
                self.close_lease(bus)
                self.web_lease()
                (ROOT / 'online').unlink(missing_ok=True)
            if direct and not self.cancel.is_set():
                self.net39.update(disconnected=True,last_verified=self.net39.get("verified"),verified=False)
                self.record('NCM отключён · жду тот же порт, MAC и ключ сеанса')
                continue
            if stage and (not relink or self.net39 or self.cancel.is_set()):
                return

    def close(self):
        self.cancel.set()
        self.close_lease()
        if self.worker:
            self.worker.join(timeout=65 if getattr(self,'radio52',False) else 20)
        if getattr(self,'wire39',None) in ('netprobe','gpu'):
            closed=bool(self.worker and not self.worker.is_alive() and self.bus is None)
            write(self.run/'network39.json',json.dumps(dict(getattr(self,'net39',{}),closed=closed)))
        if self.owns:
            # Never delete keys still being read by a bounded worker. The
            # stopped lease already removed sharing; clean after worker exit.
            if self.worker and self.worker.is_alive():
                threading.Thread(target=self._cleanup, daemon=True).start()
            else:
                self._cleanup()

    def _cleanup(self):
        if self.worker and self.worker.is_alive():
            self.worker.join()
        if self.owns:
            shutil.rmtree(ROOT, ignore_errors=True)
            if self.runtime_fd is not None:
                os.close(self.runtime_fd)
                self.runtime_fd=None
            self.owns = False

def failure34(journal,sent):
    if getattr(journal,'mode',None)=='power':return 'Power Probe / CPUFreq'
    status=getattr(journal,'gpu_status',-1)
    stage=getattr(journal,'stage','')
    code=getattr(journal,'failure','')
    if status==77 or 'ThermalAdmission' in code:return 'защитный отказ допуска GPU / стабилизация'
    if stage=='Cooling' or 'Temp' in code:return 'температурная защита'
    if status>=128:return 'авария GPU-процесса'
    if status>0 or 'GpuStop' in code:return 'ошибка пробы GPU'
    if stage=='SHA256':return 'проверки SHA256'
    if stage in ('Loop','SquashFS','OverlayFS'):return 'монтирования'
    if stage in ('Compositor','Phosh'):return 'композитора'
    if sent:return 'USB-сети'
    if getattr(journal,'mounted',False) or stage in ('Systemd','Desktop'):return 'userspace'
    return 'доставки rootfs'
