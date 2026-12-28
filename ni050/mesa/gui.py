"""Two synthetic, NIC-less system boots. Use the existing guarded VM harness."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

parser = argparse.ArgumentParser()
parser.add_argument('--await-attach', action='store_true',
                    help='wait for real Wayland buffer attachments on slow TCG')
parser.add_argument('--image', type=Path, help='regular NI-05.2 SquashFS')
parser.add_argument('--sha256', help='expected image sha256, required with --image')
args = parser.parse_args()
here = Path(__file__).resolve().parent
project = Path(os.environ.get('P', Path.home()/'Apps/LinuxPhone'))
out = project/'work/ni052/gui-results'
image = args.image or project/'work/ni052/nura.sqfs'
fixture = here.parents[1]/'research/permanent-installation'
native = here.parents[1]/'research/native'
interactive = here.parents[1]/'oriole-safe-a2/lab/interactive'
kernel = project/'work/ni039/virtual/arch/arm64/boot/Image'
os.umask(0o077)
out.mkdir(exist_ok=True)
stage = Path(tempfile.mkdtemp(prefix='gui.', dir=project/'work/ni052/mesa'))
print(stage, flush=True)
tools = stage/'scripts'
tools.mkdir()
shutil.copyfile(fixture/'download-provenance.json', stage/'download-provenance.json')
guest = (fixture/'scripts/full-persistent-init.c').read_text()
runner = (fixture/'scripts/run-full-persistent.py').read_text()


def digest(path):
    if not path.is_file() or path.is_symlink():
        raise ValueError(path)
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def edit(text, old, new):
    if text.count(old) != 1:
        raise ValueError(old)
    return text.replace(old, new)


if (args.image and not args.sha256) or (args.sha256 and digest(image) != args.sha256):
    raise SystemExit('unexpected comparison image')
if digest(kernel) != (interactive/'ni039/vm.sha256').read_text().strip():
    raise SystemExit('unexpected virtual kernel')
runner = edit(runner, "(w/'handoff.h').write_text(header)",
              """header=header.replace('CHECK03(mkdir(ROOT03,0755));',
'CHECK03(chown("/upper/data",0,0));CHECK03(chmod("/upper/data",0755));CHECK03(mkdir(ROOT03,0755));')
(w/'handoff.h').write_text(header)""")
guest = edit(guest, 'handoff03("safe",', 'handoff03("software",')
guest = edit(guest, 'TimeoutStartSec=300', 'TimeoutStartSec=680')
guest = edit(guest, 'After=nura-watch.service',
             'After=nura-watch.service NetworkManager.service\\nWants=NetworkManager.service systemd-resolved.service')
subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '2',
                '-subj', '/CN=nura.test', '-addext', 'subjectAltName=DNS:nura.test',
                '-keyout', tools/'tls.local', '-out', tools/'tls.cert'], check=True,
               stderr=subprocess.DEVNULL)
for name in ('tls.local','tls.cert'):
    runner = edit(runner, "'init':(w/", repr(name)+":(src/"+repr(name)+").read_bytes(),'init':(w/")
    guest = edit(guest, 'copy_file("/tree.apk"', f'copy_file("/{name}",ROOT03 "/run/{name}");\n copy_file("/tree.apk"')
guest = edit(guest, 'copy_file("/fixture.sh"', '''
 CHECK03(put03(ROOT03 "/run/nura/trial39","virtual"));
 CHECK03(chmod(ROOT03 "/run/nura/trial39",0644));
 CHECK03(mount("tmpfs",ROOT03 "/var/cache","tmpfs",MS_NODEV|MS_NOSUID,"mode=0755,size=128m,noswap"));
 CHECK03(mount("tmpfs",ROOT03 "/var/log","tmpfs",MS_NODEV|MS_NOSUID,"mode=0755,size=32m,noswap"));
 CHECK03(mount("tmpfs",ROOT03 "/tmp","tmpfs",MS_NODEV|MS_NOSUID,"mode=1777,size=128m,noswap"));
 copy_file("/fixture.sh"''')
runner = edit(runner, 'time.monotonic()-start<480', 'time.monotonic()-start<840')
runner = edit(runner, 'current NI036 Phosh/systemd', 'NI-05.2 Phosh/systemd')
runner = edit(runner, "'-smp','8','-m','3584'", "'-smp','4','-m','2880'")
runner = edit(runner, "'guest_ram_mib':3584,'vcpus':8", "'guest_ram_mib':2880,'vcpus':4")
if args.await_attach:
    # Expose all eight logical CPUs requested by the guest cpuset. Bound
    # the host to four logical CPUs unless explicitly pinned to at most six.
    allowed = sorted(os.sched_getaffinity(0))
    os.sched_setaffinity(0, set(allowed if len(allowed) <= 6 else allowed[::2][:4]))
    runner = edit(runner, "'-smp','4','-m','2880'", "'-smp','8','-m','2880'")
    runner = edit(runner, "'guest_ram_mib':2880,'vcpus':4", "'guest_ram_mib':2880,'vcpus':8")
    runner = edit(runner, 'time.monotonic()-start<840', 'time.monotonic()-start<2820')
    guest = edit(guest, 'TimeoutStartSec=680', 'TimeoutStartSec=2400')
runner = edit(runner, '   # An operator', '''   for tag in ('osk','hidden','settings','mobile','nautilus','monitor','loupe','softpipe','firefox'):
    if ('CAPTURE_'+tag+'!') in s and not (w/f'boot{stage}-{tag}.png').exists():
     q=QMP(sock)
     try:
      q.screenshot(str(stage)+'-'+tag)
      if tag=='firefox':
       for key in ('a','c'):
        q.cmd('send-key',keys=[{'type':'qcode','data':k} for k in ('ctrl',key)])
        time.sleep(1)
     finally:q.close()
   # An operator''')
(tools/'run-full-persistent.py').write_text(runner)
(tools/'full-persistent-init.c').write_text(guest)
script = 'case_name=desktop\n'+(native/'guest.sh').read_text().split('if [[ $stage == 1 && $case_name != network ]]')[0]
if not args.await_attach:
    script = edit(script, '== 8 ]]', '== 4 ]]')
# Preserve thumbnails from the lower. Cache persistence isn't a claim of this fixture.
script = edit(script, ' lab touch /home/lab/.cache/old-marker', '')
script = edit(script, '/var/log /home/lab/.cache;', '/var/log;')
guard, vm_body = (here/'gui-guest.sh').read_text().split('# END VM GUARD\n')
if not guard or 'VM fixture only' not in guard or 'systemctl' in guard:
    raise ValueError('missing VM guard')
script = guard + script + 'await_attach='+str(int(args.await_attach))+'\n'+vm_body
network = (native/'network.sh').read_text()
script = edit(script, '# NETWORK',
              network.split('labapp gnome-control-center network')[0] +
              network[network.index('nmcli --wait 10 con down lab37'):])
if args.await_attach:
    # Give the disposable dummy-UDC fixture extra wall time under TCG.
    # Do not modify the tested desktop services or their own watchdogs.
    script = edit(script, 'udevadm settle --timeout=10', 'udevadm settle --timeout=60')
    script = script.replace('unshare -n sleep 160', 'unshare -n sleep 420')
    script = script.replace('nmcli --wait 15', 'nmcli --wait 40')
    script = script.replace('nmcli --wait 10', 'nmcli --wait 35')
    script = script.replace('--connect-timeout 4', '--connect-timeout 12')
    script = script.replace('--max-time 7', '--max-time 25')
subprocess.run(['bash','-n'],input=script,text=True,check=True)
(tools/'full-desktop-fixture.sh').write_text(script)
vm = stage/'vm'
subprocess.run([sys.executable, '-Bu', tools/'run-full-persistent.py', '--workspace', vm,
                '--squashfs', image, '--expected-sha256', digest(image),
                '--interactive-source', interactive, '--kernel', kernel,
                '--hostdb', project/'work/build2/hostdb',
                '--qemu-modules', project/'work/ni03/qmods/usr/lib/qemu',
                '--cc', '/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang',
                '--tree-apk', project/'work/ni036/persistent/downloads/tree-2.3.2-r0.apk'], check=True)
result = json.loads((vm/'full-result.json').read_text())
log = (vm/'boot1.private.log').read_text(errors='replace')
required = ['AUDIO52_PASS','TLS_NAT_OK','NCM_RESTORED','LINK_RESTORED','TLS_BAD_CA_60','OSK_HIDDEN',
            'APP_OK settings','APP_OK mobile','APP_OK nautilus','APP_OK monitor',
            'APP_OK loupe','APP_OK firefox','WL_PROBE_FALLBACK']
if args.await_attach:
    required.append('APP_OK softpipe')
    required.extend('ATTACHED '+name for name in
                    ('settings','mobile','nautilus','monitor','loupe','softpipe','firefox'))
result['await_attach'] = args.await_attach
result['markers'] = {mark:mark in log for mark in required}
result['screenshots'] = {p.name:digest(p) for p in sorted(vm.glob('boot*.png'))}
(out/('gui-attached.json' if args.await_attach else 'gui.json')).write_text(json.dumps(result, indent=2)+'\n')
if not all(result['markers'].values()):
    raise SystemExit('Inspect missing VM checks: '+str(result['markers']))
print('Two boots passed. Review screenshots in the private VM directory before export.')
