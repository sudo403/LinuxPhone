"""NI-05.1 host IPv4 web lease. Standalone, no shell or project imports."""
import json
import os
from pathlib import Path
import re
import secrets
import select
import signal
import subprocess as sp
import sys
import time

NET = Path('/sys/class/net')
ENV = dict(PATH='/usr/bin', LC_ALL='C')
FW = ('/usr/bin/iptables', '-w', '2')
NAME = r'[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,14}'


def output(*args):
    return sp.check_output(args, env=ENV, text=True, timeout=4,
                           stdin=sp.DEVNULL, stderr=sp.DEVNULL).strip()


def ip(*args):
    return json.loads(output('/usr/bin/ip', '-4', '-j', *args))


def uplink(routes, rules):
    # A VPN, policy routing or multiple defaults need an explicit local policy.
    if [(r['priority'], r['table']) for r in rules] != [
            (0, 'local'), (32766, 'main'), (32767, 'default')]:
        return None
    if any(r.get('dst') in ('0.0.0.0/1', '128.0.0.0/1') for r in routes):
        return None
    defaults = [r for r in routes if r.get('dst') == 'default']
    if len(defaults) != 1 or 'nexthops' in defaults[0]:
        return None
    name = defaults[0].get('dev', '')
    return name if re.fullmatch(NAME, name) else None


def eligible(port, usb, idx):
    if not re.fullmatch(r'\d+-[\d.]+', port) or not re.fullmatch(NAME, usb):
        return None
    dev = NET / usb
    node = Path('/sys/bus/usb/devices') / port
    if not ((dev/'device').resolve().parent.samefile(node)
            and (dev/'device/driver').resolve().name == 'cdc_ncm'
            and int((dev/'ifindex').read_text()) == idx
            and (dev/'address').read_text().strip() == '02:77:03:00:00:01'
            and (dev/'operstate').read_text().strip() == 'up'
            and Path('/proc/sys/net/ipv4/ip_forward').read_text().strip() == '1'):
        return None
    addresses = ip('addr', 'show', 'dev', usb)[0]['addr_info']
    if [(a['local'], a['prefixlen']) for a in addresses] != [('10.77.0.1', 29)]:
        return None
    wan = uplink(ip('route', 'show', 'table', 'all'), ip('rule', 'show'))
    if not wan or wan == usb or not (NET/wan/'device').exists():
        return None
    nat = output('/usr/bin/nft', '-n', 'list', 'table', 'ip', 'nm-shared-'+usb)
    if '10.77.0.0/29 ip daddr != 10.77.0.0/29 masquerade' not in nat:
        return None
    # Avoid invoking a compatibility frontend that may create missing chains.
    if 'policy drop;' not in output('/usr/bin/nft', 'list', 'chain', 'ip', 'filter', 'FORWARD'):
        return None
    if '-P FORWARD DROP' not in output(*FW, '-S', 'FORWARD').splitlines():
        return None
    return wan


def rules(usb, wan, tag):
    # Append, never insert ahead of explicit DROP/REJECT or Docker policy.
    tail = ['-m', 'comment', '--comment', tag, '-j', 'ACCEPT']
    return [
        ['-i', wan, '-o', usb, '-d', '10.77.0.2/32', '-p', 'tcp', '-m', 'multiport',
         '--sports', '80,443', '-m', 'conntrack', '--ctstate', 'ESTABLISHED'] + tail,
        ['-i', usb, '-o', wan, '-s', '10.77.0.2/32', '-p', 'tcp', '-m', 'multiport',
         '--dports', '80,443', '-m', 'conntrack', '--ctstate', 'NEW,ESTABLISHED'] + tail]


FAILURES = (OSError, ValueError, KeyError, IndexError, sp.SubprocessError)


def cleanup(pair, tag):
    if not pair:
        return
    for attempt in range(3):
        for rule in reversed(pair):
            try:
                output(*FW, '-D', 'FORWARD', *rule)
            except FAILURES:
                pass
        try:
            if tag not in output(*FW, '-S', 'FORWARD'):
                return
        except FAILURES:
            pass
        time.sleep(.25)
    raise RuntimeError('verify FORWARD '+tag)


def supervise(port, reader, check=eligible):
    tag = 'nura51-' + secrets.token_hex(8)
    pair, target = [], None
    while_running = True

    def stop(*unused):
        nonlocal while_running
        while_running = False

    for sig in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, stop)
    try:
        while while_running:
            incoming = bool(select.select([reader], [], [], 2)[0])
            if incoming:
                raw = os.read(reader, 128)
                if not raw:
                    break
                match = re.fullmatch('('+NAME+r') ([1-9][0-9]{0,9})\n', raw.decode('ascii'))
                if not match and raw != b'-\n':
                    break
                target = (match[1], int(match[2])) if match else None
            try:
                wan = check(port, *target) if target else None
                wanted = rules(target[0], wan, tag) if wan else []
                if pair and pair == wanted and output(*FW, '-S', 'FORWARD').count(tag) != 2:
                    cleanup(pair, tag)
                    pair = []
                if wanted != pair:
                    cleanup(pair, tag)
                    pair = wanted
                    for rule in pair:
                        output(*FW, '-A', 'FORWARD', *rule)
                state = 'web' if pair else ('unchanged' if target else 'closed')
            except FAILURES:
                cleanup(pair, tag)
                pair, state = [], 'unavailable'
            if incoming:
                print(state, flush=True)
    finally:
        cleanup(pair, tag)


if __name__ == '__main__':
    if os.geteuid() != 0 or len(sys.argv) != 2:
        raise SystemExit(2)
    supervise(sys.argv[1], sys.stdin.fileno())
