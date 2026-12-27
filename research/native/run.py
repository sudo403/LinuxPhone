"""Offline QEMU only. Specialize the existing file-backed proof in fresh scratch."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

src = Path(__file__).resolve().parent
project = Path.home() / 'Apps/LinuxPhone'
work = project / 'work/ni037n'
fixture = src.parent / 'permanent-installation'
interactive = src.parents[1] / 'oriole-safe-a2/lab/interactive'
os.umask(0o077)
p = argparse.ArgumentParser()
p.add_argument('case', choices=['base', 'native', 'upgrade', 'network', 'preview'])
p.add_argument('--from-base', type=Path)
p.add_argument('--bundle', action='store_true', help='read the pinned files from outputs')
p.add_argument('--qualification', choices=['baseline','shadow','ni039'])
p.add_argument('--gallery',choices=['043','044'],help='single offline desktop measurement')
args = p.parse_args()
if args.gallery and args.qualification!='ni039':
    p.error('gallery requires ni039 qualification')
case = args.case
if args.qualification:
    if case != 'native' or not args.bundle:
        p.error('qualification requires native --bundle')
    work = project/('work/ni04' if args.qualification=='ni039' else 'work/ni038')
if args.gallery:
    work = project/'work/ni044'
upgrade = case == 'upgrade'
if upgrade != bool(args.from_base):
    p.error('upgrade requires --from-base only')
g = Path(tempfile.mkdtemp(prefix=case+'.', dir=work))
print(g, flush=True)
tools = g/'scripts'
tools.mkdir()
shutil.copyfile(fixture/'download-provenance.json', g/'download-provenance.json')
guest = (fixture/'scripts/full-persistent-init.c').read_text()
runner = (fixture/'scripts/run-full-persistent.py').read_text()
kernel = work/'kernel/arch/arm64/boot/Image'
if case == 'preview':
    kernel = project/'work/ni03/virtual/arch/arm64/boot/Image'
baseline = project/'outputs/oriole-interactive-03.6.1/nura.sqfs'
base_sha = '501bd287984fa9a6582d168817c9c6a5ad485db048edd5b13e4db950b37a8b02'
image, digest = ((baseline, base_sha) if case == 'base' else
                 (work/'final/native.sqfs', 'f9cb9d26655456a9b9dc09fe07daa919031e8360bcedd5762a33ca02173e3863'))


if args.bundle:
    if case != 'native':
        p.error('--bundle requires native')
    bundle = project/'outputs/oriole-interactive-03.7-native'
    if args.qualification == 'shadow':
        bundle = project/'outputs/oriole-interactive-03.8-thermal'
    kernel, image = bundle/'Image', bundle/'nura.sqfs'
kernel_pin = 'cb603c0306e777cdbb9926c1f32e8d6e9b7217fb85ac91910151dd279120871d'
if args.qualification=='ni039':
    runner = runner.replace('time.monotonic()-start<480','time.monotonic()-start<840')
    image = work/'nura.sqfs'
    kernel = project/'work/ni039/virtual/arch/arm64/boot/Image'
    digest = (interactive/'root03.digest').read_text().split()[1]
    kernel_pin = (interactive/'ni039/vm.sha256').read_text().strip()
    if args.gallery=='043':
        image = project/'outputs/oriole-interactive-04.3/nura.sqfs'
        digest = '844ec0b50eb253f3bf543dd832d92b361f6e3d0ae6bcf0cac1ab4a52e693f926'
if case != 'preview':
    with kernel.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest() != kernel_pin:
            raise SystemExit('unexpected research kernel')


def edit(text, before, after):
    if text.count(before) != 1:
        raise ValueError(before)
    return text.replace(before, after)


if args.qualification=='ni039':
    guest = edit(guest, 'copy_file("/fixture.sh"', '''
 CHECK03(put03(ROOT03 "/run/nura/trial39","virtual"));
 CHECK03(chmod(ROOT03 "/run/nura/trial39",0644));
 copy_file("/fixture.sh"'''.rstrip())
# Exercise the existing network-eligible CPU renderer mode, never remove the mask.
guest = edit(guest, 'handoff03("safe",', 'handoff03("software",')
guest = edit(guest, 'TimeoutStartSec=300', 'TimeoutStartSec=420')
guest = edit(guest, 'After=nura-watch.service', 'After=nura-watch.service NetworkManager.service\\nWants=NetworkManager.service systemd-resolved.service')
# mkfs.ext4 -d preserves host uid and umask. Normalize only the VM upper
# before overlay mount so systemd's path ownership checks remain effective.
runner = edit(runner, "(w/'handoff.h').write_text(header)",
              "assert header.count('CHECK03(mkdir(ROOT03,0755));')==1\n"
              "header=header.replace('CHECK03(mkdir(ROOT03,0755));',"
              "'CHECK03(chown(\"/upper/data\",0,0));CHECK03(chmod(\"/upper/data\",0755));CHECK03(mkdir(ROOT03,0755));')\n"
              "(w/'handoff.h').write_text(header)")
guest = edit(guest, 'copy_file("/fixture.sh"', """
 CHECK03(mount("tmpfs",ROOT03 "/var/cache","tmpfs",MS_NODEV|MS_NOSUID,"mode=0755,size=128m,noswap"));
 CHECK03(mount("tmpfs",ROOT03 "/var/log","tmpfs",MS_NODEV|MS_NOSUID,"mode=0755,size=32m,noswap"));
 CHECK03(mount("tmpfs",ROOT03 "/tmp","tmpfs",MS_NODEV|MS_NOSUID,"mode=1777,size=128m,noswap"));
 if (mkdir(ROOT03 "/home/lab/.cache",0700)<0 && errno!=EEXIST)return -1;
 CHECK03(mount("tmpfs",ROOT03 "/home/lab/.cache","tmpfs",MS_NODEV|MS_NOSUID,"mode=0700,uid=10000,gid=10000,size=128m,noswap"));
 copy_file("/fixture.sh" """.rstrip())
if args.gallery:
    # The disposable upper must not hide previews shipped by the lower.
    guest=edit(guest, 'CHECK03(mount("tmpfs",ROOT03 "/home/lab/.cache","tmpfs",MS_NODEV|MS_NOSUID,"mode=0700,uid=10000,gid=10000,size=128m,noswap"));',
               'CHECK03(chown(ROOT03 "/home/lab/.cache",10000,10000));')
if upgrade:
    # Before overlay mount on a disposable clone only, quarantine the entire old
    # upper. Import user state and exactly one audited system fixture drop-in.
    inject = (src/'migrate.inc').read_text()
    runner = edit(runner, "(w/'handoff.h').write_text(header)",
                  "assert header.count('CHECK03(mkdir(ROOT03,0755));')==1\n"
                  "header=header.replace('CHECK03(mkdir(ROOT03,0755));',"
                  + repr(inject) + "+'CHECK03(mkdir(ROOT03,0755));')\n(w/'handoff.h').write_text(header)")
    runner = edit(runner, "if reuse.get('root_sha256')==a.expected_sha256:",
                  f"if reuse.get('root_sha256')!='{base_sha}' or reuse.get('root_sha256')==a.expected_sha256:")
if case in ('native', 'network', 'preview'):
    subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '2',
                    '-subj', '/CN=nura.test', '-addext', 'subjectAltName=DNS:nura.test',
                    '-keyout', tools/'tls.local', '-out', tools/'tls.cert'], check=True,
                   stderr=subprocess.DEVNULL)
    for name in ('tls.local', 'tls.cert'):
        runner = edit(runner, "'init':(w/", repr(name)+":(src/"+repr(name)+").read_bytes(),'init':(w/")
        guest = edit(guest, 'copy_file("/tree.apk"', f'copy_file("/{name}",ROOT03 "/run/{name}");\n copy_file("/tree.apk"')
runner = edit(runner, 'else (1,2)):', 'else (1,2)):' if case == 'base' else 'else (1,)):')
runner = edit(runner, 'captured=True\n   #', '''captured=True
   for tag in ('monitor','active','settings','diagnostics','network'):
    if ('CAPTURE_'+tag+'!') in s and not (w/f'boot{stage}-{tag}.png').exists():
     q=QMP(sock)
     try:q.screenshot(str(stage)+'-'+tag)
     finally:q.close()
   if 'CAPTURE_panel!' in s and not (w/f'boot{stage}-panel.png').exists():
    q=QMP(sock)
    try:
     q.click(.84,.016)
     time.sleep(2)
     q.screenshot(str(stage)+'-panel')
    finally:q.close()
   #''')
if args.gallery:
    runner = edit(runner,'   # An operator', '''   for tag in ('cold','warm'):
    if 'START44 '+tag in s and not (w/tag).exists():
     (w/tag).touch()
    if (w/tag).exists() and time.time()-(w/tag).stat().st_mtime>35 and not (w/f'boot1-{tag}.png').exists():
     q=QMP(sock)
     try:q.screenshot('1-'+tag)
     finally:q.close()
   # An operator''')
runner = edit(runner, 'current NI036 Phosh/systemd', case+' NI037 lab Phosh/systemd')
(tools/'run-full-persistent.py').write_text(runner)
(tools/'full-persistent-init.c').write_text(guest)
script = 'case_name='+case+'\n'+(src/'guest.sh').read_text()
for name in ('profile.py', 'network.sh'):
    script = edit(script, '# INCLUDE '+name, (src/name).read_text())
if args.qualification=='ni039':
    script=edit(script,' profile idle',(interactive/'ni039/guest.sh').read_text()+'\n profile idle')
    subprocess.run(['bash','-n'],input=script,text=True,check=True)
if args.qualification == 'shadow':
    ni = src.parent/'ni038'
    extra = (ni/'guest.sh').read_text()
    for module in ('shadow.py', 'arbitration.py', 'topology.py', 'capture.py'):
        extra = edit(extra, '# INCLUDE '+module, (ni/module).read_text())
    marker = ' labapp gnome-control-center background'
    script = edit(script, marker, extra+'\n'+marker)
    subprocess.run(['bash', '-n'], input=script, text=True, check=True)
if args.gallery:
    script=script[:script.index('if [[ $stage == 1 && $case_name != network ]]')]+(interactive/'ni04/gallery.sh').read_text()
    script=edit(script,'# NETWORK44',(src/'network.sh').read_text().split('labapp gnome-control-center network')[0])
    subprocess.run(['bash','-n'],input=script,text=True,check=True)
(tools/'full-desktop-fixture.sh').write_text(script)
cmd = [sys.executable, '-Bu', tools/'run-full-persistent.py', '--workspace', g/'vm',
       '--squashfs', image, '--expected-sha256', digest, '--interactive-source', interactive,
       '--kernel', kernel, '--hostdb', project/'work/build2/hostdb',
       '--qemu-modules', project/'work/ni03/qmods/usr/lib/qemu',
       '--cc', '/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android34-clang',
       '--tree-apk', project/'work/ni036/persistent/downloads/tree-2.3.2-r0.apk']
if upgrade:
    old = args.from_base.resolve()
    if old.parent != work or not old.name.startswith('base.'):
        raise ValueError('only a previous lab baseline')
    cmd += ['--reuse-passed-workspace', old/'vm']
subprocess.run(cmd, check=True)

# A clean poweroff alone is insufficient for an integration pass.
if case in ('native', 'network'):
    lines = (g/'vm/boot1.private.log').read_text(errors='replace').splitlines()
    required = {'PROFILE_SWITCH_OK', 'DIAG_KILL_OK', 'NET37_PASS',
                'KILL_OK upower', 'KILL_OK NetworkManager', 'PHOSH_KILL_OK', 'MOCK_ALIVE37'}
    if case == 'native':
        required.add('CAPTURE_active!')
    if args.qualification == 'shadow':
        required.add('SHADOW38_PASS')
    if args.qualification=='ni039':
        required.update({'FILTER39_OK','SNAPSHOT39_OK','PORTAL39_MOUNTED','TLS_NAT_OK'})
    if args.gallery:
        required={'GALLERY44 cold','GALLERY44 warm','GALLERY44 mobile','TLS_NAT_OK','TLS_BAD_CA_60'}
        lines=[x.rsplit(' {',1)[0] for x in lines if 'TLS_' in x or 'GALLERY44 ' in x and '"first_commit_s": null' not in x]
    missing = required.difference(lines)
    if missing:
        raise SystemExit('Incomplete integration: ' + ', '.join(sorted(missing)))
