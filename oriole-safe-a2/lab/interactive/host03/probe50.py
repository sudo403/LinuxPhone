"""Fixed allowlisted desktop diagnostics. No headers, endpoint addresses or raw stderr in reports."""
import json
import ipaddress
from pathlib import Path
import re
import subprocess as sp

ALPINE = 'https://dl-cdn.alpinelinux.org/alpine/edge/main'
INDEX = ALPINE + '/aarch64/APKINDEX.tar.gz'
SITE = 'https://www.kernel.org/'
FORMAT = r'\nWEB44 %{http_code} %{ssl_verify_result} %{time_namelookup} %{time_connect} %{time_appconnect} %{size_download}\n'
# Resolving the secondary host and measuring it independently is useful even
# when Alpine itself is down. Keep the ssh process under Session.close's bound.
SECOND = r"""export LC_ALL=C
timeout 3 getent hosts www.kernel.org >/dev/null
echo "DNS50 $?"
ip -6 route show default | grep -q . && echo V650 || :
ip -4 addr | grep -q 'inet 10[.]77[.]0[.]2/29 ' && echo IP50 || :
echo "PMTU50 $(cat /proc/sys/net/ipv4/ip_no_pmtu_disc)"
ip -o -4 addr show | awk '$4=="10.77.0.2/29"{print $2}' | while read -r nic; do
    echo "MTU50 $(cat "/sys/class/net/$nic/mtu")"
done
"""


TCP = """awk '$1=="Tcp:" {if (!found++) {for(i=2;i<=NF;i++) name[i]=$i}
 else {for(i=2;i<=NF;i++) if(name[i]=="RetransSegs") print "RTX50 " $i}}' /proc/net/snmp
"""


def second_probe(net):
    return SECOND + TCP + net.INDEX44.replace(INDEX,SITE) + TCP


# Only accept a fresh tmpfs database with the image's public Alpine keys.
# apk add must resolve tree from the single signed index and finish installing
# it and its dependencies before the **new** binary can be executed.
PACKAGE = r"""export LC_ALL=C
umask 077
[ "$(stat -f -c %T /tmp)" = tmpfs ] || { echo NOTRAM; exit 1; }
d=$(mktemp -d /tmp/nura-apk.XXXXXXXX) || exit 1
trap 'rm -rf -- "$d"' EXIT
trap 'exit 1' HUP INT TERM
timeout 12 apk --usermode --root "$d" --keys-dir /etc/apk/keys --initdb --arch aarch64 \
 --no-cache --no-scripts --repositories-file /dev/null -X https://dl-cdn.alpinelinux.org/alpine/edge/main add tree >/dev/null 2>&1
rc=$?
echo "APK50 $rc"
[ "$rc" = 0 ] || exit 1
"$d/usr/bin/tree" --version >/dev/null 2>&1
echo "TREE50 $?"
"""


def package_result(data,rc):
    if data==b'NOTRAM\n' and rc==1:
        return dict(ok=False,error='tmpfs required')
    match=re.fullmatch(rb'APK50 ([0-9]{1,3})\n(?:TREE50 ([0-9]{1,3})\n)?',data)
    if not match:
        return dict(ok=False,error='missing package evidence')
    apk=int(match[1])
    tree=int(match[2]) if match[2] else None
    return dict(apk_rc=apk,tree_rc=tree,ok=rc==apk==tree==0)


def counters(name):
    # Forward counters are system-wide, hence indicative only. Read only
    # the project interface's counters. No packet capture or DNS answers.
    result={}
    for key in ('mtu','carrier','statistics/rx_packets','statistics/tx_packets',
                'statistics/rx_dropped','statistics/tx_dropped'):
        try:result[key.split('/')[-1]]=int((Path('/sys/class/net')/name/key).read_text())
        except (ValueError,OSError):pass
    try:
        keys,values=Path('/proc/net/snmp').read_text().splitlines()[:2]
        if keys.startswith('Ip:') and values.startswith('Ip:'):
            for key,value in zip(keys.split(),values.split()):
                if key in ('ForwDatagrams','OutNoRoutes','InDiscards'):
                    result[key]=int(value)
    except (ValueError,OSError):pass
    return result


def run(cmd,env,timeout):
    try:
        r=sp.run(cmd,stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.DEVNULL,timeout=timeout,env=env)
        return r.stdout[:4096],r.returncode
    except (OSError,sp.TimeoutExpired):
        return b'',-1


def laptop(net):
    metrics,rc=run(['/usr/bin/curl','-q','-4','--noproxy','*','--silent','--fail',
        '--range','0-0','--output','/dev/null','--connect-timeout','4','--max-time','8',
        '--write-out',FORMAT,INDEX],net.ENV,10)
    values=net.web44(metrics+b'RC44 '+str(rc).encode()+b'\n',0)
    report={key:values[key] for key in ('curl','http','lookup_s','tcp_s','tls_s','received','ssl_verify') if key in values}
    report['ok']=bool(rc==0 and report.get('http') in (200,206) and report.get('tls_s',0)>0
                      and report.get('received',0)>0 and report.get('ssl_verify')==0)
    for family in ('-4','-6'):
        raw,rc=run(['/usr/bin/ip',family,'-j','route','show','default'],net.ENV,2)
        if not rc:
            try:report['default'+family]=bool(json.loads(raw))
            except ValueError:pass
    return report


def forwarding_path(net,name):
    # A FIB lookup only. No packets are sent to the resolved address.
    result=dict(fib=None,masquerade_rule=None)
    raw,rc=run(['/usr/bin/getent','ahostsv4','dl-cdn.alpinelinux.org'],net.ENV,2)
    if not rc:
        try:
            ip=ipaddress.IPv4Address(raw.split()[0].decode('ascii'))
            if ip.is_global:
                route,rc=run(['/usr/bin/ip','-4','-j','route','get',str(ip),
                              'from',net.ADDR,'iif',name],net.ENV,2)
                if rc==0:
                    rows=json.loads(route)
                    result['fib']=any(row.get('dev') not in (None,name,'lo') for row in rows)
                else:result['lookup_error']=rc
        except (ValueError,IndexError):pass
    # Scope the query to NM's current project table. No privilege escalation or
    # fallback to listing other rules. Missing permission is inconclusive.
    if re.fullmatch('[a-zA-Z0-9_-]{1,15}',name):
        rules,rc=run(['/usr/bin/nft','-j','list','table','ip','nm-shared-'+name],net.ENV,2)
        if not rc:
            try:
                rows=json.loads(rules)['nftables']
                result['masquerade_rule']=any('masquerade' in expr for row in rows
                    for expr in row.get('rule',{}).get('expr',[]))
            except (ValueError,KeyError,TypeError):pass
    return result


def diagnose(net,cancel,port,dev,alpine,package=None):
    def live():
        return not cancel.is_set() and net.interface(port)==dev and net.ready(dev[0])
    def ssh(cmd):
        return run(['/usr/bin/ssh',*net.options(),net.REMOTE,cmd],net.ENV,17)

    if not live():return {}
    before=counters(dev[0])
    data,rc=ssh(second_probe(net))
    second=net.web44(data,rc)
    if not rc:
        pmtu=re.search(rb'^PMTU50 ([0-3])$',data,re.M)
        mtu=re.search(rb'^MTU50 ([0-9]{1,6})$',data,re.M)
        retrans=re.findall(rb'^RTX50 ([0-9]{1,20})$',data,re.M)
        if mtu:second['mtu']=int(mtu[1])
        if len(retrans)==2:second['retrans_delta']=int(retrans[1])-int(retrans[0])
        second.update(dns=b'DNS50 0' in data.splitlines(),ipv4=b'IP50' in data.splitlines(),
                      default6=b'V650' in data.splitlines(),ip_no_pmtu_disc=int(pmtu[1]) if pmtu else None)
    metrics=dict(kernel_org=second,before=before,after=counters(dev[0]),firefox='unverified')
    if not live():return metrics
    metrics['route']=forwarding_path(net,dev[0])
    if not live():return metrics
    metrics['host']=laptop(net)
    if alpine.get('ok') and live():
        metrics['package_cached']=bool(package and package['ok'])
        metrics['package']=package if package and package['ok'] else package_result(*ssh(PACKAGE))
    metrics['ok']=bool(alpine.get('ok') and alpine.get('dns_rc')==0 and second.get('ok')
                       and second.get('dns') and second.get('ipv4') and second.get('default_route')
                       and metrics.get('package',{}).get('ok'))
    return metrics
