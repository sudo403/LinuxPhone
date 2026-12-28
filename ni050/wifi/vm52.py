"""Run the existing two-radio HWSIM VM with real NetworkManager D-Bus provisioning."""
from pathlib import Path
import os
import hashlib
import json
import shutil
import subprocess as sp
import sys
import tempfile

here = Path(__file__).resolve().parent
base = here.parents[4]
lab = here.parent/'wlan-lab'


def run(out, image, socket_run=False):
    out.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(dir=out) as td:
        work = Path(td)
        for name in ('build.sh','virt.fragment','evidence.py','client.conf','init','https.py'):
            shutil.copyfile(lab/name, work/name)
        shutil.copyfile(here/'guest52.py', work/'guest52.py')
        shutil.copyfile(here/'socket52.py', work/'socket52.py')
        run = (lab/'run.sh').read_text().replace('{guest.sh,client.conf,https.py}', '{guest.sh,client.conf,https.py,guest52.py,socket52.py}')
        (work/'run.sh').write_text(run)
        guest = (lab/'guest.sh').read_text()
        i = guest.index('nmcli connection add type wifi')
        j = guest.index('check_path() {')
        guest = guest[:i] + """printf '%s' "$secret" | python3 -B -c '
import sys,json,runpy
h=runpy.run_path("/run/guest52.py")
h["activate"](json.dumps([b"NI050-virtual".hex(),"wpa-psk",0,sys.stdin.read()]))
'
unset secret
nm-online -q -t 45
test -z "$(find /etc/NetworkManager/system-connections -name 'Nura*' -print)"
test "$(stat -c %a '/run/NetworkManager/system-connections/Nura WLAN.nmconnection')" = 600
nmcli -g DHCP4.OPTION device show wlan0 | grep -q .
echo 'NI052-RAM AddConnection2 temporary profile 0600'
""" + guest[j:]
        guest = guest.replace('grep -qx lab', "grep -qx 'Nura WLAN'").replace('nmcli connection modify lab connection.autoconnect yes','')
        guest = guest.replace('nmcli -g connection.autoconnect connection show lab', "nmcli -g connection.autoconnect connection show 'Nura WLAN'")
        guest = guest.replace('curl --interface wlan0', 'curl --interface if!wlan0')
        if socket_run:
            i = guest.index('python3 -B -c')
            j = guest.index('unset secret',i)
            guest=guest[:i]+'python3 -IB /run/socket52.py\n'+guest[j:]
        (work/'guest.sh').write_text(guest)
        sp.run(['bash', work/'run.sh', base, out, base/'work/ni050/wlan-final/reference',
                base/'work/ni051/wlan-final/root', image], check=True)
        report(out, socket_run)


def report(out, socket_run=False):
    if 'NI052-RAM AddConnection2 temporary profile 0600' not in (out/'qemu.log').read_text():
        raise ValueError('missing guest proof')
    path = out/'hwsim.json'
    data = json.loads(path.read_bytes())
    data['temporary_profile'] = 'AddConnection2 IN_MEMORY, /run mode 0600, no profile in /etc'
    data['sha256']['guest52.py'] = hashlib.sha256((here/'guest52.py').read_bytes()).hexdigest()
    if socket_run:
        if 'NI052-RAM socket lab' not in (out/'qemu.log').read_text():
            raise ValueError('missing socket proof')
        data['socket']='packaged importer as lab, socket 0600, simulated hardware predicate, no SSH'
        data['sha256']['socket52.py']=hashlib.sha256((here/'socket52.py').read_bytes()).hexdigest()
    path.write_text(json.dumps(data,indent=2)+'\n')


if __name__ == '__main__':
    os.umask(0o077)
    if len(sys.argv)>3 and sys.argv[3:] != ['--socket']:
        raise ValueError('usage: vm52.py OUT IMAGE [--socket]')
    run(*map(Path,sys.argv[1:3]), socket_run=len(sys.argv)>3)
