"""Boot the packaged ARM64 media kernel in a guest with no physical devices."""
import graphlib
import re
import hashlib
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile
here=Path(__file__).resolve().parent
w=here.parents[2]
p=w.parents[1]
sys.path.insert(0,str(here.parents[1]/'oriole-safe-a2'))
from safe.lab_images import cpio
kit=p/'outputs/oriole-interactive-05.1/media'
cc='/opt/android-sdk/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android35-clang'
manifest=json.loads((kit/'modules.json').read_bytes())
data=manifest['modules']
order=graphlib.TopologicalSorter({k:[n.replace('-','_') for n in v['depends'].split(',') if n]
                                  for k,v in data.items()}).static_order()
files={}
for k in order:
    v=data[k]
    f=kit/'lib/modules'/manifest['kernel']/'kernel'/v['file']
    if hashlib.sha256(f.read_bytes()).hexdigest()!=v['sha256']:raise ValueError(k)
    files['modules/'+k+'.ko']=sp.check_output(['zstd','-dc',f]) if f.suffix=='.zst' else f.read_bytes()
files['order']=''.join('/'+k+'\n' for k in files).encode()
with tempfile.TemporaryDirectory() as directory:
    x=Path(directory)
    sp.run([cc,'-Wall','-Werror','-static','-s','-O2',here/'virt-init.c','-o',x/'init'],check=True)
    files['init']=(x/'init').read_bytes()
    (x/'rd').write_bytes(cpio(files))
    run=sp.run(['bwrap','--unshare-all','--die-with-parent','--new-session','--clearenv',
        '--ro-bind',p/'work/build2/hostdb','/','--proc','/proc','--dev','/dev','--tmpfs','/tmp',
        '--ro-bind',p/'work/ni03/qmods/usr/lib/qemu','/usr/lib/qemu','--ro-bind',kit/'Image','/tmp/Image',
        '--ro-bind',x/'rd','/tmp/rd','/usr/bin/qemu-system-aarch64','-M','virt,gic-version=3','-cpu','max',
        '-accel','tcg,thread=multi','-smp','2','-m','768','-nodefaults','-no-reboot','-monitor','none',
        '-serial','stdio','-display','none','-nic','none','-kernel','/tmp/Image','-initrd','/tmp/rd',
        '-append','console=ttyAMA0 loglevel=7 rdinit=/init oops=panic panic=5 module.sig_enforce=1'],
        timeout=120,check=True,stdout=sp.PIPE)
    (w/'media-vm.log').write_bytes(run.stdout)
    lines=run.stdout.decode(errors='replace').splitlines()
    if ('MEDIA locked '+str(len(data))) not in lines or not any('Power down' in l for l in lines):
        raise RuntimeError('incomplete module sequence')
    if any(x in run.stdout for x in (b'WARNING:',b'Kernel panic',b'Oops:',b'Unknown symbol')):
        raise RuntimeError('kernel diagnostics')
    # printk may append a timestamped message before the PL011 newline.
    rows=re.findall(r"^MEDIA /modules/([a-z0-9_]+)\.ko rc=(-?\d+)(?=$|\[ *\d+\.\d+\])",
                    "\n".join(lines),re.M)
    codes={name:int(rc) for name,rc in rows}
    if len(rows)!=len(data) or codes.keys()!=data.keys() or any(codes.values()):
        raise RuntimeError('missing or unsuccessful registration')
    result=dict(kernel=hashlib.sha256((kit/'Image').read_bytes()).hexdigest(),modules=codes,
                hardware='NOT TESTED',loader_locked=True)
    (kit.parent/'checks/vm-media.json').write_text(json.dumps(result,indent=2)+'\n')
    print('PASS',len(codes),'virtual driver registrations and loader lockdown')
