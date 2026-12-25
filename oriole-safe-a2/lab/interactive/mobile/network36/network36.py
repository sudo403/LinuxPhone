"""Read-only mobile NetworkManager telemetry. No secrets, scans or auto traffic tests."""
import concurrent.futures
import ipaddress
import json
import re
import subprocess
import time
from pathlib import Path

FIELDS = ('GENERAL.DEVICE,GENERAL.TYPE,GENERAL.STATE,IP4.ADDRESS,IP4.GATEWAY,IP4.DNS,'
          'IP6.ADDRESS,IP6.GATEWAY,IP6.DNS')
SYS = Path('/sys/class/net')
USB_MAC = '02:77:03:00:00:02'
URL = 'https://dl-cdn.alpinelinux.org/alpine/edge/main/aarch64/APKINDEX.tar.gz'
ENV = {'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'}


def command(args, timeout=3):
    try:
        p = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, timeout=timeout, env=ENV, text=True)
        return p.stdout[:32768] if p.returncode == 0 else ''
    except (OSError, subprocess.SubprocessError):
        return ''


def devices(text):
    """The whitelist deliberately excludes SSID, connection name, MAC and keys."""
    result = []
    for line in text.splitlines():
        k, sep, v = line.partition(':')
        if not sep:
            continue
        if k == 'GENERAL.DEVICE':
            if not re.fullmatch(r'[A-Za-z0-9_.-]{1,15}', v):
                result.append({})
                continue
            result.append({'name': v})
        if not result or 'name' not in result[-1]:
            continue
        base = k.split('[')[0]
        if base in FIELDS.split(','):
            result[-1].setdefault(base, []).append(v.strip())
    return [d for d in result if d.get('name') and d['name'] != 'lo']


def addresses(values, prefix=False):
    out = []
    for v in values:
        try:
            value = str(ipaddress.ip_interface(v)) if prefix else str(ipaddress.ip_address(v))
        except ValueError:
            continue
        if value not in out:
            out.append(value)
    return out[:4]


def number(path):
    try:
        return max(0, int(path.read_text().strip()))
    except (OSError, ValueError):
        return 0


def text(path):
    try:
        return path.read_text().strip()
    except (OSError, UnicodeError):
        return ''


def rate(old, new):
    if not old or old['name'] != new['name'] or old['index'] != new['index']:
        return None
    dt = new['mono'] - old['mono']
    if not 0 < dt < 30 or new['rx'] < old['rx'] or new['tx'] < old['tx']:
        return None
    return ((new['rx'] - old['rx']) / dt, (new['tx'] - old['tx']) / dt)


def snapshot():
    listing = devices(command(['nmcli', '-t', '--escape', 'no', '-f', FIELDS, 'device', 'show']))
    connected = [d for d in listing if d.get('GENERAL.STATE', [''])[0].split(' ')[0] == '100']
    try:
        defaults = json.loads(command(['ip', '-j', 'route', 'show', 'default']) or '[]')
    except (ValueError, TypeError):
        defaults = []
    primary = {r.get('dev') for r in defaults}
    dev = next((d for d in connected if d['name'] in primary), next(iter(connected), None))
    ncm = next((p for p in SYS.glob('*') if text(p / 'address') == USB_MAC), None)
    state = command(['nmcli', '-g', 'CONNECTIVITY', 'general']).strip()
    info = {'connected': bool(dev), 'ncm': 'нет интерфейса' if ncm is None else
            ('кабель подключён' if text(ncm / 'carrier') == '1' else 'нет несущей'),
            'internet': {'full': 'NM: доступ есть', 'limited': 'NM: ограничен', 'portal': 'NM: портал',
                         'none': 'NM: нет доступа', 'unknown': 'NM: не проверен'}.get(state, 'NM: недоступен'),
            'mono': time.monotonic()}
    if not dev:
        return info
    name = dev['name']
    path = SYS / name
    info.update(name=name, index=number(path / 'ifindex'), rx=number(path / 'statistics/rx_bytes'),
                tx=number(path / 'statistics/tx_bytes'), mtu=number(path / 'mtu'),
                kind={'ethernet': 'USB NCM' if ncm and ncm.name == name else 'Ethernet',
                      'wifi': 'Wi-Fi'}.get(dev.get('GENERAL.TYPE', [''])[0], 'другой'),
                ip=addresses(dev.get('IP4.ADDRESS', []) + dev.get('IP6.ADDRESS', []), True),
                gateway=addresses(dev.get('IP4.GATEWAY', []) + dev.get('IP6.GATEWAY', [])),
                dns=addresses(dev.get('IP4.DNS', []) + dev.get('IP6.DNS', [])))
    if info['kind'] == 'Wi-Fi':
        # Cached scan only, two whitelisted columns. No SSID/BSSID is requested.
        rows = command(['nmcli', '-t', '-f', 'IN-USE,SIGNAL', 'device', 'wifi', 'list',
                        'ifname', name, '--rescan', 'no'])
        signal = next((s for row in rows.splitlines() for mark, _, s in [row.partition(':')]
                       if mark == '*' and s.isdigit() and 0 <= int(s) <= 100), None)
        info['signal'] = signal
    return info


def internet_check():
    """User initiated only; no HTTP, insecure TLS or arbitrary command/URL option."""
    def ok(args, timeout):
        try:
            return subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL, env=ENV, timeout=timeout).returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False
    dns = ok(['getent', 'hosts', 'dl-cdn.alpinelinux.org'], 6)
    tls = ok(['curl', '--fail', '--silent', '--head', '--connect-timeout', '4', '--max-time', '8', URL], 10)
    # Date sanity is only a hint; it never replaces TLS verification or changes clock.
    clock = 2024 <= time.gmtime().tm_year <= 2100
    return 'DNS: %s · HTTPS/CA: %s\nЧасы: %s' % (
        'OK' if dns else 'ошибка', 'OK' if tls else 'ошибка',
        'грубая проверка пройдена' if clock else 'проверьте дату')


def page(stack, window, make_page, label, button):
    from gi.repository import GLib
    pane = make_page(stack, 'Сеть')
    pane.append(label('Сеть · RAM-сеанс'))
    status = label('Откройте вкладку для обновления')
    pane.append(status)
    rates = label()
    pane.append(rates)
    check = label('HTTPS проверяется по кнопке. TLS и CA не отключаются.')
    pane.append(check)
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix='nura-network')
    active = True
    busy = False
    previous = None

    def finish(future, probe):
        nonlocal busy, previous
        busy = False
        if not active:
            return False
        verify.set_sensitive(True)
        try:
            value = future.result()
        except Exception:
            status.set_text('Данные сети временно недоступны')
            return False
        if probe:
            check.set_text(value)
            return False
        if not value['connected']:
            status.set_text('Нет активного подключения\nUSB NCM: ' + value['ncm'] + '\n' + value['internet'])
            rates.set_text('')
            previous = None
            return False
        speed = rate(previous, value)
        previous = value
        status.set_text(value['name'] + ' · ' + value['kind'] + '\nIP: ' + (', '.join(value['ip']) or '—') +
                        '\nШлюз: ' + (', '.join(value['gateway']) or '—') + '\nDNS: ' +
                        (', '.join(value['dns']) or '—') + '\n' + value['internet'] +
                        '\nUSB NCM: ' + value['ncm'] + '\nMTU: ' + str(value['mtu']) +
                        (('\nСигнал Wi-Fi: ' + value['signal'] + '%') if value.get('signal') else ''))
        rates.set_text(('Приём %.1f · передача %.1f КиБ/с\n' % (speed[0]/1024, speed[1]/1024) if speed else
                        'Скорость: ожидание второго замера\n') +
                       'Получено %.2f · отправлено %.2f МиБ' % (value['rx']/1048576, value['tx']/1048576))
        return False

    def refresh(probe=False):
        nonlocal busy
        if not active or busy or (not probe and stack.get_visible_child_name() != 'Сеть'):
            return True
        busy = True
        verify.set_sensitive(False)
        task = pool.submit(internet_check if probe else snapshot)
        task.add_done_callback(lambda f: GLib.idle_add(finish, f, probe))
        return True

    verify = button(pane, 'Проверить DNS и HTTPS', lambda *_: refresh(True))
    def settings(*_):
        from gi.repository import Gio
        try:
            Gio.Subprocess.new(['gnome-control-center', 'network'], Gio.SubprocessFlags.NONE)
        except GLib.Error:
            check.set_text('Штатные настройки сети недоступны в этой сборке')
    button(pane, 'Настройки GNOME', settings)
    pane.append(label('Пароли вводятся в штатных настройках через экранную клавиатуру. '
                      'Nura Monitor не считывает SSID, пароли или ключи.'))
    timer = GLib.timeout_add_seconds(5, refresh)
    stack.connect('notify::visible-child', lambda *_: refresh())
    def close(*_):
        nonlocal active
        active = False
        GLib.source_remove(timer)
        pool.shutdown(wait=False, cancel_futures=True)
        return False
    window.connect('close-request', close)
